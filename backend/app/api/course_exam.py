"""Build a mixed quiz from syllabus terms and verified student-owned passages."""

import re
import secrets
from datetime import datetime, timedelta
from itertools import zip_longest
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.api.quizzes import _to_quiz_response
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_auth_rate_limit
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.planner import StudyPlanTask
from app.models.quiz import Quiz, QuizAttempt, QuizQuestion
from app.models.user import User
from app.schemas.study import QuizResponse
from app.services.assessment import normalize
from app.services.gemini_service import _cloze
from app.services.quiz_scope import available_quiz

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
    return build_exam(payload, user, db, matches)


def build_exam(
    payload: Syllabus, user: User, db: Session, matches: dict, practice=False, scheduled=None
):
    previous = set(
        db.scalars(
            select(QuizQuestion.question)
            .join(Quiz)
            .where(Quiz.user_id == user.id, QuizQuestion.source_document_id.in_(payload.lectureIds))
            .order_by(QuizQuestion.id.desc())
            .limit(2000)
        )
    )
    seen_blanks = {
        normalize(re.sub(r"^Complete the passage(?: from [^:]+)?:?\.?\s*", "", p))
        for p in previous
        if "_____" in p
    }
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
                if prompt in previous or normalize(stem) in seen_blanks:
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
                seen_blanks.add(normalize(stem))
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
        quiz_mode="practice" if practice else "exam",
        difficulty="Medium",
        time_limit_seconds=None if practice else 60 * payload.minutes,
        estimated_minutes=payload.minutes,
    )
    quiz.questions = [question for _, question in selected]
    db.add(quiz)
    if scheduled:
        db.flush()
        db.add(
            StudyPlanTask(
                user_id=user.id,
                document_id=first.id,
                quiz_id=quiz.id,
                title=quiz.title,
                subject=first.subject,
                task_type="quiz",
                scheduled_date=scheduled,
                duration_minutes=5,
                priority="high",
                status="pending",
                notes="Check your recall with a new question on this topic.",
            )
        )
    db.commit()
    return _to_quiz_response(quiz, first)


@router.post("/practice/{attempt_id}/{question_id}", response_model=QuizResponse, status_code=201)
def practice_miss(
    attempt_id: int, question_id: int, user: Owner, db: Database, later: bool = False
):
    if later:
        db.refresh(user, with_for_update=True)
    row = db.execute(
        select(QuizAttempt, QuizQuestion, Quiz.document_id)
        .join_from(QuizAttempt, Quiz, Quiz.id == QuizAttempt.quiz_id)
        .join(QuizQuestion, QuizQuestion.quiz_id == Quiz.id)
        .where(
            available_quiz(),
            QuizAttempt.user_id == user.id,
            QuizAttempt.id == attempt_id,
            QuizQuestion.id == question_id,
            QuizQuestion.dispute.is_(None),
        )
    ).first()
    if not row:
        raise HTTPException(404, "Practice item unavailable.")
    attempt, question, parent = row
    target = next(
        (r for r in attempt.question_results if r["questionId"] == str(question_id)), None
    )
    if not target or target.get("isCorrect") or target.get("needsReview") or target.get("disputed"):
        raise HTTPException(409, "Choose a graded missed question.")
    topic = (target.get("topic") or question.source_ref or "Review")[:150]
    doc = db.scalar(
        select(Document)
        .where(
            Document.id == (question.source_document_id or parent),
            Document.user_id == user.id,
            Document.is_archived.is_(False),
            Document.status == "ready",
        )
        .with_for_update()
    )
    if not doc or question.source_revision not in (None, doc.source_revision):
        raise HTTPException(409, "The source changed. Review the current transcript first.")
    matches = []
    for section in doc.segments:
        exact_section = section["reference"][:255] == question.source_ref
        for sentence in re.split(r"(?<=[.!?।])\s+|\n+", section["text"]):
            if 12 <= len(sentence) <= 800 and (
                exact_section or topic.casefold() in sentence.casefold()
            ):
                matches.append((doc, section, sentence))
                if len(matches) == 80:
                    break
        if len(matches) == 80:
            break
    # Prefer another sentence on the objective, then a different blank in the same source.
    matches.sort(
        key=lambda entry: (
            topic.casefold() not in entry[2].casefold(),
            entry[2] in question.explanation,
        )
    )
    scheduled = None
    if later:
        start = datetime.now(ZoneInfo(user.timezone_name)).date()
        limits = (
            list(map(int, user.week_minutes.split(",")))
            if user.week_minutes
            else [user.daily_study_minutes_goal] * 7
        )
        tasks = db.scalars(
            select(StudyPlanTask).where(
                StudyPlanTask.user_id == user.id,
                StudyPlanTask.status != "skipped",
                StudyPlanTask.scheduled_date > start,
                StudyPlanTask.scheduled_date <= start + timedelta(days=7),
            )
        ).all()
        for i in range(1, 8):
            day = start + timedelta(days=i)
            if user.exam_date and day.isoformat() >= user.exam_date:
                break
            if (
                limits[day.weekday()]
                - sum(t.duration_minutes for t in tasks if t.scheduled_date == day)
                >= 5
            ):
                scheduled = day
                break
        if not scheduled:
            raise HTTPException(
                409,
                "No five-minute opening next week before the exam. Adjust availability in Planner.",
            )
    request = Syllabus(
        lectureIds=[doc.id],
        objectives=[topic[:100]],
        minutes=5,
        count=1,
        title=f"Recall practice · {topic}"[:150],
    )
    return build_exam(request, user, db, {topic: matches}, practice=True, scheduled=scheduled)
