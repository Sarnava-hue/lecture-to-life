from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session, load_only, selectinload

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_study_budget
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.quiz import Quiz, QuizAttempt, QuizQuestion, QuizRun
from app.models.tutor import StudyActivityLog
from app.models.user import User
from app.schemas.document import format_uploaded_at
from app.schemas.study import (
    GenerateQuizRequest,
    QuizAttemptHistoryItem,
    QuizCheckQuestionRequest,
    QuizDifficulty,
    QuizDraft,
    QuizQuestionResponse,
    QuizQuestionResultSchema,
    QuizQuestionType,
    QuizResponse,
    SubmitQuizRequest,
    SubmitQuizResponse,
)
from app.services.assessment import matches_answer, validate_items
from app.services.gemini_service import generate_custom_quiz
from app.services.planned_practice import finish_practice
from app.services.quiz_scope import available_quiz

router = APIRouter(
    prefix="/api/v1/quizzes",
    tags=["Quizzes"],
)

_ALLOWED_QTYPES = {
    "mcq",
    "true_false",
    "fill_blank",
    "short_answer",
    "long_answer",
    "conceptual",
    "numerical",
}


def _normalize_qtype(raw: str | None) -> QuizQuestionType:
    if raw in _ALLOWED_QTYPES:
        return raw  # type: ignore[return-value]
    return "mcq"


def _evaluate_question_answer(
    question: QuizQuestion,
    selected_index: int | None,
    answer_text: str | None,
) -> QuizQuestionResultSchema:
    qtype = _normalize_qtype(getattr(question, "question_type", "mcq"))
    topic = getattr(question, "topic", "") or question.source_ref or ""
    options = list(question.options or [])
    canonical_text = getattr(question, "correct_answer", None) or (
        options[question.correct_index]
        if options and 0 <= question.correct_index < len(options)
        else ""
    )

    if options and qtype in {"mcq", "true_false", "numerical"}:
        is_correct = selected_index is not None and selected_index == question.correct_index
    else:
        is_correct = matches_answer(qtype, answer_text or "", canonical_text)

    return QuizQuestionResultSchema(
        prompt=question.question, choices=options, disputed=bool(question.dispute),
        needsReview=bool(answer_text and answer_text.strip() and not is_correct and
                         qtype in {"conceptual", "short_answer", "long_answer"}),
        questionId=str(question.id),
        questionType=qtype,
        topic=topic,
        selectedIndex=selected_index,
        answerText=answer_text,
        correctIndex=question.correct_index,
        correctAnswer=canonical_text,
        isCorrect=is_correct,
        explanation=question.explanation,
        sourceRef=question.source_ref,
    )


def _to_quiz_response(
    quiz: Quiz,
    doc: Document,
    attempt_scores: list[int] | None = None,
) -> QuizResponse:
    difficulty: QuizDifficulty = (
        quiz.difficulty
        if quiz.difficulty in {"Easy", "Medium", "Hard"}
        else "Medium"
    )
    scores = attempt_scores or []
    return QuizResponse(
        id=str(quiz.id),
        lectureId=str(quiz.document_id),
        lectureTitle=doc.title or doc.filename,
        subject=doc.subject or "General",
        title=quiz.title,
        difficulty=difficulty,
        topic=getattr(quiz, "topic", "") or "",
        timeLimitSeconds=getattr(quiz, "time_limit_seconds", None),
        quizMode="exam" if getattr(quiz, "quiz_mode", "practice") == "exam" else "practice",
        estimatedMinutes=quiz.estimated_minutes,
        attemptCount=len(scores),
        bestScore=max(scores) if scores else None,
        questions=[
            QuizQuestionResponse(
                id=str(q.id),
                sourceDocumentId=str(q.source_document_id or quiz.document_id),
                sourceRevision=q.source_revision, disputed=bool(q.dispute),
                questionType=_normalize_qtype(getattr(q, "question_type", "mcq")),
                topic=getattr(q, "topic", "") or "",
                question=q.question,
                options=list(q.options),
                correctIndex=None,
                explanation=None,
                sourceRef=q.source_ref,
            )
            for q in quiz.questions
        ],
    )


