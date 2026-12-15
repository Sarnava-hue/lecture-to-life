import re
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_study_budget
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.study_note import StudyNote
from app.models.user import User
from app.schemas.document import format_uploaded_at
from app.schemas.notes import (
    GenerateStudyNoteRequest,
    StudyNoteResponse,
    UpdateStudyNoteRequest,
)
from app.schemas.study import study_level
from app.services.export_service import (
    export_note_to_docx_bytes,
    export_note_to_pdf_bytes,
    note_markdown,
)
from app.services.gemini_service import generate_structured_study_note

router = APIRouter(
    prefix="/api/v1/notes",
    tags=["Study Notes"],
)


def _note_to_response(note: StudyNote, document: Document | None = None) -> StudyNoteResponse:
    doc = document or getattr(note, "document", None)
    lecture_title = (doc.title or doc.filename) if doc is not None else "Lecture"
    subject = doc.subject if doc is not None else "General"
    return StudyNoteResponse(
        id=str(note.id),
        outdated=bool(doc and note.source_revision is not None and note.source_revision != doc.source_revision),
        lectureId=str(note.document_id),
        lectureTitle=lecture_title,
        subject=subject,
        title=note.title or f"{lecture_title} — Study Notes",
        summaryMode=note.summary_mode,  # type: ignore[arg-type]
        explanationLevel=study_level(note.explanation_level),  # type: ignore[arg-type]
        summaryText=note.summary_text or "",
        sections=list(note.sections or []),
        definitions=list(note.definitions or []),
        importantConcepts=list(note.important_concepts or []),
        formulas=list(note.formulas or []),
        examples=list(note.examples or []),
        comparisons=list(note.comparisons or []),
        advantagesDisadvantages=list(note.advantages_disadvantages or []),
        keyFacts=list(note.key_facts or []),
        examPoints=list(note.exam_points or []),
        revisionPoints=list(note.revision_points or []),
        sourceReferences=list(note.source_references or []),
        highlights=list(note.highlights or []),
        annotations=list(note.annotations or []),
        customMarkdown=note.custom_markdown or "",
        createdAt=format_uploaded_at(note.created_at),
        updatedAt=format_uploaded_at(note.updated_at),
    )


def _get_owned_note_or_404(note_id: int, user_id: int, db: Session) -> StudyNote:
    note = db.scalar(
        select(StudyNote)
        .options(selectinload(StudyNote.document))
        .where(StudyNote.id == note_id, StudyNote.user_id == user_id, StudyNote.trashed_at.is_(None))
    )
    if note is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Study note not found.",
        )
    return note


def _note_matches_query(note: StudyNote, q_lower: str) -> bool:
    doc = getattr(note, "document", None)
    haystack_parts = [
        note.title or "",
        note.summary_text or "",
        note.custom_markdown or "",
        (doc.title or doc.filename) if doc else "",
        doc.subject if doc else "",
        " ".join(str(c) for c in (note.important_concepts or [])),
        " ".join(str(f) for f in (note.key_facts or [])),
        " ".join(str(e) for e in (note.exam_points or [])),
        " ".join(
            f"{sec.get('heading', '')} {sec.get('explanation', '')}"
            for sec in (note.sections or [])
        ),
        " ".join(
            f"{d.get('term', '')} {d.get('definition', '')}"
            for d in (note.definitions or [])
        ),
    ]
    return q_lower in " ".join(haystack_parts).lower()


