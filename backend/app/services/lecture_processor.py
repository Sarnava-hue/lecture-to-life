from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document, LectureRevision
from app.models.flashcard import Flashcard
from app.models.lecture_chunk import LectureChunk
from app.models.processing_job import ProcessingJob
from app.models.quiz import Quiz, QuizQuestion
from app.models.study_note import StudyNote
from app.models.user import User
from app.schemas.study import study_level
from app.services.assessment import validate_items
from app.services.chunking_service import chunk_segments
from app.services.extraction_service import (
    ExtractionLimit,
    extract_lecture_content,
    recording_duration,
    segment_transcript,
)
from app.services.gemini_service import (
    SUMMARY_VERSION,
    build_deterministic_study_note,
    embed_texts,
    generate_study_bundle,
    sample_sections,
)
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
        supplied = document.transcript_override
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
                extracted_text, segments, duration = extract_lecture_content(
                    file_path=file_path,
                    source_type=source_type,
                    lecture_id=lecture_id,
                    content_type=mime,
                    gemini_client=gemini_client,
                )

            if len(extracted_text) > settings.MAX_EXTRACTED_CHARS:
                raise ExtractionLimit("Split this lecture into smaller files before processing.")
            if not extracted_text.strip() or not any(seg.get("text", "").strip() for seg in segments):
                raise UnreadableSource({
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

            targets = list(document.targets if document.targets is not None else ["summary"])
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
            if document.extracted_text:
                db.add(LectureRevision(document_id=lecture_id, content={
                    field: getattr(document, field) for field in (
                        "extracted_text", "segments", "summary", "key_takeaways", "summary_variants",
                        "concept_nodes", "concept_edges", "duration"
                    )
                }))
            if document.extracted_text != extracted_text or not document.source_revision:
                document.source_revision += 1
            document.extracted_text = extracted_text
            document.segments = segments
            document.duration = duration
            # Replace existing chunks cleanly so reprocessing never duplicates RAG index rows.
            db.execute(
                delete(LectureChunk).where(LectureChunk.document_id == document.id)
            )
            for chunk_data, vector in zip(raw_chunks, embeddings):
                db.add(
                    LectureChunk(
                        document_id=document.id,
                        user_id=document.user_id,
                        chunk_index=chunk_data["chunk_index"],
                        segment_id=chunk_data["segment_id"],
                        label=chunk_data["label"],
                        reference=chunk_data["reference"],
                        text=chunk_data["text"],
                        embedding=vector,
                        embedding_model=settings.GEMINI_EMBEDDING_MODEL if vector else None,
                    )
                )


            document.summary = (
                bundle.summary
                or (extracted_text[:400].strip() if extracted_text else "")
                or f"Uploaded {document.source_type.upper()} file ready for study."
            ) if "summary" in targets else ""
            document.key_takeaways = list(bundle.key_takeaways) if "summary" in targets else []
            if "conceptMap" in targets and bundle.concept_nodes:
                document.concept_nodes = [n.model_dump() for n in bundle.concept_nodes]
                document.concept_edges = [e.model_dump() for e in bundle.concept_edges]

            # Existing cards and assessments are learner-owned, including generated ones.
            # Re-indexing never resets their IDs, schedules or attempts.
            if "flashcards" in targets and not db.scalar(
                select(Flashcard.id).where(Flashcard.document_id == lecture_id).limit(1)
            ):
                for card in bundle.flashcards:
                    db.add(
                        Flashcard(
                            user_id=document.user_id,
                            document_id=document.id,
                            source_revision=document.source_revision,
                            front=card.front,
                            back=card.back,
                            hint=card.hint,
                            source_ref=card.source_ref[:255],
                            mastery="new",
                            next_review_label="New card",
                        )
                    )

            questions = validate_items(
                [q.model_dump() for q in bundle.quiz.questions] if bundle.quiz else [],
                {s["reference"] for s in segments if s.get("reference")},
            )
            if ("quiz" in targets and bundle.quiz and questions
                    and not db.scalar(select(Quiz.id).where(Quiz.document_id == lecture_id).limit(1))):
                quiz = Quiz(
                    user_id=document.user_id,
                    document_id=document.id,
                    title=bundle.quiz.title[:255],
                    difficulty=bundle.quiz.difficulty,
                    estimated_minutes=bundle.quiz.estimated_minutes,
                )
                db.add(quiz)
                db.flush()
                for q_index, q in enumerate(questions):
                    db.add(
                        QuizQuestion(
                            quiz_id=quiz.id,
                            source_revision=document.source_revision,
                            source_document_id=document.id,
                            question_index=q_index,
                            question=q["question"],
                            options=list(q["options"]),
                            correct_index=q["correct_index"],
                            explanation=q["explanation"],
                            source_ref=q["source_ref"][:255],
                        )
                    )

            completed_at = datetime.now(timezone.utc)
            default_sections = [
                {
                    "heading": str(seg.get("label") or f"Section {idx}"),
                    "content": str(seg.get("text") or "")[:360].strip(),
                    "sourceRef": str(seg.get("reference") or ""),
                }
                for idx, seg in enumerate(sample_sections(segments, 10), start=1)
                if str(seg.get("text") or "").strip()
            ]
            detailed_variant = {
                "generationVersion": SUMMARY_VERSION,
                "method": bundle.method,
                "sourceRevision": document.source_revision,
                "mode": "detailed",
                "explanationLevel": explanation_level,
                "summary": document.summary,
                "keyTakeaways": list(document.key_takeaways or []),
                "sections": default_sections,
                "updatedAt": completed_at.isoformat(),
            }
            document.summary_variants = {
                "detailed": detailed_variant,
                f"detailed:{explanation_level}": detailed_variant,
            } if "summary" in targets else {}

            note_payload = build_deterministic_study_note(
                title=document.title or document.filename,
                subject=document.subject or "General",
                summary_text=document.summary,
                key_takeaways=list(document.key_takeaways or []),
                segments=segments,
                summary_mode="detailed",
                explanation_level=explanation_level,
            )
            existing_note = db.scalar(
                select(StudyNote)
                .where(
                    StudyNote.document_id == document.id,
                    StudyNote.user_id == document.user_id,
                    StudyNote.trashed_at.is_(None),
                )
                .order_by(StudyNote.id.asc())
            )
            if "summary" in targets and existing_note is None:
                db.add(
                    StudyNote(
                        user_id=document.user_id,
                        document_id=document.id,
                        source_revision=document.source_revision,
                        title=note_payload["title"][:255],
                        summary_mode=note_payload["summary_mode"],
                        explanation_level=note_payload["explanation_level"],
                        summary_text=note_payload["summary_text"],
                        sections=note_payload["sections"],
                        definitions=note_payload["definitions"],
                        important_concepts=note_payload["important_concepts"],
                        formulas=note_payload["formulas"],
                        examples=note_payload["examples"],
                        comparisons=note_payload["comparisons"],
                        advantages_disadvantages=note_payload[
                            "advantages_disadvantages"
                        ],
                        key_facts=note_payload["key_facts"],
                        exam_points=note_payload["exam_points"],
                        revision_points=note_payload["revision_points"],
                        source_references=note_payload["source_references"],
                        highlights=[],
                        annotations=[],
                        custom_markdown="",
                    )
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
                "notesMethod": ("Preserved" if existing_note else "Source excerpts" if "summary" in targets else None),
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
                document.status = "pending" if can_retry else "failed"
                document.progress = 0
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