@router.get("", response_model=list[QuizResponse])
def list_quizzes(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    lecture_id: int | None = Query(default=None, ge=1),
):
    """List practice & exam quizzes owned by the authenticated user."""
    stmt = (
        select(Quiz, Document)
        .join(Document, Quiz.document_id == Document.id)
        .options(selectinload(Quiz.questions), load_only(Document.id, Document.subject, Document.title, Document.filename))
        .where(available_quiz(), Quiz.user_id == current_user.id, Document.is_archived.is_(False))
    )
    if lecture_id is not None:
        stmt = stmt.where((Quiz.document_id == lecture_id) | Quiz.questions.any(QuizQuestion.source_document_id == lecture_id))

    stmt = stmt.order_by(Quiz.created_at.desc(), Quiz.id.desc()).offset(offset).limit(limit)
    rows = db.execute(stmt).all()
    quiz_ids = [quiz.id for quiz, _doc in rows]
    scores_by_quiz: dict[int, list[int]] = defaultdict(list)
    if quiz_ids:
        attempt_rows = db.execute(
            select(QuizAttempt.quiz_id, QuizAttempt.score_percent).where(
                QuizAttempt.user_id == current_user.id,
                QuizAttempt.quiz_id.in_(quiz_ids), QuizAttempt.counted.is_(True),
            )
        ).all()
        for qid, score in attempt_rows:
            scores_by_quiz[qid].append(int(score))

    return [
        _to_quiz_response(quiz, doc, attempt_scores=scores_by_quiz.get(quiz.id))
        for quiz, doc in rows
    ]


@router.get("/attempts", response_model=list[QuizAttemptHistoryItem])
def list_quiz_attempts(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    quiz_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=30, ge=1, le=100),
    before: int | None = Query(default=None, ge=1),
):
    """Return chronological quiz attempt history and missed weak topics."""
    stmt = (
        select(QuizAttempt, Quiz, Document)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .join(Document, Quiz.document_id == Document.id)
        .where(QuizAttempt.user_id == current_user.id)
    )
    if quiz_id is not None:
        stmt = stmt.where(QuizAttempt.quiz_id == quiz_id)
    if before:
        stmt = stmt.where(QuizAttempt.id < before)
    stmt = stmt.where(available_quiz()).order_by(QuizAttempt.created_at.desc(), QuizAttempt.id.desc()).limit(limit)

    rows = db.execute(stmt).all()
    return [
        QuizAttemptHistoryItem(
            id=str(attempt.id),
            counted=attempt.counted,
            missed=[row for row in attempt.question_results if row.get('isCorrect') is False],
            quizId=str(quiz.id),
            quizTitle=quiz.title,
            lectureId=str(doc.id),
            subject=doc.subject or "General",
            mode=getattr(attempt, "mode", "practice") or "practice",
            scorePercent=attempt.score_percent,
            correctCount=attempt.correct_count,
            totalQuestions=attempt.total_questions,
            elapsedSeconds=attempt.elapsed_seconds,
            weakTopics=list(getattr(attempt, "weak_topics", None) or []),
            createdAt=format_uploaded_at(attempt.created_at),
        )
        for attempt, quiz, doc in rows
    ]


