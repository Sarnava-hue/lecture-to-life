import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal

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
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, defer, selectinload

from app.core.config import settings
from app.core.dependencies import get_current_token_payload, get_current_user
from app.core.rate_limit import enforce_study_budget
from app.core.security import create_access_token
from app.db.dependencies import get_db
from app.db.session import SessionLocal
from app.models.document import Document, LectureRevision
from app.models.organization import Course, Folder, Subject, Tag
from app.models.practice import StudyShare
from app.models.processing_job import ProcessingJob
from app.models.quiz import Quiz, QuizQuestion
from app.models.tutor import TutorMessage
from app.models.user import User
from app.schemas.document import (
    ALLOWED_GENERATION_TARGETS,
    DiagramEdit,
    DiagramMask,
    GenerationTarget,
    LectureResponse,
    LectureStatusResponse,
    ProcessingJobResponse,
    UpdateLectureRequest,
    UploadLectureResponse,
    document_to_lecture_response,
    format_uploaded_at,
    normalize_lecture_status,
    processing_job_to_response,
)
from app.schemas.notes import (
    LectureSummaryVariantResponse,
    SummarizeLectureRequest,
)
from app.schemas.study import study_level
from app.services import tag_service
from app.services.analytics_service import get_lecture_counts
from app.services.assessment import validate_items
from app.services.captions import caption_segments
from app.services.chunking_service import chunk_segments
from app.services.diagram_sources import masks_for, panels, render_panel, selected_panel
from app.services.gemini_service import (
    SUMMARY_VERSION,
    GeneratedStudyBundle,
    generate_concept_map,
    generate_lecture_summary,
)
from app.services.study_publication import PublishChoices, card_keys, publish_study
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
    review_changes: bool = Field(default=False, alias="reviewChanges")
    transcript: str | None = Field(default=None, max_length=settings.MAX_EXTRACTED_CHARS)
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
    if not tag_names:
        return []
    available = tag_service.user_tags(db, user_id)
    selected: dict[str, Tag] = {}
    for raw in tag_names:
        name = tag_service.label(raw)
        key = tag_service.key(name)
        if key and key not in selected:
            selected[key] = available.get(key) or Tag(user_id=user_id, name=name)
    return list(selected.values())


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

    associations = {obj.subject_id for obj in [course_obj, folder_obj] if obj and obj.subject_id is not None}
    if subject_id:
        associations.add(subject_id)
    if len(associations) > 1:
        raise HTTPException(400, "Choose a course and folder belonging to the same subject.")
    return subject_obj, course_obj, folder_obj


def _get_latest_jobs_map(
    db: Session, doc_ids: list[int]
) -> dict[int, ProcessingJob]:
    """Load the most recent ProcessingJob row per document in one query."""
    if not doc_ids:
        return {}
    latest_ids = (select(func.max(ProcessingJob.id)).where(ProcessingJob.document_id.in_(doc_ids))
                  .group_by(ProcessingJob.document_id))
    rows = db.scalars(select(ProcessingJob).where(ProcessingJob.id.in_(latest_ids)))
    return {row.document_id: row for row in rows}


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
        db.refresh(job, with_for_update=True)
        job.details = {**(job.details or {}), "fallback_reason": fallback_reason}
        job.queue_backend = queue_backend
    db.commit()


