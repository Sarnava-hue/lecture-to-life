from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.models.user import User
from app.schemas.study import study_level
from app.services.chunking_service import chunk_segments
from app.services.extraction_service import (
    ExtractionLimit,
    extract_lecture_content,
    recording_duration,
    segment_transcript,
)
from app.services.gemini_service import (
    SUMMARY_VERSION,
    embed_texts,
    generate_study_bundle,
)
from app.services.study_publication import publish_study
from app.utils.file_utils import resolve_safe_stored_path


class UnreadableSource(ValueError):
    """No educational content was extracted."""


class RetryableProcessingError(Exception):
    """Raised when Celery should re-queue a failed lecture processing attempt."""


def _resolve_or_create_job(
    db: Session,
    document: Document,
    job_id: int | None,
) -> ProcessingJob:
    if job_id is not None:
        existing = db.get(ProcessingJob, job_id)
        if existing is not None and existing.document_id == document.id:
            return existing

    active_job = db.scalar(
        select(ProcessingJob)
        .where(
            ProcessingJob.document_id == document.id,
            ProcessingJob.status.in_(("pending", "processing")),
        )
        .order_by(ProcessingJob.id.desc())
    )
    if active_job is not None:
        return active_job

    job = ProcessingJob(
        document_id=document.id,
        user_id=document.user_id,
        job_type="extraction",
        status="processing",
        stage="extracting",
        progress=15,
        attempts=0,
        max_attempts=max(1, settings.CELERY_TASK_MAX_RETRIES + 1),
        queue_backend="background",
        details={},
    )
    db.add(job)
    db.flush()
    return job


