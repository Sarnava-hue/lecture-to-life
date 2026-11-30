from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.flashcard import Flashcard
from app.models.lecture_chunk import LectureChunk
from app.models.processing_job import ProcessingJob
from app.models.quiz import Quiz, QuizQuestion
from app.models.study_note import StudyNote
from app.models.tutor import StudyActivityLog
from app.models.user import User
from app.services.chunking_service import chunk_segments
from app.services.extraction_service import extract_lecture_content
from app.services.gemini_service import (
    build_deterministic_study_note,
    embed_texts,
    generate_study_bundle,
)
from app.utils.file_utils import resolve_safe_stored_path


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
        document = db.get(Document, lecture_id)
        if document is None:
            return resolved_job_id

        job = _resolve_or_create_job(db, document, resolved_job_id)
        resolved_job_id = job.id
        now = datetime.now(timezone.utc)
        document.status = "processing"
        document.progress = 15
        document.error_message = None

        job.status = "processing"
        job.stage = "extracting"
        job.progress = 15
        job.attempts = max(int(job.attempts or 0), attempt)
        job.error_message = None
        if job.started_at is None:
            job.started_at = now
        db.commit()

        try:
            file_path = resolve_safe_stored_path(
                document.storage_path, upload_dir=base_upload_dir
            )
            if file_path is None:
                raise FileNotFoundError("Lecture file path could not be resolved.")

            extracted_text, segments, duration = extract_lecture_content(
                file_path=file_path,
                source_type=document.source_type,
                lecture_id=document.id,
                content_type=document.content_type,
                gemini_client=gemini_client,
            )

            document.extracted_text = extracted_text or None
            document.segments = segments
            document.duration = duration
            document.progress = 40

            job.stage = "chunking"
            job.progress = 40
            job.details = {
                **(dict(job.details) if isinstance(job.details, dict) else {}),
                "source_type": document.source_type,
                "segment_count": len(segments),
                "extracted_chars": len(extracted_text),
            }
            db.commit()

            # Replace existing chunks cleanly so reprocessing never duplicates RAG index rows.
            db.execute(
                delete(LectureChunk).where(LectureChunk.document_id == document.id)
            )
            raw_chunks = chunk_segments(segments)
            embeddings = embed_texts(
                [c["text"] for c in raw_chunks], client=gemini_client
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
                    )
                )

            document.progress = 70
            job.stage = "generating"
            job.progress = 70
            db.commit()

            owner = db.get(User, document.user_id)
            explanation_level = (
                owner.preferred_explanation_level if owner else "Intermediate"
            )
            quiz_difficulty = (
                owner.preferred_quiz_difficulty if owner else "Medium"
            )

            targets = list(document.targets or ["summary"])
            bundle = generate_study_bundle(
                title=document.title or document.filename,
                subject=document.subject or "General",
                extracted_text=extracted_text,
                segments=segments,
                targets=targets,
                explanation_level=explanation_level,
                quiz_difficulty=quiz_difficulty,
                client=gemini_client,
            )

            document.summary = (
                bundle.summary
                or (extracted_text[:400].strip() if extracted_text else "")
                or f"Uploaded {document.source_type.upper()} file ready for study."
            )
            document.key_takeaways = list(bundle.key_takeaways)
            document.concept_nodes = [n.model_dump() for n in bundle.concept_nodes]
            document.concept_edges = [e.model_dump() for e in bundle.concept_edges]

            if "flashcards" in targets:
                db.execute(
                    delete(Flashcard).where(Flashcard.document_id == document.id)
                )
                for card in bundle.flashcards:
                    db.add(
                        Flashcard(
                            user_id=document.user_id,
                            document_id=document.id,
                            front=card.front,
                            back=card.back,
                            hint=card.hint,
                            mastery="new",
                            next_review_label="New card",
                        )
                    )

            if "quiz" in targets and bundle.quiz and bundle.quiz.questions:
                existing_quizzes = (
                    db.query(Quiz)
                    .filter(Quiz.document_id == document.id)
                    .all()
                )
                for existing_quiz in existing_quizzes:
                    db.delete(existing_quiz)
                db.flush()

                quiz = Quiz(
                    user_id=document.user_id,
                    document_id=document.id,
                    title=bundle.quiz.title[:255],
                    difficulty=bundle.quiz.difficulty,
                    estimated_minutes=bundle.quiz.estimated_minutes,
                )
                db.add(quiz)
                db.flush()
                for q_index, q in enumerate(bundle.quiz.questions):
                    safe_correct = min(max(0, q.correct_index), len(q.options) - 1)
                    db.add(
                        QuizQuestion(
                            quiz_id=quiz.id,
                            question_index=q_index,
                            question=q.question,
                            options=list(q.options),
                            correct_index=safe_correct,
                            explanation=q.explanation,
                            source_ref=q.source_ref[:255],
                        )
                    )

            db.add(
                StudyActivityLog(
                    user_id=document.user_id,
                    document_id=document.id,
                    activity_type="lecture_processed",
                    duration_seconds=120,
                    cards_count=0,
                )
            )

            completed_at = datetime.now(timezone.utc)
            default_sections = [
                {
                    "heading": str(seg.get("label") or f"Section {idx}"),
                    "content": str(seg.get("text") or "")[:360].strip(),
                    "sourceRef": str(seg.get("reference") or ""),
                }
                for idx, seg in enumerate(segments[:10], start=1)
                if str(seg.get("text") or "").strip()
            ]
            detailed_variant = {
                "mode": "detailed",
                "explanationLevel": explanation_level,
                "summary": document.summary,
                "keyTakeaways": list(document.key_takeaways or []),
                "sections": default_sections,
                "updatedAt": completed_at.isoformat(),
            }
            document.summary_variants = {
                **(dict(getattr(document, "summary_variants", None) or {})),
                "detailed": detailed_variant,
                f"detailed:{explanation_level}": detailed_variant,
            }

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
                )
                .order_by(StudyNote.id.asc())
            )
            if existing_note is not None:
                existing_note.title = note_payload["title"][:255]
                existing_note.explanation_level = note_payload["explanation_level"]
                existing_note.summary_text = note_payload["summary_text"]
                existing_note.sections = note_payload["sections"]
                existing_note.definitions = note_payload["definitions"]
                existing_note.important_concepts = note_payload["important_concepts"]
                existing_note.formulas = note_payload["formulas"]
                existing_note.examples = note_payload["examples"]
                existing_note.comparisons = note_payload["comparisons"]
                existing_note.advantages_disadvantages = note_payload[
                    "advantages_disadvantages"
                ]
                existing_note.key_facts = note_payload["key_facts"]
                existing_note.exam_points = note_payload["exam_points"]
                existing_note.revision_points = note_payload["revision_points"]
                existing_note.source_references = note_payload["source_references"]
            else:
                db.add(
                    StudyNote(
                        user_id=document.user_id,
                        document_id=document.id,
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
            }
            db.commit()
            return resolved_job_id
        except Exception as exc:
            db.rollback()
            document = db.get(Document, lecture_id)
            job = db.get(ProcessingJob, resolved_job_id) if resolved_job_id else None
            is_permanent = isinstance(exc, FileNotFoundError)
            max_attempts = int(job.max_attempts) if job is not None else 1
            can_retry = (not is_permanent) and (attempt < max_attempts)

            if document is not None:
                document.status = "pending" if can_retry else "failed"
                document.progress = 0
                document.error_message = str(exc)
            if job is not None:
                job.attempts = max(int(job.attempts or 0), attempt)
                job.error_message = str(exc)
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
