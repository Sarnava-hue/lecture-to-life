"""Build a mixed quiz from syllabus terms and verified student-owned passages."""

import re
import secrets
from itertools import zip_longest
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.api.quizzes import _to_quiz_response
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_auth_rate_limit
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.quiz import Quiz, QuizQuestion
from app.models.user import User
from app.schemas.study import QuizResponse
from app.services.assessment import normalize
from app.services.gemini_service import _cloze

router = APIRouter(
    prefix="/api/v1/course-exams",
    tags=["Course exams"],
    dependencies=[Depends(enforce_auth_rate_limit)],
)
Owner = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


class Syllabus(BaseModel):
    lectureIds: list[int] = Field(min_length=1, max_length=20)
    objectives: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        min_length=1, max_length=30
    )
    minutes: int = Field(default=20, ge=1, le=180)
    count: int = Field(default=10, ge=1, le=40)
    title: str = Field(default="Course mock exam", max_length=150)


def _map(payload: Syllabus, user: User, db: Session, lock=False):
    query = (
        select(Document)
        .options(load_only(Document.title, Document.segments, Document.source_revision))
        .where(
            Document.user_id == user.id,
            Document.id.in_(payload.lectureIds),
            Document.status == "ready",
            Document.is_archived.is_(False),
        )
        .order_by(Document.id)
    )
    docs = list(db.scalars(query.with_for_update() if lock else query))
    if len(docs) != len(set(payload.lectureIds)):
        raise HTTPException(404, "Select only your own ready lectures.")
    if sum(len(s["text"]) for d in docs for s in d.segments) > 3000000:
        raise HTTPException(413, "Split this large syllabus into two practice sets.")
    terms = list(dict.fromkeys(normalize(t) for t in payload.objectives if normalize(t)))
    if not terms:
        raise HTTPException(422, "Enter at least one syllabus term.")
    matches = {}
    for term in terms:
        pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
        per_doc = []
        for doc in docs:
            found = []
            for section in doc.segments:
                body = section["text"]
                if not pattern.search(body):
                    continue
                for sentence in re.split(r"(?<=[.!?।])\s+|\n+", body):
                    if 12 <= len(sentence) <= 800 and pattern.search(sentence):
                        found.append((doc, section, sentence))
                        if len(found) >= 40:
                            break
                if len(found) >= 40:
                    break
            per_doc.append(found)
        matches[term] = [item for group in zip_longest(*per_doc) for item in group if item]
    return matches


@router.post("/coverage")
def coverage(payload: Syllabus, user: Owner, db: Database):
    matches = _map(payload, user, db)
    return [
        {
            "objective": term,
            "passages": [
                {
                    "lectureId": str(doc.id),
                    "title": doc.title,
                    "segmentId": section["id"],
                    "reference": section["reference"],
                    "quote": sentence,
                }
                for doc, section, sentence in passages[:5]
            ],
        }
        for term, passages in matches.items()
    ]


@router.post("", response_model=QuizResponse, status_code=201)
def create(payload: Syllabus, user: Owner, db: Database):
    matches = _map(payload, user, db, lock=True)
    previous = set(
        db.scalars(
            select(QuizQuestion.question)
            .join(Quiz)
            .where(Quiz.user_id == user.id, QuizQuestion.source_document_id.in_(payload.lectureIds))
            .order_by(QuizQuestion.id.desc())
            .limit(2000)
        )
    )
    corpus = " ".join(sentence for entries in matches.values() for _, _, sentence in entries[:5])[
        :12000
    ]
    selected = []
    used = set()
    for group in zip_longest(*matches.values()):
        for term, entry in zip(matches, group):
            if not entry:
                continue
            doc, section, sentence = entry
            if normalize(sentence) in used:
                continue
            for offset in range(4):
                candidate = _cloze(sentence, corpus, offset)
                if not candidate:
                    continue
                stem, options = candidate
                prompt = f"Complete the passage. {stem}"
                if prompt in previous:
                    continue
                answer = options[0]
                secrets.SystemRandom().shuffle(options)
                selected.append(
                    (
                        doc,
                        QuizQuestion(
                            question_index=len(selected),
                            topic=term,
                            source_document_id=doc.id,
                            source_revision=doc.source_revision,
                            question=prompt,
                            options=options,
                            correct_answer=answer,
                            correct_index=options.index(answer),
                            explanation=f"{doc.title} — {sentence}",
                            source_ref=section["reference"][:255],
                        ),
                    )
                )
                previous.add(prompt)
                used.add(normalize(sentence))
                break
            if len(selected) == payload.count:
                break
        if len(selected) == payload.count:
            break
    if not selected:
        raise HTTPException(
            422, "No fresh questions available. Try more terms, lectures or a previous quiz."
        )
    first = selected[0][0]
    quiz = Quiz(
        user_id=user.id,
        document_id=first.id,
        title=payload.title.strip() or "Course mock exam",
        topic="Syllabus practice",
        quiz_mode="exam",
        difficulty="Medium",
        time_limit_seconds=60 * payload.minutes,
        estimated_minutes=payload.minutes,
    )
    quiz.questions = [question for _, question in selected]
    db.add(quiz)
    db.commit()
    return _to_quiz_response(quiz, first)