@router.get("/capabilities")
def upload_capabilities(current_user: Annotated[User, Depends(get_current_user)]):
    import shutil

    from app.utils.file_utils import ALLOWED_FORMATS

    return {"extensions": list(ALLOWED_FORMATS), "maxMB": settings.MAX_UPLOAD_SIZE_MB,
            "maxPages": settings.MAX_PDF_PAGES, "cloud": not current_user.local_only and bool(settings.GEMINI_API_KEY.strip()),
            "speech": bool(shutil.which(settings.WHISPER_CLI_PATH or "whisper")),
            "video": bool(shutil.which(settings.FFMPEG_PATH or "ffmpeg")),
            "ocr": bool(shutil.which("tesseract"))}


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
    compact: bool = Query(default=True),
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
    if compact:
        stmt = stmt.options(
            defer(Document.extracted_text), defer(Document.segments), defer(Document.summary_variants),
            defer(Document.concept_nodes), defer(Document.concept_edges), defer(Document.key_takeaways)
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
        matching_ids = [tag_id for tag_id, name in db.execute(
            select(Tag.id, Tag.name).where(Tag.user_id == current_user.id)
        ) if tag_service.key(name) == tag_service.key(tag)]
        stmt = stmt.where(Document.tags.any(Tag.id.in_(matching_ids)))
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
            compact=compact,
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
    upload_key: str | None = Form(default=None, min_length=8, max_length=80),
    captions: UploadFile | None = File(default=None),
):
    """Upload a lecture material, detect duplicates, link organization metadata, and process."""
    enforce_study_budget(request, current_user.id)
    spec = validate_upload_metadata(file)
    supplied = None
    if captions is not None:
        if spec.source_type not in {"video", "audio"}:
            raise HTTPException(422, "Attach captions only to a recording.")
        raw = await captions.read(8_000_001)
        if len(raw) > 8_000_000:
            raise HTTPException(413, "Caption file exceeds 8 MB.")
        try:
            supplied = raw.decode("utf-8-sig").strip()
        except UnicodeDecodeError as exc:
            raise HTTPException(422, "Save captions as UTF-8 text before importing.") from exc
        if not supplied or "\x00" in supplied or len(supplied) > settings.MAX_EXTRACTED_CHARS:
            raise HTTPException(422, "Check the caption length and text encoding.")
        try:
            parsed = caption_segments(supplied, 0)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if parsed is None and not (captions.filename or "").lower().endswith(".txt"):
            raise HTTPException(422, "Provide timed SRT or WebVTT captions or a plain .txt transcript.")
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

    db.execute(select(User.id).where(User.id == current_user.id).with_for_update())
    if upload_key:
        existing = db.scalar(select(Document).where(Document.user_id == current_user.id,
                                                    Document.upload_key == upload_key))
        if existing:
            destination.unlink(missing_ok=True)
            if existing.file_hash != file_hash or (supplied and supplied != existing.transcript_override):
                raise HTTPException(409, "This upload key already belongs to another file or transcript.")
            job = _get_latest_jobs_map(db, [existing.id]).get(existing.id)
            return UploadLectureResponse(lecture_id=str(existing.id), status=normalize_lecture_status(existing.status),
                                         job_id=str(job.id) if job else None, message="Upload already accepted.")
    used = db.scalar(select(func.sum(Document.file_size)).where(Document.user_id == current_user.id)) or 0
    if used + byte_size > settings.MAX_LIBRARY_MB * 1024**2:
        destination.unlink(missing_ok=True)
        raise HTTPException(413, "Library storage limit reached. Remove unused originals first.")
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
                detail={"message": f"Duplicate material detected: '{safe_title}' already exists in your library.",
                        "lectureId": str(duplicate.id), "title": safe_title},
                headers={
                    "X-Duplicate-Lecture-Id": str(duplicate.id),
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
        upload_key=upload_key,
        transcript_override=supplied,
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
    try:
        if parsed_tag_names:
            document.tags = _resolve_user_tags(db, current_user.id, parsed_tag_names)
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
            details={"targets": parsed_targets, "localOnly": current_user.local_only, "requestId": request.state.request_id},
        )
        db.add(job)
        db.commit()
    except Exception:
        db.rollback()
        if destination.exists():
            destination.unlink()
        raise

    # Once committed, a transient refresh/dispatch error must never destroy the original.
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
    db.refresh(document, with_for_update=True)
    fields_set = payload.model_fields_set
    subject_obj: Subject | None = None

    # A move can omit old associations. Drop only those incompatible with the
    # destination. Explicit conflicting selections still get a validation error.
    if "subject_id" in fields_set and payload.subject_id != document.subject_id:
        if "course_id" not in fields_set and document.course_rel and document.course_rel.subject_id not in (None, payload.subject_id):
            document.course_id = None
        if "folder_id" not in fields_set and document.folder_rel and document.folder_rel.subject_id not in (None, payload.subject_id):
            document.folder_id = None
    if "subject_id" in fields_set or "course_id" in fields_set or "folder_id" in fields_set:
        subject_obj, _course_obj, _folder_obj = _validate_owned_organization_refs(
            db=db,
            user_id=current_user.id,
            subject_id=payload.subject_id if "subject_id" in fields_set else document.subject_id,
            course_id=payload.course_id if "course_id" in fields_set else document.course_id,
            folder_id=payload.folder_id if "folder_id" in fields_set else document.folder_id,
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
        document.subject_id = None
        document.subject = payload.subject.strip()[:150] or "General"
    if payload.tags is not None:
        document.tags = _resolve_user_tags(db, current_user.id, payload.tags)
    if payload.is_archived is not None:
        document.is_archived = payload.is_archived
        if payload.is_archived:
            db.execute(StudyShare.__table__.delete().where(StudyShare.document_id == lecture_id))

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
        can_recover=processing_job_to_response(latest_job).can_recover if latest_job else False,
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


@router.post("/{lecture_id}/media-session")
def start_media_session(
    lecture_id: int,
    request: Request,
    response: Response,
    payload: Annotated[dict, Depends(get_current_token_payload)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Grant a browser player access to one recording without exposing a token in its URL."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.source_type not in {"video", "audio"}:
        raise HTTPException(400, "Choose an audio or video recording.")
    _resolve_stored_file_or_404(document, request)
    path = f"/api/v1/lectures/{lecture_id}/preview"
    token = create_access_token(data={"sub": str(current_user.id), "preview": path},
                                session_token_id=payload["jti"], expires_delta=timedelta(hours=2))
    response.set_cookie("ltl_media", token, httponly=True, path=path, max_age=7200,
                        secure=settings.ENVIRONMENT == "production" or request.url.scheme == "https",
                        samesite="strict")
    return {"path": path}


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
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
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
    db.refresh(document, with_for_update=True)
    enforce_study_budget(request, current_user.id)
    if document.status in {"pending", "processing"}:
        prior = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == lecture_id)
                          .order_by(ProcessingJob.id.desc()).limit(1).with_for_update())
        now = datetime.now(timezone.utc)
        if prior and prior.updated_at.replace(tzinfo=timezone.utc) > now - timedelta(minutes=settings.JOB_STALE_MINUTES):
            raise HTTPException(409, "Lecture is already queued or processing.")
        if prior:
            prior.status = prior.stage = "failed"
            prior.completed_at = now
            prior.error_message = "Timed out. Replaced by a new processing request."

    reviewing = bool(payload and payload.review_changes and document.extracted_text)
    if document.is_archived:
        raise HTTPException(409, "Restore the lecture before reprocessing it.")
    previous = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == lecture_id)
                         .order_by(ProcessingJob.id.desc()).limit(1))
    if previous and (previous.details or {}).get("awaitingReview"):
        raise HTTPException(409, "Apply or discard the pending study update before reprocessing.")
    supplied = document.transcript_override
    recovered = previous and previous.status == "failed" and previous.details.get("reviewChanges") and previous.proposal
    if recovered:
        supplied = previous.proposal["transcript"]
        reviewing = True
        previous.proposal = None
    if payload and "transcript" in payload.model_fields_set:
        if payload.transcript is not None and (not payload.transcript.strip() or "\x00" in payload.transcript):
            raise HTTPException(422, "Provide readable transcript text.")
        if payload.transcript:
            try:
                caption_segments(payload.transcript, lecture_id)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        supplied = payload.transcript.strip() if payload.transcript else None

    targets = list(payload.targets if payload and payload.targets is not None else document.targets or [])
    if recovered and (not payload or payload.targets is None):
        targets = previous.details["targets"]
    if not reviewing:
        document.transcript_override = supplied
        document.targets = targets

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
        proposal={"transcript": supplied} if reviewing else None,
        details={"targets": targets, "reviewChanges": reviewing,
                 "localOnly": current_user.local_only or bool(recovered and previous.details.get("localOnly")),
                 "requestId": request.state.request_id},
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


