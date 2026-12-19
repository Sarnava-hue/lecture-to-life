"""Publish selected study artifacts from an owner-reviewed generation in one transaction."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.document import Document, LectureRevision
from app.models.flashcard import Flashcard
from app.models.lecture_chunk import LectureChunk
from app.models.quiz import Quiz, QuizQuestion
from app.models.study_note import StudyNote
from app.services.assessment import validate_items
from app.services.gemini_service import (
    SUMMARY_VERSION,
    GeneratedStudyBundle,
    build_deterministic_study_note,
    sample_sections,
)
from app.services.pdf_reading import page_sections


class PublishChoices(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: int = Field(alias="jobId", gt=0)
    expected_update: str = Field(alias="expectedUpdate", min_length=1, max_length=64)
    discard: bool = False
    summary: bool = False
    concept_map: bool = Field(default=False, alias="conceptMap")
    note: bool = False
    cards: set[int] = Field(default_factory=set, max_length=500)
    quiz: bool = False


def card_keys(db: Session, document: Document) -> set[tuple[str, str, str]]:
    rows = db.execute(
        select(Flashcard.front, Flashcard.back, Flashcard.source_ref).where(
            Flashcard.document_id == document.id, Flashcard.user_id == document.user_id
        )
    )
    return {(front.strip(), back.strip(), ref or "") for front, back, ref in rows}


def publish_study(
    db: Session,
    document: Document,
    bundle: GeneratedStudyBundle,
    targets: list[str],
    extracted_text: str,
    segments: list[dict],
    duration: str,
    raw_chunks: list[dict],
    embeddings: list,
    embedding_model: str,
    explanation_level: str,
    choices: PublishChoices | None = None,
) -> bool:
    """Caller holds the document lock and owns the transaction."""
    lecture_id = document.id
    if document.extracted_text:
        db.add(
            LectureRevision(
                document_id=lecture_id,
                content={
                    field: getattr(document, field)
                    for field in (
                        "extracted_text",
                        "segments",
                        "summary",
                        "key_takeaways",
                        "summary_variants",
                        "concept_nodes",
                        "concept_edges",
                        "duration",
                    )
                },
            )
        )
    changed = document.extracted_text != extracted_text or not document.source_revision
    if changed:
        document.source_revision += 1
    document.extracted_text = extracted_text
    document.segments = segments
    document.duration = duration
    # Replace existing chunks cleanly so reprocessing never duplicates RAG index rows.
    db.execute(delete(LectureChunk).where(LectureChunk.document_id == document.id))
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
                embedding_model=embedding_model if vector else None,
            )
        )

    candidate_summary = (
        (
            bundle.summary
            or (extracted_text[:400].strip() if extracted_text else "")
            or f"Uploaded {document.source_type.upper()} file ready for study."
        )
        if "summary" in targets
        else ""
    )
    candidate_points = list(bundle.key_takeaways) if "summary" in targets else []
    if choices is None or choices.summary:
        document.summary = candidate_summary
        document.key_takeaways = candidate_points
    if (
        "conceptMap" in targets
        and bundle.concept_nodes
        and (choices is None or choices.concept_map)
    ):
        document.concept_nodes = [n.model_dump() for n in bundle.concept_nodes]
        document.concept_edges = [e.model_dump() for e in bundle.concept_edges]

    # Existing cards and assessments are learner-owned, including generated ones.
    # Re-indexing never resets their IDs, schedules or attempts.
    if "flashcards" in targets and (
        choices is not None
        or not db.scalar(select(Flashcard.id).where(Flashcard.document_id == lecture_id).limit(1))
    ):
        existing = card_keys(db, document) if choices else set()
        for index, card in enumerate(bundle.flashcards):
            key = (card.front.strip(), card.back.strip(), card.source_ref[:255])
            if choices and (index not in choices.cards or key in existing):
                continue
            existing.add(key)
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
    if (
        "quiz" in targets
        and bundle.quiz
        and questions
        and (
            choices.quiz
            if choices is not None
            else not db.scalar(select(Quiz.id).where(Quiz.document_id == lecture_id).limit(1))
        )
    ):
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
    default_sections = page_sections(segments) or [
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
    if choices is None or choices.summary or changed:
        document.summary_variants = (
            {
                "detailed": detailed_variant,
                f"detailed:{explanation_level}": detailed_variant,
            }
            if "summary" in targets and (choices is None or choices.summary)
            else {}
        )

    note_payload = build_deterministic_study_note(
        title=document.title or document.filename,
        subject=document.subject or "General",
        summary_text=candidate_summary,
        key_takeaways=candidate_points,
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
    if "summary" in targets and (choices.note if choices is not None else existing_note is None):
        db.add(
            StudyNote(
                user_id=document.user_id,
                document_id=document.id,
                source_revision=document.source_revision,
                title=(("Updated · " if choices else "") + note_payload["title"])[:255],
                summary_mode=note_payload["summary_mode"],
                explanation_level=note_payload["explanation_level"],
                summary_text=note_payload["summary_text"],
                sections=note_payload["sections"],
                definitions=note_payload["definitions"],
                important_concepts=note_payload["important_concepts"],
                formulas=note_payload["formulas"],
                examples=note_payload["examples"],
                comparisons=note_payload["comparisons"],
                advantages_disadvantages=note_payload["advantages_disadvantages"],
                key_facts=note_payload["key_facts"],
                exam_points=note_payload["exam_points"],
                revision_points=note_payload["revision_points"],
                source_references=note_payload["source_references"],
                highlights=[],
                annotations=[],
                custom_markdown="",
            )
        )

    return existing_note is not None