@router.post(
    "/generate",
    response_model=QuizResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_custom_quiz_endpoint(
    payload: GenerateQuizRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Generate a customizable multi-question-type quiz or timed exam for a lecture."""
    try:
        doc_id = int(payload.lecture_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lectureId.",
        ) from exc

    doc = db.scalar(
        select(Document).where(
            Document.id == doc_id, Document.is_archived.is_(False),
            Document.user_id == current_user.id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found.",
        )

    if doc.status != "ready":
        raise HTTPException(409, "Finish extraction before generating a quiz.")
    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)
    generated = generate_custom_quiz(
        title=doc.title or doc.filename,
        subject=doc.subject or "General",
        extracted_text=doc.extracted_text or doc.summary or "",
        segments=list(doc.segments or []),
        topic=payload.topic.strip(),
        difficulty=payload.difficulty,
        question_count=payload.question_count,
        question_types=list(payload.question_types),
        client=gemini_client,
    )

    candidates = [item for item in generated.get("questions", [])
                  if isinstance(item, dict) and item.get("question_type", "mcq") in (payload.question_types or ["mcq"])]
    generated["questions"] = validate_items(candidates, {
        seg["reference"] for seg in (doc.segments or []) if seg.get("reference")
    })[:payload.question_count]
    if not generated.get("questions"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Lecture contains insufficient extracted text to generate a quiz.",
        )

    time_limit_seconds = (
        payload.time_limit_minutes * 60 if payload.time_limit_minutes else None
    )
    est_minutes = payload.time_limit_minutes or max(
        2, len(generated["questions"]) * 2
    )

    quiz = Quiz(
        user_id=current_user.id,
        document_id=doc.id,
        title=str(generated["title"])[:255],
        difficulty=payload.difficulty,
        topic=payload.topic.strip()[:150],
        time_limit_seconds=time_limit_seconds,
        quiz_mode=payload.mode,
        estimated_minutes=est_minutes,
    )
    db.add(quiz)
    db.flush()

    for q_idx, q in enumerate(generated["questions"]):
        options = list(q.get("options") or [])
        safe_correct = int(q.get("correct_index", 0)) if options else 0
        db.add(
            QuizQuestion(
                quiz_id=quiz.id,
                source_document_id=doc.id, source_revision=doc.source_revision,
                question_index=q_idx,
                question_type=_normalize_qtype(q.get("question_type")),
                topic=str(q.get("topic") or payload.topic or doc.subject or "")[:150],
                question=str(q.get("question") or ""),
                options=options,
                correct_index=safe_correct,
                correct_answer=str(q.get("correct_answer") or "") or None,
                explanation=str(q.get("explanation") or ""),
                source_ref=str(q.get("source_ref") or "")[:255],
            )
        )

    db.commit()
    quiz = db.scalar(
        select(Quiz).options(selectinload(Quiz.questions)).where(Quiz.id == quiz.id)
    )
    assert quiz is not None
    return _to_quiz_response(quiz, doc, attempt_scores=[])


@router.post("/{quiz_id}/check", response_model=QuizQuestionResultSchema)
def check_quiz_question(
    quiz_id: int,
    payload: QuizCheckQuestionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Evaluate a single practice-mode quiz question server-side without revealing full quiz answers."""
    quiz = db.scalar(
        select(Quiz)
        .options(selectinload(Quiz.questions))
        .where(Quiz.id == quiz_id, available_quiz(), Quiz.user_id == current_user.id)
    )
    if quiz is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz not found.",
        )

    if db.scalar(select(QuizRun.id).where(
        QuizRun.quiz_id == quiz.id, QuizRun.mode == "exam", QuizRun.attempt_id.is_(None)
    )):
        raise HTTPException(409, "Finish your exam before reviewing answers.")
    question = next(
        (q for q in quiz.questions if str(q.id) == payload.question_id),
        None,
    )
    if question is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz question not found.",
        )

    return _evaluate_question_answer(
        question=question,
        selected_index=payload.selected_index,
        answer_text=payload.answer_text,
    )


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