def _run_single_attempt(
    *,
    lecture_id: int,
    session_factory: sessionmaker,
    base_upload_dir: Path,
    gemini_client: Any,
    job_id: int | None,
    attempt: int,
) -> int | None:
    """Execute one extraction -> chunking -> generation pass; return resolved job_id."""
    resolved_job_id = job_id

    with session_factory() as db:
        document = db.get(Document, lecture_id, with_for_update=True)
        if document is None:
            return resolved_job_id

        if job_id is not None:
            latest = db.scalar(select(ProcessingJob).where(
                ProcessingJob.document_id == lecture_id).order_by(ProcessingJob.id.desc()).limit(1))
            if (latest is None or latest.id != job_id or latest.status != "pending"
                    or (latest.attempts or 0) >= attempt):
                return resolved_job_id
        job = _resolve_or_create_job(db, document, resolved_job_id)
        resolved_job_id = job.id
        now = datetime.now(timezone.utc)
        document.status = "processing"
        document.progress = 15
        document.error_message = None

        if (job.details or {}).get("localOnly") or db.scalar(select(User.local_only).where(User.id == document.user_id)):
            gemini_client = False
        job.status = "processing"
        job.stage = "extracting"
        job.progress = 15
        job.attempts = max(int(job.attempts or 0), attempt)
        job.error_message = None
        if job.started_at is None:
            job.started_at = now
        reviewing = bool((job.details or {}).get("reviewChanges"))
        targets = list(job.details["targets"] if reviewing else document.targets if document.targets is not None else ["summary"])
        supplied = job.proposal["transcript"] if reviewing else document.transcript_override
        original_duration = document.duration
        storage_path, source_type, mime = document.storage_path, document.source_type, document.content_type
        db.commit()

        try:
            file_path = resolve_safe_stored_path(
                storage_path, upload_dir=base_upload_dir
            )
            if file_path is None:
                raise FileNotFoundError("Lecture file path could not be resolved.")

            if supplied:
                extracted_text, segments, duration = segment_transcript(supplied, lecture_id)
                if source_type in {"audio", "video"}:
                    known = original_duration if original_duration not in {"Queued...", "Processing..."} else None
                    duration = recording_duration(file_path) or known or (
                        duration if segments and segments[0]["label"].startswith("Caption ") else "Recording"
                    )
            else:
                def page_progress(index: int, count: int):
                    current = db.get(Document, lecture_id, with_for_update=True, populate_existing=True)
                    active = db.get(ProcessingJob, resolved_job_id, populate_existing=True)
                    if not current or not active or active.status != "processing" or active.attempts != attempt:
                        raise RuntimeError("Processing lease ended")
                    active.progress = current.progress = 15 + (index - 1) * 25 // count
                    active.stage = f"Reading page {index} of {count}"
                    active.details = {**active.details, "page": index, "pages": count}
                    active.updated_at = datetime.now(timezone.utc)
                    db.commit()

                extracted_text, segments, duration = extract_lecture_content(
                    file_path=file_path,
                    source_type=source_type,
                    lecture_id=lecture_id,
                    content_type=mime,
                    gemini_client=gemini_client,
                    summarize="summary" in targets,
                    progress=page_progress,
                )

            if len(extracted_text) > settings.MAX_EXTRACTED_CHARS:
                raise ExtractionLimit("Split this lecture into smaller files before processing.")
            if not extracted_text.strip() or not any(seg.get("text", "").strip() for seg in segments):
                raise UnreadableSource({
                    "pdf": "No PDF page could be read reliably. Start the local handwriting reader, upload a clearer scan or supply a transcript.",
                    "audio": "No speech extracted. Upload a transcript or enable transcription and retry.",
                    "video": "No readable content. Supply captions or enable transcription and retry.",
                    "image": "No readable text. Try a clearer scan or enable OCR.",
                    "ppt": "Convert this legacy presentation to PPTX or PDF and upload it again.",
                }.get(source_type, "No readable text. Try another file or enable OCR."))
            document = db.get(Document, lecture_id, with_for_update=True, populate_existing=True)
            job = db.get(ProcessingJob, resolved_job_id, populate_existing=True)
            if not document or not job or job.status != "processing" or job.attempts != attempt:
                return resolved_job_id
            document.progress = 40

            job.stage = "chunking"
            job.progress = 40
            job.details = {
                **(dict(job.details) if isinstance(job.details, dict) else {}),
                "source_type": document.source_type,
                "segment_count": len(segments),
                "unreadablePages": [s["reference"] for s in segments if source_type == "pdf" and not s["text"]],
                "studentTranscript": bool(supplied),
                "extracted_chars": len(extracted_text),
            }
            db.commit()

            raw_chunks = chunk_segments(segments)
            embeddings = embed_texts(
                [c["text"] for c in raw_chunks], client=gemini_client
            )
            document = db.get(Document, lecture_id, with_for_update=True, populate_existing=True)
            job = db.get(ProcessingJob, resolved_job_id, populate_existing=True)
            if not document or not job or job.status != "processing" or job.attempts != attempt:
                return resolved_job_id
            document.progress = 70
            job.stage = "generating"
            job.progress = 70
            db.commit()

            owner = db.get(User, document.user_id)
            explanation_level = (
                study_level(owner.preferred_explanation_level) if owner else "Intermediate"
            )
            quiz_difficulty = (
                owner.preferred_quiz_difficulty if owner else "Medium"
            )

            title, subject = document.title or document.filename, document.subject or "General"
            db.commit()
            bundle = generate_study_bundle(
                title=title,
                subject=subject,
                extracted_text=extracted_text,
                segments=segments,
                targets=targets,
                explanation_level=explanation_level,
                quiz_difficulty=quiz_difficulty,
                client=gemini_client,
            )

            # Publish all content in a single transaction. A new job owns its own lease.
            document = db.get(Document, lecture_id, with_for_update=True)
            job = db.get(ProcessingJob, resolved_job_id, populate_existing=True)
            if not document or not job or job.status != "processing" or job.attempts != attempt:
                return resolved_job_id
            completed_at = datetime.now(timezone.utc)
            existing_note = False
            if reviewing:
                # Never expose private drafts, answer keys or vectors via the job details API.
                job.proposal = {
                    "transcript": supplied, "text": extracted_text, "segments": segments,
                    "duration": duration, "bundle": bundle.model_dump(mode="json"),
                    "level": explanation_level, "baseRevision": document.source_revision,
                    "embeddings": embeddings, "model": settings.GEMINI_EMBEDDING_MODEL,
                }
            else:
                existing_note = publish_study(
                    db, document, bundle, targets, extracted_text, segments, duration,
                    raw_chunks, embeddings, settings.GEMINI_EMBEDDING_MODEL, explanation_level,
                )
            document.status = "ready"
            document.progress = 100
            document.error_message = None

            job.status = "ready"
            job.stage = "completed"
            job.progress = 100
            job.error_message = None
            job.completed_at = completed_at
            job.details = {
                **(dict(job.details) if isinstance(job.details, dict) else {}),
                "chunk_count": len(raw_chunks),
                "generation": bundle.method if targets else "Text extraction only",
                "localOnly": gemini_client is False or (not settings.GEMINI_API_KEY.strip() and gemini_client is None),
                "sourceJob": resolved_job_id,
                "revision": document.source_revision,
                "generationVersion": SUMMARY_VERSION,
                "sampledSections": min(48, len(segments)),
                "model": settings.GEMINI_MODEL if bundle.method == "AI" else None,
                "embeddingCoverage": sum(bool(v) for v in embeddings),
                "notesMethod": ("Awaiting review" if reviewing else "Preserved" if existing_note else "Source excerpts" if "summary" in targets else None),
                "awaitingReview": reviewing,
            }
            db.commit()
            return resolved_job_id
        except Exception as exc:
            db.rollback()
            document = db.get(Document, lecture_id, with_for_update=True)
            job = db.get(ProcessingJob, resolved_job_id) if resolved_job_id else None
            if not document or not job or job.attempts != attempt or job.status != "processing":
                return resolved_job_id
            is_permanent = isinstance(exc, (FileNotFoundError, UnreadableSource, ExtractionLimit))
            message = (str(exc) if isinstance(exc, (UnreadableSource, ExtractionLimit)) or settings.ENVIRONMENT == "test"
                       else "Source file unavailable. Upload it again." if is_permanent
                       else f"Could not process this file. Retry or contact support with job {resolved_job_id}.")
            max_attempts = int(job.max_attempts) if job is not None else 1
            can_retry = (not is_permanent) and (attempt < max_attempts)

            if document is not None:
                keep_published = bool(job.details.get("reviewChanges") and document.extracted_text and not can_retry)
                document.status = "pending" if can_retry else "ready" if keep_published else "failed"
                document.progress = 100 if keep_published else 0
                if not can_retry:
                    job.proposal = None
                document.error_message = message
            if job is not None:
                job.attempts = max(int(job.attempts or 0), attempt)
                job.error_message = message
                if can_retry:
                    job.status = "pending"
                    job.stage = "retrying"
                    job.progress = 0
                else:
                    job.status = "failed"
                    job.stage = "failed"
                    job.progress = 0
                    job.completed_at = datetime.now(timezone.utc)
            db.commit()

            if can_retry:
                raise RetryableProcessingError(str(exc)) from exc
            return resolved_job_id


