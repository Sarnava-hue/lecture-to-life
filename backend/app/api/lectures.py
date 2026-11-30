import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.db.dependencies import get_db
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.organization import Course, Folder, Subject, Tag
from app.models.processing_job import ProcessingJob
from app.models.user import User
from app.schemas.document import (
    ALLOWED_GENERATION_TARGETS,
    GenerationTarget,
    LectureResponse,
    LectureStatusResponse,
    ProcessingJobResponse,
    UpdateLectureRequest,
    UploadLectureResponse,
    document_to_lecture_response,
    normalize_lecture_status,
    processing_job_to_response,
)
from app.schemas.notes import (
    LectureSummaryVariantResponse,
    SummarizeLectureRequest,
)
from app.services.analytics_service import get_lecture_counts
from app.services.gemini_service import generate_concept_map, generate_lecture_summary
from app.utils.file_utils import (
    delete_stored_file,
    resolve_safe_stored_path,
    save_validated_upload,
    validate_upload_metadata,
)
from app.worker import dispatch_lecture_job

router = APIRouter(
    prefix="/api/v1/lectures",
    tags=["Lectures"],
)


class ReprocessLectureRequest(BaseModel):
    targets: list[GenerationTarget] | None = None


def _parse_targets(raw_targets: str) -> list[str]:
    """Parse and validate JSON-encoded generation targets from multipart form input."""
    try:
        parsed = json.loads(raw_targets)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="targets must be a valid JSON array.",
        ) from exc

    if not isinstance(parsed, list) or not all(
        isinstance(item, str) and item in ALLOWED_GENERATION_TARGETS
        for item in parsed
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="targets contains unsupported generation options.",
        )

    return parsed


def _parse_tags_input(raw_tags: str) -> list[str]:
    cleaned = raw_tags.strip()
    if not cleaned:
        return []
    if cleaned.startswith("["):
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, list):
                return [str(t).strip()[:64] for t in parsed if str(t).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip()[:64] for part in cleaned.split(",") if part.strip()]


def _resolve_user_tags(db: Session, user_id: int, tag_names: list[str]) -> list[Tag]:
    resolved: list[Tag] = []
    seen: set[str] = set()
    for raw in tag_names:
        name = raw.strip()[:64]
        lowered = name.lower()
        if not name or lowered in seen:
            continue
        seen.add(lowered)
        tag = db.scalar(
            select(Tag).where(
                Tag.user_id == user_id,
                func.lower(Tag.name) == lowered,
            )
        )
        if tag is None:
            tag = Tag(user_id=user_id, name=name)
            db.add(tag)
            db.flush()
        resolved.append(tag)
    return resolved


def _get_owned_lecture_or_404(
    lecture_id: int,
    user_id: int,
    db: Session,
) -> Document:
    """Fetch a lecture owned by user_id or raise 404."""
    document = db.scalar(
        select(Document)
        .options(
            selectinload(Document.subject_rel),
            selectinload(Document.course_rel),
            selectinload(Document.folder_rel),
            selectinload(Document.tags),
        )
        .where(
            Document.id == lecture_id,
            Document.user_id == user_id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found.",
        )
    return document


def _validate_owned_organization_refs(
    db: Session,
    user_id: int,
    subject_id: int | None,
    course_id: int | None,
    folder_id: int | None,
) -> tuple[Subject | None, Course | None, Folder | None]:
    subject_obj = None
    course_obj = None
    folder_obj = None

    if subject_id is not None:
        subject_obj = db.scalar(
            select(Subject).where(
                Subject.id == subject_id, Subject.user_id == user_id
            )
        )
        if subject_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found."
            )

    if course_id is not None:
        course_obj = db.scalar(
            select(Course).where(Course.id == course_id, Course.user_id == user_id)
        )
        if course_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Course not found."
            )

    if folder_id is not None:
        folder_obj = db.scalar(
            select(Folder).where(Folder.id == folder_id, Folder.user_id == user_id)
        )
        if folder_obj is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Folder not found."
            )

    return subject_obj, course_obj, folder_obj


