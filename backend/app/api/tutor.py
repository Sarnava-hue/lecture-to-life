from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_study_budget
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.tutor import StudyActivityLog, TutorMessage
from app.models.user import User
from app.schemas.document import format_uploaded_at
from app.schemas.study import (
    TutorAskRequest,
    TutorAskResponse,
    TutorCitationSchema,
    TutorHistoryMessageResponse,
)
from app.services.rag_service import ask_tutor_with_rag

router = APIRouter(
    prefix="/api/v1/tutor",
    tags=["AI Tutor"],
)


def _resolve_optional_lecture_id(
    raw_lecture_id: str | None,
    user_id: int,
    db: Session,
) -> int | None:
    if not raw_lecture_id or raw_lecture_id.strip().lower() == "all":
        return None
    try:
        doc_id = int(raw_lecture_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lectureId.",
        ) from exc

    doc = db.scalar(
        select(Document).where(
            Document.id == doc_id,
            Document.user_id == user_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found.",
        )
    return doc.id


@router.post("/ask", response_model=TutorAskResponse)
def ask_tutor(
    payload: TutorAskRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Answer a question grounded in the user's lectures via hybrid RAG."""
    doc_id = _resolve_optional_lecture_id(
        payload.lecture_id, current_user.id, db
    )
    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)

    previous = db.scalar(select(TutorMessage.content).where(
        TutorMessage.user_id == current_user.id,
        TutorMessage.document_id == doc_id,
        TutorMessage.thread_id == payload.thread_id,
        TutorMessage.mode == payload.mode,
        TutorMessage.role == "user",
    ).order_by(TutorMessage.id.desc()).limit(1))
    answer, citations = ask_tutor_with_rag(
        db=db,
        user_id=current_user.id,
        question=payload.question.strip(),
        document_id=doc_id,
        explanation_level=current_user.preferred_explanation_level,
        mode=payload.mode,
        response_style=payload.response_style,
        gemini_client=gemini_client,
        previous_question=previous or "",
    )

    db.add(
        TutorMessage(
            thread_id=payload.thread_id,
            user_id=current_user.id,
            document_id=doc_id,
            role="user",
            mode=payload.mode,
            response_style=payload.response_style,
            content=payload.question.strip(),
            citations=[],
        )
    )
    db.add(
        TutorMessage(
            thread_id=payload.thread_id,
            user_id=current_user.id,
            document_id=doc_id,
            role="assistant",
            mode=payload.mode,
            response_style=payload.response_style,
            content=answer,
            citations=citations,
        )
    )
    db.add(
        StudyActivityLog(
            user_id=current_user.id,
            document_id=doc_id,
            activity_type="tutor_ask",
            duration_seconds=0,
            cards_count=0,
        )
    )
    db.commit()

    return TutorAskResponse(
        answer=answer,
        citations=[TutorCitationSchema(**c) for c in citations],
        mode=payload.mode,
        responseStyle=payload.response_style,
    )


@router.get("/history", response_model=list[TutorHistoryMessageResponse])
def get_tutor_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    lecture_id: str | None = Query(default=None),
    thread_id: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=100, ge=1, le=200),
    before: int | None = Query(default=None),
):
    """Return persisted AI tutor chat history for the user or a specific lecture."""
    doc_id = _resolve_optional_lecture_id(lecture_id, current_user.id, db)
    stmt = select(TutorMessage).where(TutorMessage.user_id == current_user.id)
    if before is not None:
        stmt = stmt.where(TutorMessage.id < before)
    if thread_id:
        stmt = stmt.where(TutorMessage.thread_id == thread_id, TutorMessage.document_id == doc_id)
    if doc_id is not None:
        stmt = stmt.where(TutorMessage.document_id == doc_id)
    stmt = stmt.order_by(TutorMessage.id.desc()).limit(limit)

    messages = db.scalars(stmt).all()
    return [
        TutorHistoryMessageResponse(
            id=str(m.id),
            threadId=m.thread_id,
            role="user" if m.role == "user" else "assistant",
            content=m.content,
            timestamp=format_uploaded_at(m.created_at),
            mode="general" if getattr(m, "mode", "lecture") == "general" else "lecture",
            responseStyle=getattr(m, "response_style", "explanation") or "explanation",  # type: ignore[arg-type]
            citations=[TutorCitationSchema(**c) for c in (m.citations or [])],
        )
        for m in reversed(messages)
    ]

@router.get("/threads")
def list_threads(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    lecture_id: str | None = None,
):
    from sqlalchemy import func

    doc_id = _resolve_optional_lecture_id(lecture_id, current_user.id, db)
    latest = select(func.max(TutorMessage.id)).where(
        TutorMessage.user_id == current_user.id, TutorMessage.document_id == doc_id,
        TutorMessage.role == "user",
    ).group_by(TutorMessage.thread_id)
    rows = db.scalars(select(TutorMessage).where(TutorMessage.id.in_(latest))
                      .order_by(TutorMessage.id.desc()).limit(50))
    return [{"id": row.thread_id, "title": row.content[:80]} for row in rows]
