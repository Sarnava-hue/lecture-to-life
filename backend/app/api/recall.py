"""Student-owned recall observations. Answers are checked and discarded."""

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_auth_rate_limit
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.practice import RecallObservation
from app.models.quiz import Quiz, QuizAttempt, QuizQuestion
from app.models.user import User
from app.services.assessment import matches_answer, normalize
from app.services.diagram_sources import masks_for
from app.services.quiz_scope import available_quiz

router = APIRouter(prefix="/api/v1/recall", tags=["Delayed recall"])
Owner = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


class Answer(BaseModel):
    panel: int = Field(default=0, ge=0, le=5000)
    kind: Literal["diagram", "text"]
    index: int = Field(ge=0, lt=50)
    prompt: str = Field(max_length=180)
    answer: str = Field(min_length=1, max_length=300)


@router.post("/{lecture_id}", dependencies=[Depends(enforce_auth_rate_limit)])
def record(lecture_id: int, payload: Answer, user: Owner, db: Database):
    doc = db.scalar(
        select(Document)
        .where(
            Document.user_id == user.id, Document.id == lecture_id, Document.is_archived.is_(False)
        )
        .with_for_update()
    )
    if not doc:
        raise HTTPException(404, "Lecture unavailable.")
    masks = masks_for(doc.diagram_masks, payload.panel)
    if len(masks) <= payload.index or masks[payload.index]["prompt"] != payload.prompt:
        raise HTTPException(409, "Refresh the diagram before answering.")
    expected = masks[payload.index]["answer"]
    if not payload.answer.strip():
        raise HTTPException(422, "Type an answer first.")
    correct = matches_answer("short_answer", payload.answer, expected)
    prefix = f"{payload.panel}\0" if payload.panel else ""
    item = hashlib.sha256((prefix + payload.prompt + "\0" + expected).encode()).hexdigest()
    db.add(
        RecallObservation(
            user_id=user.id, document_id=doc.id, kind=payload.kind, item=item, correct=correct
        )
    )
    db.commit()
    return {"correct": correct}


def paired(events, now):
    """For each item, pair its baseline with the first eligible response at least a day later."""
    baseline, matched, seen = {}, {}, set()
    for when, key, prompt, correct in events:
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        if prompt:
            if (key, prompt) in seen:
                continue
            seen.add((key, prompt))
        start, _ = baseline.setdefault(key, (when, correct))
        if when - start >= timedelta(days=1):
            matched.setdefault(key, correct)
    eligible = sum(now - start >= timedelta(days=1) for start, _ in baseline.values())
    return {
        "paired": len(matched),
        "eligible": eligible,
        "waiting": len(baseline) - eligible,
        "before": sum(baseline[k][1] for k in matched),
        "after": sum(matched.values()),
    }


@router.get("")
def report(user: Owner, db: Database):
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(RecallObservation)
        .join(Document)
        .where(RecallObservation.user_id == user.id, Document.is_archived.is_(False))
        .order_by(RecallObservation.created_at.desc(), RecallObservation.id.desc())
        .limit(5000)
    ).all()
    result = {
        kind: paired(
            (
                (r.created_at, (r.document_id, r.item), None, r.correct)
                for r in reversed(rows)
                if r.kind == kind
            ),
            now,
        )
        for kind in ("diagram", "text")
    }
    attempts = db.execute(
        select(QuizAttempt.created_at, QuizAttempt.question_results, Quiz.document_id)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .join(Document, Quiz.document_id == Document.id)
        .where(
            available_quiz(),
            QuizAttempt.user_id == user.id,
            QuizAttempt.counted.is_(True),
            Document.is_archived.is_(False),
        )
        .order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
        .limit(200)
    ).all()
    events = []
    ids = {
        int(q["questionId"])
        for _, answers, _ in attempts
        for q in answers
        if str(q.get("questionId", "")).isdigit()
    }
    sources = (
        dict(
            db.execute(
                select(QuizQuestion.id, QuizQuestion.source_document_id)
                .join(Quiz)
                .where(
                    Quiz.user_id == user.id,
                    QuizQuestion.id.in_(ids),
                    QuizQuestion.dispute.is_(None),
                )
            ).all()
        )
        if ids
        else {}
    )
    for when, answers, lecture in reversed(attempts):
        for q in answers:
            topic, stem = normalize(q.get("topic") or q.get("sourceRef") or ""), normalize(q.get("prompt") or "")
            qid = int(q["questionId"]) if str(q.get("questionId", "")).isdigit() else None
            if (
                topic
                and stem
                and qid in sources
                and not q.get("selfAssessed")
                and not q.get("disputed")
            ):
                events.append(
                    (when, (sources[qid] or lecture, topic), stem, bool(q.get("isCorrect")))
                )
    result["quiz"] = paired(events, now)
    return result