def _get_latest_jobs_map(
    db: Session, doc_ids: list[int]
) -> dict[int, ProcessingJob]:
    """Load the most recent ProcessingJob row per document in one query."""
    if not doc_ids:
        return {}
    rows = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.document_id.in_(doc_ids))
        .order_by(ProcessingJob.document_id.asc(), ProcessingJob.id.desc())
    ).all()
    latest: dict[int, ProcessingJob] = {}
    for row in rows:
        if row.document_id not in latest:
            latest[row.document_id] = row
    return latest


def _enqueue_lecture_job(
    *,
    db: Session,
    request: Request,
    background_tasks: BackgroundTasks,
    document: Document,
    job: ProcessingJob,
    upload_dir: Path,
) -> None:
    """Dispatch a queued ProcessingJob and persist selected backend metadata."""
    session_factory = getattr(request.app.state, "session_factory", SessionLocal)
    gemini_client = getattr(request.app.state, "gemini_client", None)
    celery_sender = getattr(request.app.state, "celery_sender", None)
    queue_backend, celery_task_id, fallback_reason = dispatch_lecture_job(
        lecture_id=document.id,
        job_id=job.id,
        background_tasks=background_tasks,
        session_factory=session_factory,
        upload_dir=upload_dir,
        gemini_client=gemini_client,
        celery_sender=celery_sender,
    )
    job.queue_backend = queue_backend
    job.celery_task_id = celery_task_id
    if fallback_reason:
        job.details = {**(job.details or {}), "fallback_reason": fallback_reason}
    db.commit()