@router.get("", response_model=list[StudyNoteResponse])
def list_study_notes(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    lecture_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    """List structured study notes belonging to the authenticated user."""
    stmt = (
        select(StudyNote)
        .join(Document, StudyNote.document_id == Document.id)
        .options(selectinload(StudyNote.document).load_only(Document.id, Document.title, Document.filename, Document.subject, Document.source_revision))
        .where(StudyNote.user_id == current_user.id, StudyNote.trashed_at.is_(None), Document.is_archived.is_(False))
    )
    if lecture_id:
        try:
            doc_id = int(lecture_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid lecture_id.",
            ) from exc
        stmt = stmt.where(StudyNote.document_id == doc_id)

    notes = db.scalars(
        (stmt if q and q.strip() else stmt.limit(limit).offset(offset)).order_by(StudyNote.updated_at.desc(), StudyNote.id.desc())
    ).all()

    if q and q.strip():
        q_lower = q.strip().lower()
        notes = [n for n in notes if _note_matches_query(n, q_lower)][offset:offset + limit]

    return [_note_to_response(note) for note in notes]


@router.post(
    "/generate",
    response_model=StudyNoteResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_study_note(
    payload: GenerateStudyNoteRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Generate and persist structured study notes for an owned ready lecture."""
    try:
        doc_id = int(payload.lecture_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lectureId.",
        ) from exc

    document = db.scalar(
        select(Document).where(
            Document.id == doc_id, Document.is_archived.is_(False),
            Document.user_id == current_user.id,
        )
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found.",
        )

    if document.status != "ready":
        raise HTTPException(409, "Finish extraction before generating notes.")
    level = payload.explanation_level or study_level(current_user.preferred_explanation_level)
    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)

    structured = generate_structured_study_note(
        title=document.title or document.filename,
        subject=document.subject or "General",
        extracted_text=document.extracted_text or document.summary or "",
        summary_text=document.summary or "",
        key_takeaways=list(document.key_takeaways or []),
        segments=list(document.segments or []),
        summary_mode=payload.summary_mode,
        explanation_level=level,
        client=gemini_client,
    )

    note = StudyNote(
        source_revision=document.source_revision,
        user_id=current_user.id,
        document_id=document.id,
        title=(payload.title.strip() if payload.title else structured["title"])[:255],
        summary_mode=structured["summary_mode"],
        explanation_level=structured["explanation_level"],
        summary_text=structured["summary_text"],
        sections=structured["sections"],
        definitions=structured["definitions"],
        important_concepts=structured["important_concepts"],
        formulas=structured["formulas"],
        examples=structured["examples"],
        comparisons=structured["comparisons"],
        advantages_disadvantages=structured["advantages_disadvantages"],
        key_facts=structured["key_facts"],
        exam_points=structured["exam_points"],
        revision_points=structured["revision_points"],
        source_references=structured["source_references"],
        highlights=[],
        annotations=[],
        custom_markdown="",
    )
    db.add(note)
    db.commit()
    db.refresh(note)

    return _note_to_response(note, document=document)


@router.get("/{note_id}", response_model=StudyNoteResponse)
def get_study_note(
    note_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Fetch a single structured study note owned by the user."""
    note = _get_owned_note_or_404(note_id, current_user.id, db)
    return _note_to_response(note)


@router.patch("/{note_id}", response_model=StudyNoteResponse)
def update_study_note(
    note_id: int,
    payload: UpdateStudyNoteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Edit structured note content, highlights, annotations, or custom markdown."""
    note = _get_owned_note_or_404(note_id, current_user.id, db)

    db.refresh(note, with_for_update=True)
    if payload.expected_update and payload.expected_update != format_uploaded_at(note.updated_at):
        raise HTTPException(409, "Another tab changed this note. Copy your draft and reload to compare.")
    if payload.title is not None:
        note.title = payload.title[:255]
    if payload.summary_mode is not None:
        note.summary_mode = payload.summary_mode
    if payload.explanation_level is not None:
        note.explanation_level = payload.explanation_level
    if payload.summary_text is not None:
        note.summary_text = payload.summary_text
    if payload.sections is not None:
        note.sections = payload.sections
    if payload.definitions is not None:
        note.definitions = payload.definitions
    if payload.important_concepts is not None:
        note.important_concepts = payload.important_concepts
    if payload.formulas is not None:
        note.formulas = payload.formulas
    if payload.examples is not None:
        note.examples = payload.examples
    if payload.comparisons is not None:
        note.comparisons = payload.comparisons
    if payload.advantages_disadvantages is not None:
        note.advantages_disadvantages = payload.advantages_disadvantages
    if payload.key_facts is not None:
        note.key_facts = payload.key_facts
    if payload.exam_points is not None:
        note.exam_points = payload.exam_points
    if payload.revision_points is not None:
        note.revision_points = payload.revision_points
    if payload.source_references is not None:
        note.source_references = payload.source_references
    if payload.highlights is not None:
        note.highlights = [h.model_dump() for h in payload.highlights]
    if payload.annotations is not None:
        note.annotations = [
            a.model_dump(by_alias=True) for a in payload.annotations
        ]
    if payload.custom_markdown is not None:
        note.custom_markdown = payload.custom_markdown

    db.commit()
    note = _get_owned_note_or_404(note_id, current_user.id, db)
    return _note_to_response(note)


@router.delete("/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_study_note(
    note_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Delete an owned study note."""
    note = _get_owned_note_or_404(note_id, current_user.id, db)
    note.trashed_at = datetime.now(timezone.utc)
    db.commit()


@router.get("/trash/list")
def trash(current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    items = db.execute(select(StudyNote.id, StudyNote.title, StudyNote.trashed_at).join(Document)
                       .where(StudyNote.user_id == current_user.id, StudyNote.trashed_at.is_not(None),
                              Document.is_archived.is_(False)).order_by(StudyNote.trashed_at.desc()))
    return [{"id": str(row.id), "title": row.title, "removed": row.trashed_at} for row in items]


@router.post("/{note_id}/restore", response_model=StudyNoteResponse)
def restore_note(note_id: int, current_user: Annotated[User, Depends(get_current_user)],
                 db: Annotated[Session, Depends(get_db)]):
    note = db.scalar(select(StudyNote).join(Document).where(Document.is_archived.is_(False),
                                             StudyNote.id == note_id, StudyNote.user_id == current_user.id,
                                             StudyNote.trashed_at.is_not(None)).with_for_update())
    if not note:
        raise HTTPException(404, "Note not in trash.")
    note.trashed_at = None
    db.commit()
    return _note_to_response(note)


@router.get("/{note_id}/markdown")
def preview_markdown(note_id: int, current_user: Annotated[User, Depends(get_current_user)],
                     db: Annotated[Session, Depends(get_db)], include_personal: bool = False):
    note = _get_owned_note_or_404(note_id, current_user.id, db)
    return {"text": note_markdown(note, include_personal)}


@router.get("/{note_id}/export")
def export_study_note(
    note_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    include_personal: bool = True,
    export_format: str = Query(default="pdf", alias="format"),
):
    """Export an owned StudyNote as a downloadable PDF or DOCX document."""
    fmt = export_format.strip().lower()
    if fmt not in {"pdf", "docx"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported export format. Choose 'pdf' or 'docx'.",
        )

    note = _get_owned_note_or_404(note_id, current_user.id, db)
    doc = note.document
    lecture_title = (doc.title or doc.filename) if doc else note.title
    subject = doc.subject if doc else "General"
    safe_base = re.sub(
        r"[^A-Za-z0-9._-]+", "-", f"{note.title or lecture_title}"
    ).strip(".-")[:80]

    if fmt == "pdf":
        data = export_note_to_pdf_bytes(
            note=note, lecture_title=lecture_title, subject=subject, include_personal=include_personal
        )
        media_type = "application/pdf"
        filename = f"{safe_base or 'study-notes'}.pdf"
    else:
        data = export_note_to_docx_bytes(
            note=note, lecture_title=lecture_title, subject=subject, include_personal=include_personal
        )
        media_type = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        filename = f"{safe_base or 'study-notes'}.docx"

    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