@router.post("/{quiz_id}/runs")
def begin_quiz(
    quiz_id: int,
    mode: Literal["exam", "practice"],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    quiz = db.scalar(select(Quiz).where(Quiz.id == quiz_id, available_quiz(), Quiz.user_id == current_user.id)
                     .with_for_update())
    if not quiz:
        raise HTTPException(404, "Quiz not found.")
    run = db.scalar(select(QuizRun).where(
        QuizRun.quiz_id == quiz.id, QuizRun.attempt_id.is_(None),
    ).with_for_update())
    now = datetime.now(timezone.utc)
    if not run:
        snapshot = [{field: getattr(q, field) for field in (
            "id", "question", "question_type", "topic", "options", "correct_index", "correct_answer",
            "explanation", "source_ref", "dispute", "source_document_id", "source_revision"
        )} for q in quiz.questions]
        run = QuizRun(id=str(uuid4()), quiz_id=quiz.id, started_at=now, mode=mode, snapshot=snapshot,
                      deadline=now + timedelta(seconds=quiz.time_limit_seconds)
                      if quiz.time_limit_seconds else None)
        db.add(run)
        db.flush()
    result = {"runId": run.id, "mode": run.mode, "deadline": run.deadline,
              "elapsedSeconds": max(0, int((now - _utc(run.started_at)).total_seconds())),
              **run.draft}
    db.commit()
    return result


@router.patch("/{quiz_id}/runs/{run_id}")
def save_quiz(
    quiz_id: int,
    run_id: str,
    payload: QuizDraft,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    run = db.scalar(select(QuizRun).join(Quiz).where(
        available_quiz(), Quiz.user_id == current_user.id, QuizRun.quiz_id == quiz_id, QuizRun.id == run_id,
    ).with_for_update(of=QuizRun))
    if not run:
        raise HTTPException(404, "Attempt not found.")
    if run.attempt_id or (run.deadline and datetime.now(timezone.utc) >= _utc(run.deadline)):
        raise HTTPException(409, "Attempt closed. Only saved answers can count.")
    if payload.version != run.draft.get("version", 0):
        raise HTTPException(409, "A newer draft exists. Reload to resume it.")
    run.draft = {**payload.model_dump(by_alias=True), "version": payload.version + 1}
    db.commit()
    return {"version": payload.version + 1}


@router.post("/{quiz_id}/attempt", response_model=SubmitQuizResponse)
def submit_quiz_attempt(
    quiz_id: int,
    payload: SubmitQuizRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Grade a submitted quiz attempt server-side, identify weak topics, and record analytics."""
    quiz = db.scalar(
        select(Quiz)
        .options(selectinload(Quiz.questions))
        .where(Quiz.id == quiz_id, available_quiz(), Quiz.user_id == current_user.id)
    )
    if quiz is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Quiz not found.",
        )

    run = None
    if payload.run_id:
        run = db.scalar(select(QuizRun).where(
            QuizRun.quiz_id == quiz_id, QuizRun.id == payload.run_id).with_for_update())
        if not run:
            raise HTTPException(404, "Attempt not found.")
        if run.attempt_id:
            saved = db.get(QuizAttempt, run.attempt_id)
            return SubmitQuizResponse(
                counted=saved.counted, attemptId=str(saved.id), quizId=str(quiz.id), scorePercent=saved.score_percent,
                correctCount=saved.correct_count, totalQuestions=saved.total_questions,
                weakTopics=saved.weak_topics, results=saved.question_results,
            )
        now = datetime.now(timezone.utc)
        if run.deadline and now >= _utc(run.deadline):
            now = _utc(run.deadline)
            payload.answers = run.draft.get("answers", {})
            payload.text_answers = run.draft.get("textAnswers", {})
        payload.elapsed_seconds = max(0, int((now - _utc(run.started_at)).total_seconds()))
        payload.mode = run.mode
    elif quiz.time_limit_seconds or payload.mode == "exam" or db.scalar(
        select(QuizRun.id).where(QuizRun.quiz_id == quiz_id, QuizRun.attempt_id.is_(None))
    ):
        raise HTTPException(409, "Start or resume the quiz before submitting.")
    results: list[QuizQuestionResultSchema] = []
    correct_count = 0
    weak_topics: list[str] = []
    seen_weak: set[str] = set()

    questions = [QuizQuestion(**q) for q in run.snapshot] if run and run.snapshot else quiz.questions
    for question in questions:
        qid = str(question.id)
        graded = _evaluate_question_answer(
            question=question,
            selected_index=payload.answers.get(qid),
            answer_text=payload.text_answers.get(qid),
        )
        if graded.is_correct:
            correct_count += 1
        else:
            label = (
                getattr(question, "topic", "")
                or question.source_ref
                or quiz.topic
                or quiz.title
            ).strip()
            if label and label not in seen_weak:
                seen_weak.add(label)
                weak_topics.append(label)
        results.append(graded)

    total_questions = len(questions)
    score_percent = (
        round((correct_count / total_questions) * 100)
        if total_questions > 0
        else 0
    )

    attempt = QuizAttempt(
        user_id=current_user.id,
        quiz_id=quiz.id,
        answers=payload.answers,
        counted=not any(r.needs_review or r.disputed for r in results),
        correct_count=correct_count,
        total_questions=total_questions,
        score_percent=score_percent,
        elapsed_seconds=payload.elapsed_seconds,
        mode=payload.mode,
        weak_topics=weak_topics,
        question_results=[r.model_dump(by_alias=True) for r in results],
    )
    finish_practice(db, payload.task_id, current_user.id, quiz.document_id, "quiz", quiz.id)
    db.add(attempt)
    if run:
        db.flush()
        run.attempt_id = attempt.id
        run.draft = {}
    db.add(
        StudyActivityLog(
            user_id=current_user.id,
            document_id=quiz.document_id,
            activity_type="quiz_attempt",
            duration_seconds=0 if run else min(10800, payload.elapsed_seconds),
            cards_count=0,
        )
    )
    db.commit()
    db.refresh(attempt)

    return SubmitQuizResponse(
        counted=attempt.counted,
        attemptId=str(attempt.id),
        quizId=str(quiz.id),
        scorePercent=score_percent,
        correctCount=correct_count,
        totalQuestions=total_questions,
        weakTopics=weak_topics,
        results=results,
    )


def _owned_attempt(db, owner, attempt_id):
    item = db.scalar(select(QuizAttempt).join(Quiz).where(
        available_quiz(), QuizAttempt.user_id == owner.id, QuizAttempt.id == attempt_id).with_for_update())
    if not item:
        raise HTTPException(404, "Attempt not found.")
    return item


def _attempt_view(item):
    return SubmitQuizResponse(counted=item.counted, attemptId=str(item.id), quizId=str(item.quiz_id),
        scorePercent=item.score_percent, correctCount=item.correct_count, totalQuestions=item.total_questions,
        weakTopics=item.weak_topics, results=item.question_results)


@router.get("/attempts/{attempt_id}", response_model=SubmitQuizResponse)
def attempt_detail(attempt_id: int, current_user: Annotated[User, Depends(get_current_user)],
                   db: Annotated[Session, Depends(get_db)]):
    return _attempt_view(_owned_attempt(db, current_user, attempt_id))


class Reflection(BaseModel):
    questionId: str
    met: bool


@router.post("/attempts/{attempt_id}/reflect", response_model=SubmitQuizResponse)
def assess_response(attempt_id: int, payload: Reflection,
                    current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    attempt = _owned_attempt(db, current_user, attempt_id)
    results = [dict(row) for row in attempt.question_results]
    target = next((row for row in results if row["questionId"] == payload.questionId), None)
    if not target or not target.get("needsReview"):
        raise HTTPException(409, "This answer is already graded.")
    target.update(isCorrect=payload.met, selfAssessed=True, needsReview=False)
    attempt.question_results = results
    attempt.correct_count = sum(bool(r["isCorrect"]) for r in results)
    attempt.score_percent = round(attempt.correct_count * 100 / len(results))
    attempt.weak_topics = list(dict.fromkeys(r.get("topic") or r.get("sourceRef") or "Review"
                                             for r in results if not r["isCorrect"]))
    # Self-assessed answers remain visible in history but outside automatic mastery.
    attempt.counted = False
    db.commit()
    return _attempt_view(attempt)


class Correction(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    answer: str | None = Field(default=None, max_length=2000)


@router.patch("/{quiz_id}/questions/{question_id}")
def correct_item(quiz_id: int, question_id: int, payload: Correction,
                 current_user: Annotated[User, Depends(get_current_user)], db: Annotated[Session, Depends(get_db)]):
    quiz = db.scalar(select(Quiz).where(Quiz.id == quiz_id, available_quiz(), Quiz.user_id == current_user.id).with_for_update())
    question = next((q for q in quiz.questions if q.id == question_id), None) if quiz else None
    if not question:
        raise HTTPException(404, "Question not found.")
    if db.scalar(select(QuizRun.id).where(QuizRun.quiz_id == quiz_id, QuizRun.attempt_id.is_(None))):
        raise HTTPException(409, "Finish the current run before correcting this question.")
    if not payload.reason.strip():
        raise HTTPException(422, "Add a reason for the correction.")
    question.dispute = payload.reason.strip()
    if payload.answer is not None:
        answer = payload.answer.strip()
        if not answer or (question.options and answer not in question.options):
            raise HTTPException(422, "Choose an existing option or supply a nonempty written answer.")
        if question.options:
            question.correct_index = question.options.index(answer)
        question.correct_answer = answer
        question.explanation = payload.reason.strip()
        question.dispute = None
    db.execute(update(QuizAttempt).where(QuizAttempt.quiz_id == quiz_id).values(counted=False))
    db.commit()
    return {"disputed": bool(question.dispute)}