@router.get("", response_model=list[LectureResponse])
def list_lectures(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    subject_id: int | None = Query(default=None, ge=1),
    course_id: int | None = Query(default=None, ge=1),
    folder_id: int | None = Query(default=None, ge=1),
    tag: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
):
    """List lectures belonging to the authenticated user with rich organization filters."""
    stmt = (
        select(Document)
        .options(
            selectinload(Document.subject_rel),
            selectinload(Document.course_rel),
            selectinload(Document.folder_rel),
            selectinload(Document.tags),
        )
        .where(Document.user_id == current_user.id)
    )
    if not include_archived:
        stmt = stmt.where(Document.is_archived.is_(False))
    if subject_id is not None:
        stmt = stmt.where(Document.subject_id == subject_id)
    if course_id is not None:
        stmt = stmt.where(Document.course_id == course_id)
    if folder_id is not None:
        stmt = stmt.where(Document.folder_id == folder_id)
    if source_type:
        stmt = stmt.where(Document.source_type == source_type.strip().lower())
    if status_filter:
        stmt = stmt.where(Document.status == status_filter.strip().lower())
    if tag:
        cleaned_tag = tag.strip().lower()
        stmt = stmt.join(Document.tags).where(func.lower(Tag.name) == cleaned_tag)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Document.title.ilike(like),
                Document.subject.ilike(like),
                Document.filename.ilike(like),
                Document.summary.ilike(like),
            )
        )

    documents = db.scalars(
        stmt.order_by(Document.created_at.desc(), Document.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()

    doc_ids = [doc.id for doc in documents]
    fc_counts, quiz_counts = get_lecture_counts(db, doc_ids)
    latest_jobs = _get_latest_jobs_map(db, doc_ids)

    return [
        document_to_lecture_response(
            doc,
            flashcard_count=fc_counts.get(doc.id, 0),
            quiz_count=quiz_counts.get(doc.id, 0),
            latest_job=latest_jobs.get(doc.id),
        )
        for doc in documents
    ]


@router.post(
    "/upload",
    response_model=UploadLectureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_lecture(
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    file: UploadFile = File(...),
    title: str = Form(default=""),
    subject: str = Form(default="General"),
    targets: str = Form(default='["summary","flashcards","quiz","conceptMap"]'),
    subject_id: int | None = Form(default=None),
    course_id: int | None = Form(default=None),
    folder_id: int | None = Form(default=None),
    tags: str = Form(default=""),
    allow_duplicate: bool = Form(default=False),
):
    """Upload a lecture material, detect duplicates, link organization metadata, and process."""
    spec = validate_upload_metadata(file)
    parsed_targets = _parse_targets(targets)
    parsed_tag_names = _parse_tags_input(tags)

    subject_obj, _course_obj, _folder_obj = _validate_owned_organization_refs(
        db=db,
        user_id=current_user.id,
        subject_id=subject_id,
        course_id=course_id,
        folder_id=folder_id,
    )

    upload_dir = getattr(
        request.app.state, "upload_dir", settings.upload_dir_path
    )
    destination, storage_path, byte_size, file_hash = await save_validated_upload(
        file=file,
        spec=spec,
        upload_dir=upload_dir,
    )

    if not allow_duplicate:
        duplicate = db.scalar(
            select(Document).where(
                Document.user_id == current_user.id,
                Document.file_hash == file_hash,
            )
        )
        if duplicate is not None:
            if destination.exists():
                destination.unlink()
            safe_title = (
                (duplicate.title or duplicate.filename)
                .replace("\r", " ")
                .replace("\n", " ")[:180]
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate material detected: '{safe_title}' already exists in your library.",
                headers={
                    "X-Duplicate-Lecture-Id": str(duplicate.id),
                    "X-Duplicate-Lecture-Title": safe_title,
                },
            )

    original_filename = file.filename or f"lecture{spec.extension}"
    resolved_title = title.strip() or Path(original_filename).stem
    resolved_subject = (
        subject_obj.name
        if subject_obj is not None
        else (subject.strip() or "General")
    )
    resolved_subject_id = subject_obj.id if subject_obj is not None else None
    if resolved_subject_id is None and resolved_subject:
        matched_subject = db.scalar(
            select(Subject).where(
                Subject.user_id == current_user.id,
                func.lower(Subject.name) == resolved_subject.lower(),
            )
        )
        if matched_subject is not None:
            resolved_subject_id = matched_subject.id

    document = Document(
        user_id=current_user.id,
        title=resolved_title[:255],
        subject=resolved_subject[:150],
        subject_id=resolved_subject_id,
        course_id=course_id,
        folder_id=folder_id,
        filename=original_filename[:255],
        content_type=(file.content_type or "application/octet-stream")[:100],
        source_type=spec.source_type,
        duration="Queued...",
        file_size=byte_size,
        file_hash=file_hash,
        storage_path=storage_path,
        status="pending",
        progress=0,
        targets=parsed_targets,
    )
    if parsed_tag_names:
        document.tags = _resolve_user_tags(db, current_user.id, parsed_tag_names)

    try:
        db.add(document)
        db.flush()
        job = ProcessingJob(
            document_id=document.id,
            user_id=current_user.id,
            job_type="extraction",
            status="pending",
            stage="queued",
            progress=0,
            attempts=0,
            max_attempts=max(1, settings.CELERY_TASK_MAX_RETRIES + 1),
            queue_backend="background",
            details={"targets": parsed_targets},
        )
        db.add(job)
        db.commit()
        db.refresh(document)
        db.refresh(job)
    except Exception:
        db.rollback()
        if destination.exists():
            destination.unlink()
        raise

    _enqueue_lecture_job(
        db=db,
        request=request,
        background_tasks=background_tasks,
        document=document,
        job=job,
        upload_dir=upload_dir,
    )

    return UploadLectureResponse(
        lecture_id=str(document.id),
        status="pending",
        job_id=str(job.id),
        message="Lecture uploaded and queued for processing.",
    )


@router.get("/{lecture_id}", response_model=LectureResponse)
def get_lecture(
    lecture_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Fetch full details for a single lecture owned by the authenticated user."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    fc_counts, quiz_counts = get_lecture_counts(db, [document.id])
    latest_jobs = _get_latest_jobs_map(db, [document.id])
    return document_to_lecture_response(
        document,
        flashcard_count=fc_counts.get(document.id, 0),
        quiz_count=quiz_counts.get(document.id, 0),
        latest_job=latest_jobs.get(document.id),
    )


@router.patch("/{lecture_id}", response_model=LectureResponse)
def update_lecture(
    lecture_id: int,
    payload: UpdateLectureRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Update lecture title, subject, course, folder, tags, or archive status."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    fields_set = payload.model_fields_set
    subject_obj: Subject | None = None

    if "subject_id" in fields_set or "course_id" in fields_set or "folder_id" in fields_set:
        subject_obj, _course_obj, _folder_obj = _validate_owned_organization_refs(
            db=db,
            user_id=current_user.id,
            subject_id=payload.subject_id if "subject_id" in fields_set else None,
            course_id=payload.course_id if "course_id" in fields_set else None,
            folder_id=payload.folder_id if "folder_id" in fields_set else None,
        )
        if "subject_id" in fields_set:
            document.subject_id = payload.subject_id
        if "course_id" in fields_set:
            document.course_id = payload.course_id
        if "folder_id" in fields_set:
            document.folder_id = payload.folder_id

    if payload.title is not None:
        document.title = payload.title.strip()[:255]
    if subject_obj is not None:
        document.subject = subject_obj.name[:150]
    elif payload.subject is not None:
        document.subject = payload.subject.strip()[:150] or "General"
    if payload.tags is not None:
        document.tags = _resolve_user_tags(db, current_user.id, payload.tags)
    if payload.is_archived is not None:
        document.is_archived = payload.is_archived

    db.commit()
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    fc_counts, quiz_counts = get_lecture_counts(db, [document.id])
    latest_jobs = _get_latest_jobs_map(db, [document.id])
    return document_to_lecture_response(
        document,
        flashcard_count=fc_counts.get(document.id, 0),
        quiz_count=quiz_counts.get(document.id, 0),
        latest_job=latest_jobs.get(document.id),
    )


@router.get("/{lecture_id}/status", response_model=LectureStatusResponse)
def get_lecture_status(
    lecture_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Poll processing status and progress for an uploaded lecture."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    latest_job = _get_latest_jobs_map(db, [document.id]).get(document.id)
    normalized_status = normalize_lecture_status(document.status)
    return LectureStatusResponse(
        lecture_id=str(document.id),
        status=normalized_status,
        progress=document.progress,
        error=document.error_message,
        job_id=str(latest_job.id) if latest_job else None,
        stage=latest_job.stage if latest_job else None,
        attempts=latest_job.attempts if latest_job else None,
        max_attempts=latest_job.max_attempts if latest_job else None,
        queue_backend=latest_job.queue_backend if latest_job else None,
    )


@router.get("/{lecture_id}/jobs", response_model=list[ProcessingJobResponse])
def list_lecture_jobs(
    lecture_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=50),
):
    """Return persistent extraction/reprocess job history for an owned lecture."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    jobs = db.scalars(
        select(ProcessingJob)
        .where(ProcessingJob.document_id == document.id)
        .order_by(ProcessingJob.id.desc())
        .limit(limit)
    ).all()
    return [processing_job_to_response(job) for job in jobs]


def _resolve_stored_file_or_404(
    document: Document, request: Request
) -> Path:
    upload_dir = getattr(
        request.app.state, "upload_dir", settings.upload_dir_path
    )
    file_path = resolve_safe_stored_path(
        document.storage_path, upload_dir=upload_dir
    )
    if file_path is None or not file_path.exists() or not file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored lecture file is missing.",
        )
    return file_path


@router.get("/{lecture_id}/download")
def download_lecture(
    lecture_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Download the original uploaded lecture file after verifying ownership."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    file_path = _resolve_stored_file_or_404(document, request)

    return FileResponse(
        path=str(file_path),
        media_type=document.content_type or "application/octet-stream",
        filename=document.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/{lecture_id}/preview")
def preview_lecture_file(
    lecture_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Serve an inline preview stream of an owned uploaded file safely."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    file_path = _resolve_stored_file_or_404(document, request)

    return FileResponse(
        path=str(file_path),
        media_type=document.content_type or "application/octet-stream",
        content_disposition_type="inline",
        filename=document.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post(
    "/{lecture_id}/reprocess",
    response_model=UploadLectureResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_lecture(
    lecture_id: int,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    payload: ReprocessLectureRequest | None = Body(default=None),
):
    """Re-run extraction, chunking, and AI artifact generation for an existing lecture."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.status in {"pending", "processing"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lecture is already queued or processing.",
        )

    if payload and payload.targets is not None:
        document.targets = list(payload.targets)

    document.status = "pending"
    document.progress = 0
    document.error_message = None

    job = ProcessingJob(
        document_id=document.id,
        user_id=current_user.id,
        job_type="reprocess",
        status="pending",
        stage="queued",
        progress=0,
        attempts=0,
        max_attempts=max(1, settings.CELERY_TASK_MAX_RETRIES + 1),
        queue_backend="background",
        details={"targets": list(document.targets or [])},
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    upload_dir = getattr(
        request.app.state, "upload_dir", settings.upload_dir_path
    )
    _enqueue_lecture_job(
        db=db,
        request=request,
        background_tasks=background_tasks,
        document=document,
        job=job,
        upload_dir=upload_dir,
    )

    return UploadLectureResponse(
        lecture_id=str(document.id),
        status="pending",
        job_id=str(job.id),
        message="Lecture queued for reprocessing.",
    )


@router.post("/{lecture_id}/summarize", response_model=LectureSummaryVariantResponse)
def summarize_lecture(
    lecture_id: int,
    payload: SummarizeLectureRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Generate or retrieve a cached multi-mode grounded summary for an owned lecture."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lecture processing must finish before generating a summary mode.",
        )

    level = payload.explanation_level or current_user.preferred_explanation_level
    cache_key = f"{payload.mode}:{level}"
    variants = dict(getattr(document, "summary_variants", None) or {})

    if not payload.regenerate and cache_key in variants:
        cached = variants[cache_key]
        return LectureSummaryVariantResponse(
            lectureId=str(document.id),
            mode=payload.mode,
            explanationLevel=level,  # type: ignore[arg-type]
            summary=str(cached.get("summary") or ""),
            keyTakeaways=list(cached.get("keyTakeaways") or []),
            sections=list(cached.get("sections") or []),
            updatedAt=str(cached.get("updatedAt") or datetime.now(timezone.utc).isoformat()),
        )

    gemini_client = getattr(request.app.state, "gemini_client", None)
    generated = generate_lecture_summary(
        title=document.title or document.filename,
        subject=document.subject or "General",
        extracted_text=document.extracted_text or document.summary or "",
        segments=list(document.segments or []),
        mode=payload.mode,
        explanation_level=level,
        client=gemini_client,
    )
    updated_at = datetime.now(timezone.utc).isoformat()
    entry = {
        **generated,
        "updatedAt": updated_at,
    }
    variants[cache_key] = entry
    variants[payload.mode] = entry
    document.summary_variants = variants
    if payload.mode == "detailed" and entry.get("summary"):
        document.summary = str(entry["summary"])
        if entry.get("keyTakeaways"):
            document.key_takeaways = list(entry["keyTakeaways"])
    db.commit()

    return LectureSummaryVariantResponse(
        lectureId=str(document.id),
        mode=payload.mode,
        explanationLevel=level,  # type: ignore[arg-type]
        summary=str(entry["summary"]),
        keyTakeaways=list(entry.get("keyTakeaways") or []),
        sections=list(entry.get("sections") or []),
        updatedAt=updated_at,
    )


@router.post("/{lecture_id}/mind-map", response_model=LectureResponse)
def regenerate_lecture_mind_map(
    lecture_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Regenerate concept map nodes and edges for an owned ready lecture."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.status != "ready":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Lecture processing must finish before regenerating its concept map.",
        )

    gemini_client = getattr(request.app.state, "gemini_client", None)
    nodes, edges = generate_concept_map(
        title=document.title or document.filename,
        subject=document.subject or "General",
        extracted_text=document.extracted_text or document.summary or "",
        segments=list(document.segments or []),
        client=gemini_client,
    )
    document.concept_nodes = nodes
    document.concept_edges = edges
    db.commit()

    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    fc_counts, quiz_counts = get_lecture_counts(db, [document.id])
    latest_jobs = _get_latest_jobs_map(db, [document.id])
    return document_to_lecture_response(
        document,
        flashcard_count=fc_counts.get(document.id, 0),
        quiz_count=quiz_counts.get(document.id, 0),
        latest_job=latest_jobs.get(document.id),
    )


@router.delete("/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lecture(
    lecture_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Delete a lecture and remove its stored file from disk."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    storage_path = document.storage_path
    upload_dir = getattr(
        request.app.state, "upload_dir", settings.upload_dir_path
    )

    db.delete(document)
    db.commit()

    delete_stored_file(storage_path, upload_dir=upload_dir)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