def process_lecture_background(
    lecture_id: int,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path | None = None,
    gemini_client: Any = None,
    job_id: int | None = None,
    attempt: int = 1,
    raise_on_retryable: bool = False,
) -> None:
    """Run lecture extraction/indexing with persistent job tracking and retry support."""
    base_upload_dir = (upload_dir or settings.upload_dir_path).resolve()

    if raise_on_retryable:
        _run_single_attempt(
            lecture_id=lecture_id,
            session_factory=session_factory,
            base_upload_dir=base_upload_dir,
            gemini_client=gemini_client,
            job_id=job_id,
            attempt=attempt,
        )
        return

    current_attempt = max(1, attempt)
    current_job_id = job_id
    max_attempts = max(1, settings.CELERY_TASK_MAX_RETRIES + 1)

    with session_factory() as db:
        if current_job_id is not None:
            existing = db.get(ProcessingJob, current_job_id)
            if existing is not None:
                max_attempts = max(1, int(existing.max_attempts or max_attempts))

    while current_attempt <= max_attempts:
        try:
            _run_single_attempt(
                lecture_id=lecture_id,
                session_factory=session_factory,
                base_upload_dir=base_upload_dir,
                gemini_client=gemini_client,
                job_id=current_job_id,
                attempt=current_attempt,
            )
            return
        except RetryableProcessingError:
            current_attempt += 1
            if current_attempt > max_attempts:
                return