def _pending_update(db: Session, document: Document) -> ProcessingJob:
    job = db.scalar(select(ProcessingJob).where(
        ProcessingJob.document_id == document.id, ProcessingJob.user_id == document.user_id
    ).order_by(ProcessingJob.id.desc()).limit(1).with_for_update())
    if (not job or job.status != "ready" or document.status != "ready" or document.is_archived
            or not job.details.get("awaitingReview") or not job.proposal):
        raise HTTPException(409, "No current draft. Reload the lecture to see the latest changes.")
    return job


@router.get("/{lecture_id}/proposal")
def preview_study_update(
    lecture_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    job = _pending_update(db, document)
    draft = job.proposal
    targets = job.details["targets"]
    bundle = GeneratedStudyBundle.model_validate(draft["bundle"])
    existing = card_keys(db, document)
    questions = validate_items(
        [q.model_dump() for q in bundle.quiz.questions] if bundle.quiz else [],
        {s["reference"] for s in draft["segments"] if s.get("reference")},
    )
    return {
        "jobId": job.id, "expectedUpdate": format_uploaded_at(document.updated_at),
        "sourceChanged": draft["text"] != document.extracted_text,
        "segments": draft["segments"],
        "summary": (bundle.summary or draft["text"][:400].strip()) if "summary" in targets else None,
        "takeaways": bundle.key_takeaways if "summary" in targets else [],
        "concepts": [node.label for node in bundle.concept_nodes] if "conceptMap" in targets else [],
        "cards": [{"index": i, "front": c.front, "back": c.back, "source": c.source_ref,
                   "duplicate": (c.front.strip(), c.back.strip(), c.source_ref[:255]) in existing}
                  for i, c in enumerate(bundle.flashcards)] if "flashcards" in targets else [],
        "questions": [q["question"] for q in questions] if "quiz" in targets else [],
    }


@router.post("/{lecture_id}/proposal", status_code=204)
def resolve_study_update(
    lecture_id: int,
    payload: PublishChoices,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    db.refresh(document, with_for_update=True)
    job = _pending_update(db, document)
    draft = job.proposal
    if (job.id != payload.job_id or payload.expected_update != format_uploaded_at(document.updated_at)
            or document.source_revision != draft["baseRevision"]):
        raise HTTPException(409, "The lecture changed. Reload and review the current version.")
    retained = []
    if not payload.discard:
        targets = job.details["targets"]
        bundle = GeneratedStudyBundle.model_validate(draft["bundle"])
        if (((payload.summary or payload.note) and "summary" not in targets)
                or (payload.concept_map and ("conceptMap" not in targets or not bundle.concept_nodes))
                or (payload.quiz and ("quiz" not in targets or not bundle.quiz))
                or (payload.cards and "flashcards" not in targets)
                or any(i < 0 or i >= len(bundle.flashcards) for i in payload.cards)):
            raise HTTPException(422, "Select only available draft items.")
        if draft["text"] != document.extracted_text:
            if not payload.summary and document.summary:
                retained.append("summary")
            if not payload.concept_map and document.concept_nodes:
                retained.append("concept map")
        document.transcript_override = draft["transcript"]
        document.targets = targets
        chunks = chunk_segments(draft["segments"])
        if len(chunks) != len(draft["embeddings"]):
            raise HTTPException(409, "The indexing format changed. Discard this draft and regenerate.")
        publish_study(db, document, bundle, targets, draft["text"], draft["segments"],
                      draft["duration"], chunks, draft["embeddings"], draft["model"], draft["level"], payload)
    job.details = {**job.details, "awaitingReview": False, "retained": retained,
                   "revision": document.source_revision,
                   "decision": "discarded" if payload.discard else "published"}
    job.proposal = None
    db.commit()
    return Response(status_code=204)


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

    level = payload.explanation_level or study_level(current_user.preferred_explanation_level)
    cache_key = f"{payload.mode}:{level}"
    variants = dict(getattr(document, "summary_variants", None) or {})

    revision = document.source_revision
    cached = variants.get(cache_key) or {}
    if (not payload.regenerate and cached.get("generationVersion") == SUMMARY_VERSION
            and cached.get("sourceRevision") == revision):
        return LectureSummaryVariantResponse(
            lectureId=str(document.id),
            mode=payload.mode,
            explanationLevel=level,  # type: ignore[arg-type]
            generationVersion=SUMMARY_VERSION, sourceRevision=revision, method=cached.get("method", ""),
            summary=str(cached.get("summary") or ""),
            keyTakeaways=list(cached.get("keyTakeaways") or []),
            sections=list(cached.get("sections") or []),
            updatedAt=str(cached.get("updatedAt") or datetime.now(timezone.utc).isoformat()),
        )

    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)
    generated = generate_lecture_summary(
        title=document.title or document.filename,
        subject=document.subject or "General",
        extracted_text=document.extracted_text or document.summary or "",
        segments=list(document.segments or []),
        mode=payload.mode,
        explanation_level=level,
        client=gemini_client,
    )
    # Merge against the latest variants, because a different mode can finish concurrently.
    db.refresh(document, attribute_names=["summary_variants", "source_revision", "status", "is_archived"],
               with_for_update=True)
    if document.status != "ready" or document.is_archived or revision != document.source_revision:
        raise HTTPException(409, "The lecture changed. Reopen it before generating another summary.")
    variants = dict(document.summary_variants or {})
    updated_at = datetime.now(timezone.utc).isoformat()
    entry = {
        "generationVersion": SUMMARY_VERSION, "sourceRevision": revision,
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
        generationVersion=SUMMARY_VERSION, sourceRevision=revision, method=entry.get("method", ""),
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

    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)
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


class LibraryBatch(BaseModel):
    action: Literal["move", "archive", "restore"]
    versions: dict[
        Annotated[str, Field(pattern=r"^[1-9][0-9]{0,9}$")],
        Annotated[str, Field(min_length=1, max_length=64)],
    ] = Field(min_length=1, max_length=200)
    folder_id: int | None = Field(default=None, alias="folderId", ge=1)


@router.post("/library/batch", status_code=status.HTTP_204_NO_CONTENT)
def organize_library(
    payload: LibraryBatch,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Check every selected material before moving, archiving or restoring any of them."""
    ids = [int(key) for key in payload.versions]
    if (payload.action == "move") != ("folder_id" in payload.model_fields_set):
        raise HTTPException(422, "Choose a destination only for a move. Use null for the library root.")
    folder = None
    if payload.folder_id is not None:
        folder = db.scalar(select(Folder).where(
            Folder.id == payload.folder_id, Folder.user_id == current_user.id
        ).with_for_update())
        if folder is None:
            raise HTTPException(404, "Destination folder unavailable.")
    rows = db.execute(
        select(Document.id, Document.updated_at, Document.is_archived, Document.subject_id)
        .where(Document.id.in_(ids), Document.user_id == current_user.id)
        .order_by(Document.id).with_for_update()
    ).all()
    if len(rows) != len(ids):
        raise HTTPException(404, "Some materials are no longer available.")
    for row in rows:
        if format_uploaded_at(row.updated_at) != payload.versions[str(row.id)]:
            raise HTTPException(409, "The selection changed. Refresh the library before retrying.")
        if payload.action != "move" and row.is_archived != (payload.action == "restore"):
            raise HTTPException(409, "A material's archive status changed. Refresh the library.")
        if folder and folder.subject_id and folder.subject_id != row.subject_id:
            raise HTTPException(409, "Select materials from the destination folder's subject.")
    change = ({"folder_id": payload.folder_id} if payload.action == "move"
              else {"is_archived": payload.action == "archive"})
    db.execute(update(Document).where(
        Document.id.in_(ids), Document.user_id == current_user.id
    ).values(**change))
    if payload.action == "archive":
        db.execute(StudyShare.__table__.delete().where(StudyShare.document_id.in_(ids)))
    db.commit()
    return Response(status_code=204)


@router.get("/{lecture_id}/diagram/panels")
def diagram_panels(
    lecture_id: int, request: Request,
    current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)],
):
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.is_archived:
        raise HTTPException(404, "Lecture unavailable.")
    path = _resolve_stored_file_or_404(document, request)
    return [{"number": number, "title": item.title, "masks": masks_for(document.diagram_masks, number)}
            for number, item in enumerate(panels(path, document.source_type), 1)]


@router.get("/{lecture_id}/diagram/panels/{number}", response_class=Response)
def diagram_panel(
    lecture_id: int, number: int, request: Request,
    current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)],
):
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if document.is_archived:
        raise HTTPException(404, "Lecture unavailable.")
    enforce_study_budget(request, current_user.id)
    path = _resolve_stored_file_or_404(document, request)
    return Response(render_panel(path, document.source_type, number), media_type="image/png")


@router.put("/{lecture_id}/diagram", response_model=list[DiagramMask])
def save_diagram(
    lecture_id: int,
    payload: DiagramEdit,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    panel: int = Query(default=0, ge=0, le=5000),
):
    """Save private labels for one image, PDF page or Office figure."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    if panel:
        selected_panel(_resolve_stored_file_or_404(document, request), document.source_type, panel)
    elif document.source_type != "image":
        raise HTTPException(400, "Choose an image or document page for diagram practice.")
    db.refresh(document, attribute_names=["diagram_masks", "is_archived"], with_for_update=True)
    if document.is_archived:
        raise HTTPException(404, "Lecture unavailable.")
    if masks_for(document.diagram_masks, panel) != [mask.model_dump() for mask in payload.previous]:
        raise HTTPException(409, "The diagram changed elsewhere. Reopen the preview before editing.")
    if any(m.left + m.width > 100 or m.top + m.height > 100 or not m.prompt.strip()
           or not m.answer.strip() for m in payload.masks):
        raise HTTPException(422, "Each label needs a prompt, an answer and a box inside the image.")
    other = [m for m in document.diagram_masks if m.get("panel", 0) != panel]
    if len(other) + len(payload.masks) > 500:
        raise HTTPException(422, "A document can have up to 500 saved labels.")
    document.diagram_masks = other + [dict(mask.model_dump(), panel=panel) for mask in payload.masks]
    db.commit()
    return payload.masks


@router.delete("/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lecture(
    lecture_id: int,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Delete a lecture and remove its stored file from disk."""
    document = _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    db.refresh(document, with_for_update=True)
    storage_path = document.storage_path
    upload_dir = getattr(
        request.app.state, "upload_dir", settings.upload_dir_path
    )

    # All-library answers have no document foreign key. Clear the generated
    # response as well as its quotations while preserving the learner's question.
    messages = db.scalars(select(TutorMessage).where(
        TutorMessage.user_id == current_user.id, TutorMessage.document_id.is_(None),
        TutorMessage.role == "assistant",
    ).execution_options(yield_per=100))
    for message in messages:
        if any(str(c.get("lectureId")) == str(document.id) for c in message.citations or []):
            message.content = "This answer was removed because a source lecture was deleted."
            message.citations = []
    # A mixed exam copies source text. Purge the whole dependent exam and its drafts.
    dependent = select(QuizQuestion.quiz_id).where(QuizQuestion.source_document_id == lecture_id)
    for quiz in db.scalars(select(Quiz).where(Quiz.id.in_(dependent), Quiz.document_id != lecture_id,
                                               Quiz.user_id == current_user.id)):
        db.delete(quiz)
    db.execute(StudyShare.__table__.delete().where(StudyShare.document_id == lecture_id))
    db.delete(document)
    db.commit()

    delete_stored_file(storage_path, upload_dir=upload_dir)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{lecture_id}/revisions")
def lecture_revisions(lecture_id: int, current_user: Annotated[User, Depends(get_current_user)],
                      db: Annotated[Session, Depends(get_db)], before: int | None = None,
                      limit: int = Query(default=10, ge=1, le=10)):
    _get_owned_lecture_or_404(lecture_id, current_user.id, db)
    stmt = select(LectureRevision).where(LectureRevision.document_id == lecture_id)
    if before:
        stmt = stmt.where(LectureRevision.id < before)
    rows = db.scalars(stmt.order_by(LectureRevision.id.desc()).limit(limit))
    return [{"id": row.id, "savedAt": row.created_at, "content": row.content} for row in rows]
