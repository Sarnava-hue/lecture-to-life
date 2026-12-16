from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer, selectinload

from app.models.document import Document
from app.models.flashcard import Flashcard
from app.models.quiz import Quiz, QuizAttempt
from app.models.study_note import StudyNote
from app.models.tutor import StudyActivityLog
from app.models.user import User
from app.schemas.document import document_to_lecture_response, format_uploaded_at
from app.schemas.study import (
    ContinueLearningSchema,
    DashboardSummaryResponse,
    ProgressAnalyticsResponse,
    QuizScorePointSchema,
    RecentTopicSchema,
    RecommendedActivitySchema,
    SubjectMasteryPointSchema,
    UpcomingRevisionSchema,
    WeakAreaSchema,
    WeeklyStudyPointSchema,
)
from app.services.quiz_scope import available_quiz


def _as_utc_datetime(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _as_utc_date(dt: datetime) -> date:
    return _as_utc_datetime(dt).date()


def get_lecture_counts(
    db: Session, document_ids: list[int]
) -> tuple[dict[int, int], dict[int, int]]:
    """Fetch flashcard and quiz counts for a batch of lecture IDs in two queries."""
    if not document_ids:
        return {}, {}

    fc_rows = db.execute(
        select(Flashcard.document_id, func.count(Flashcard.id))
        .where(Flashcard.document_id.in_(document_ids))
        .group_by(Flashcard.document_id)
    ).all()
    quiz_rows = db.execute(
        select(Quiz.document_id, func.count(Quiz.id))
        .where(available_quiz(), Quiz.document_id.in_(document_ids))
        .group_by(Quiz.document_id)
    ).all()
    return dict(fc_rows), dict(quiz_rows)


def compute_learning_streak(active_dates: set[date], today: date) -> int:
    """Count consecutive UTC study days ending today or yesterday."""
    if not active_dates:
        return 0
    if today in active_dates:
        cursor = today
    elif (today - timedelta(days=1)) in active_dates:
        cursor = today - timedelta(days=1)
    else:
        return 0

    streak = 0
    while cursor in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def is_flashcard_due(card: Flashcard, now: datetime) -> bool:
    """Return True if a flashcard is new or scheduled at/before now."""
    if card.suspended or (card.next_review_label == "Known" and card.is_known):
        return False
    if card.next_review_at is None:
        return not card.is_known
    return _as_utc_datetime(card.next_review_at) <= now


def _build_lecture_mastery_map(
    flashcards: list[Flashcard],
    quizzes: list[Quiz],
    attempts: list[QuizAttempt],
) -> dict[int, int]:
    scores_by_doc: dict[int, list[int]] = defaultdict(list)
    mastery_points = {"mastered": 100, "learning": 50, "new": 0}
    for card in flashcards:
        if card.mastery == "new" or card.next_review_label == "Known":
            continue
        scores_by_doc[card.document_id].append(mastery_points.get(card.mastery, 0))

    quiz_doc_map = {quiz.id: quiz.document_id for quiz in quizzes}
    for attempt in attempts:
        doc_id = quiz_doc_map.get(attempt.quiz_id)
        if doc_id is not None:
            scores_by_doc[doc_id].append(attempt.score_percent)

    return {
        doc_id: round(sum(scores) / len(scores))
        for doc_id, scores in scores_by_doc.items()
        if scores
    }


def _build_recommendations(
    documents: list[Document],
    flashcards_due: int,
    quizzes: list[Quiz],
    attempts: list[QuizAttempt],
    subject_mastery: list[SubjectMasteryPointSchema],
    doc_by_id: dict[int, Document],
) -> list[RecommendedActivitySchema]:
    recommendations: list[RecommendedActivitySchema] = []

    if not documents:
        recommendations.append(
            RecommendedActivitySchema(
                id="rec-upload-first",
                title="Upload your first lecture",
                description="Add a PDF, DOCX, TXT, or audio/video lecture to generate AI notes, flashcards, and quizzes.",
                category="Getting Started",
                href="/lectures/upload",
                priority="high",
            )
        )
        return recommendations

    if flashcards_due > 0:
        recommendations.append(
            RecommendedActivitySchema(
                id="rec-due-flashcards",
                title=f"Review {flashcards_due} due flashcard{'s' if flashcards_due != 1 else ''}",
                description="Complete your active-recall queue to keep spaced-repetition intervals on track.",
                category="Flashcards",
                href="/flashcards?due=1",
                priority="high",
            )
        )

    attempted_quiz_ids = {attempt.quiz_id for attempt in attempts}
    unattempted_quiz = next(
        (quiz for quiz in quizzes if quiz.id not in attempted_quiz_ids),
        None,
    )
    if unattempted_quiz is not None:
        doc = doc_by_id.get(unattempted_quiz.document_id)
        recommendations.append(
            RecommendedActivitySchema(
                id=f"rec-quiz-{unattempted_quiz.id}",
                title=f"Take quiz: {unattempted_quiz.title}",
                description=(
                    f"Measure your understanding of {doc.title or doc.filename}."
                    if doc
                    else "Check your comprehension with instant explanations."
                ),
                category="Quiz",
                href=f"/quizzes?lectureId={unattempted_quiz.document_id}",
                priority="high",
            )
        )

    weak_subjects = [
        item for item in subject_mastery if item.mastery < 70 and item.lectures > 0
    ]
    if weak_subjects:
        weakest = min(weak_subjects, key=lambda item: item.mastery)
        weak_doc = next(
            (doc for doc in documents if (doc.subject or "General") == weakest.subject),
            documents[0],
        )
        recommendations.append(
            RecommendedActivitySchema(
                id=f"rec-weak-{weak_doc.id}",
                title=f"Reinforce {weakest.subject}",
                description=f"Current mastery is {weakest.mastery}%. Revisit notes or ask the AI Tutor targeted questions.",
                category="Revision",
                href=f"/tutor?lectureId={weak_doc.id}",
                priority="medium",
            )
        )

    ready_docs = [doc for doc in documents if doc.status == "ready"]
    if ready_docs and len(recommendations) < 4:
        latest = ready_docs[0]
        recommendations.append(
            RecommendedActivitySchema(
                id=f"rec-mindmap-{latest.id}",
                title=f"Explore concept map: {latest.title or latest.filename}",
                description="Review key concept connections visually before your next study session.",
                category="Mind Map",
                href=f"/mind-maps?lectureId={latest.id}",
                priority="low",
            )
        )

    return recommendations[:4]


def _build_upcoming_revisions(
    doc_by_id: dict[int, Document],
    due_cards_by_doc: dict[int, int],
    quizzes: list[Quiz],
    latest_score_by_quiz: dict[int, int],
) -> list[UpcomingRevisionSchema]:
    revisions: list[UpcomingRevisionSchema] = []

    for doc_id, due_count in sorted(
        due_cards_by_doc.items(), key=lambda item: item[1], reverse=True
    ):
        doc = doc_by_id.get(doc_id)
        if not doc or due_count <= 0:
            continue
        revisions.append(
            UpcomingRevisionSchema(
                lectureId=str(doc.id),
                lectureTitle=doc.title or doc.filename,
                subject=doc.subject or "General",
                dueCount=due_count,
                reason=f"{due_count} flashcard{'s' if due_count != 1 else ''} due for review",
                href=f"/flashcards?lectureId={doc.id}&due=1",
            )
        )

    for quiz in quizzes:
        score = latest_score_by_quiz.get(quiz.id)
        doc = doc_by_id.get(quiz.document_id)
        if not doc:
            continue
        if score is None or score < 75:
            reason = (
                "Quiz not attempted yet"
                if score is None
                else f"Latest quiz score {score}% — retake recommended"
            )
            revisions.append(
                UpcomingRevisionSchema(
                    lectureId=str(doc.id),
                    lectureTitle=doc.title or doc.filename,
                    subject=doc.subject or "General",
                    dueCount=1,
                    reason=reason,
                    href=f"/quizzes?lectureId={doc.id}",
                )
            )

    return revisions[:6]


def _build_weak_areas(
    doc_by_id: dict[int, Document],
    flashcards: list[Flashcard],
    quizzes: list[Quiz],
    attempts: list[QuizAttempt],
) -> list[WeakAreaSchema]:
    """Identify weak topics & lectures needing reinforcement from quiz misses & low SM-2 ease."""
    weak_list: list[WeakAreaSchema] = []
    seen_topics: set[str] = set()
    quiz_map = {q.id: q for q in quizzes}

    for attempt in reversed(list({a.quiz_id: a for a in attempts}.values())):
        quiz = quiz_map.get(attempt.quiz_id)
        doc = doc_by_id.get(quiz.document_id) if quiz else None
        if quiz is None or doc is None:
            continue
        for topic_name in getattr(attempt, "weak_topics", None) or []:
            key = f"{doc.id}:{topic_name.lower()}"
            if key in seen_topics:
                continue
            seen_topics.add(key)
            weak_list.append(
                WeakAreaSchema(
                    topic=topic_name,
                    lectureId=str(doc.id),
                    lectureTitle=doc.title or doc.filename,
                    subject=doc.subject or "General",
                    masteryPercent=attempt.score_percent,
                    reason=f"Missed during '{quiz.title}' ({attempt.score_percent}%)",
                    href=f"/tutor?lectureId={doc.id}",
                )
            )
            if len(weak_list) >= 6:
                return weak_list

        if attempt.score_percent < 75:
            key = f"quiz:{quiz.id}"
            if key not in seen_topics:
                seen_topics.add(key)
                weak_list.append(
                    WeakAreaSchema(
                        topic=quiz.topic or quiz.title,
                        lectureId=str(doc.id),
                        lectureTitle=doc.title or doc.filename,
                        subject=doc.subject or "General",
                        masteryPercent=attempt.score_percent,
                        reason=f"Latest score {attempt.score_percent}% — revisit notes or retake quiz",
                        href=f"/quizzes?lectureId={doc.id}",
                    )
                )

    struggling_cards_by_doc: dict[int, list[Flashcard]] = defaultdict(list)
    for card in flashcards:
        if card.ease_factor < 2.4 and card.mastery != "mastered":
            struggling_cards_by_doc[card.document_id].append(card)

    for doc_id, cards in struggling_cards_by_doc.items():
        if len(weak_list) >= 6:
            break
        doc = doc_by_id.get(doc_id)
        if doc is None:
            continue
        sample_topic = next((c.topic for c in cards if c.topic), doc.title or doc.filename)
        key = f"fc:{doc.id}:{sample_topic.lower()}"
        if key in seen_topics:
            continue
        seen_topics.add(key)
        weak_list.append(
            WeakAreaSchema(
                topic=sample_topic,
                lectureId=str(doc.id),
                lectureTitle=doc.title or doc.filename,
                subject=doc.subject or "General",
                masteryPercent=40,
                reason=f"{len(cards)} flashcard(s) marked hard/learning",
                href=f"/flashcards?lectureId={doc.id}",
            )
        )

    return weak_list[:6]


def _activity_by_day(db: Session, user: User, zone: ZoneInfo):
    """Group in the learner's time zone. SQLite lacks a time zone database."""
    activity = StudyActivityLog
    criteria = (
        activity.user_id == user.id,
        activity.activity_type.in_(("quiz_attempt", "flashcard_review", "tutor_ask", "study_session")),
    )
    if db.get_bind().dialect.name == "postgresql":
        day = func.date(func.timezone(zone.key, activity.created_at))
        yield from db.execute(select(day, func.sum(activity.duration_seconds), func.sum(activity.cards_count))
                              .where(*criteria).group_by(day))
    else:
        rows = db.execute(select(activity.created_at, activity.duration_seconds, activity.cards_count)
                          .where(*criteria).execution_options(yield_per=250))
        for created, seconds, cards in rows:
            yield _as_utc_datetime(created).astimezone(zone).date(), seconds, cards


def _delayed_recall(db: Session, user_id: int) -> dict:
    """Pair the first try with the first retry at least 24 hours later, once per quiz."""
    ordered = db.execute(
        select(QuizAttempt.quiz_id, QuizAttempt.created_at, QuizAttempt.score_percent)
        .join(Quiz).join(Document)
        .where(available_quiz(), QuizAttempt.user_id == user_id, QuizAttempt.counted.is_(True), Document.is_archived.is_(False))
        .order_by(QuizAttempt.quiz_id, QuizAttempt.created_at, QuizAttempt.id)
        .execution_options(yield_per=250)
    )
    current = None
    paired = False
    count = before = after = 0
    for quiz_id, created, score in ordered:
        if current != quiz_id:
            current, first, baseline, paired = quiz_id, created, score, False
        elif not paired and created >= first + timedelta(days=1):
            before += baseline
            after += score
            count += 1
            paired = True
    return {"quizzes": count, "first": round(before / count) if count else None,
            "later": round(after / count) if count else None}


def compute_user_analytics(db: Session, user: User) -> dict:
    """Compute real database-backed learning analytics and dashboard metrics."""
    now = datetime.now(timezone.utc)
    zone = ZoneInfo(user.timezone_name or "UTC")
    today = now.astimezone(zone).date()
    seven_days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    window_start = seven_days[0]

    documents = list(
        db.scalars(
            select(Document).options(
                defer(Document.extracted_text), defer(Document.segments), defer(Document.summary_variants),
                defer(Document.concept_nodes), defer(Document.concept_edges), defer(Document.key_takeaways),
                selectinload(Document.course_rel), selectinload(Document.folder_rel), selectinload(Document.tags)
            )
            .where(Document.user_id == user.id, Document.is_archived.is_(False))
            .order_by(Document.created_at.desc(), Document.id.desc())
        ).all()
    )
    doc_by_id = {doc.id: doc for doc in documents}

    flashcards = list(
        db.scalars(select(Flashcard).options(defer(Flashcard.front), defer(Flashcard.back)).where(Flashcard.suspended.is_(False), Flashcard.user_id == user.id, Flashcard.document_id.in_(doc_by_id.keys()))).all()
    )
    quizzes = list(db.scalars(select(Quiz).where(available_quiz(), Quiz.user_id == user.id, Quiz.document_id.in_(doc_by_id.keys()))).all())
    scope = (QuizAttempt.counted.is_(True), QuizAttempt.user_id == user.id, QuizAttempt.quiz_id.in_([q.id for q in quizzes]))
    newest = (QuizAttempt.created_at.desc(), QuizAttempt.id.desc())
    ranked = select(
        QuizAttempt.id, func.row_number().over(partition_by=QuizAttempt.quiz_id, order_by=newest).label("rank")
    ).where(*scope).subquery()
    attempts = list(db.scalars(
        select(QuizAttempt).options(defer(QuizAttempt.answers), defer(QuizAttempt.question_results))
        .where(QuizAttempt.id.in_(select(ranked.c.id).where(ranked.c.rank == 1)))
        .order_by(QuizAttempt.created_at, QuizAttempt.id)
    ))
    attempt_count, total_score = db.execute(
        select(func.count(QuizAttempt.id), func.sum(QuizAttempt.score_percent)).where(*scope)
    ).one()
    newest_log_ids = select(func.max(StudyActivityLog.id)).where(
        StudyActivityLog.user_id == user.id,
        StudyActivityLog.activity_type.in_(("quiz_attempt", "flashcard_review", "tutor_ask")),
        StudyActivityLog.document_id.in_(doc_by_id.keys()),
    ).group_by(StudyActivityLog.document_id)
    logs = list(db.scalars(select(StudyActivityLog).where(StudyActivityLog.id.in_(newest_log_ids))
                           .order_by(StudyActivityLog.created_at.desc(), StudyActivityLog.id.desc())))

    minutes_by_day: dict[date, float] = defaultdict(float)
    cards_by_day: dict[date, int] = defaultdict(int)
    active_dates: set[date] = set()
    total_study_seconds = 0
    study_seconds_today = 0
    cards_reviewed_today = 0

    for log_date, duration, cards in _activity_by_day(db, user, zone):
        active_dates.add(log_date)
        duration, cards = max(0, duration), max(0, cards)
        total_study_seconds += duration
        if log_date == today:
            study_seconds_today += duration
            cards_reviewed_today += cards
        if log_date >= window_start:
            minutes_by_day[log_date] += duration / 60.0
            cards_by_day[log_date] += cards

    weekly_study = [
        WeeklyStudyPointSchema(
            day=day.strftime("%a"),
            minutes=round(minutes_by_day[day]),
            cards=cards_by_day[day],
        )
        for day in seven_days
    ]

    # Rank before limiting the window so an older quiz's retry remains a retry.
    recent_attempts = db.execute(
        select(
            QuizAttempt.score_percent, Quiz.difficulty,
            func.row_number().over(
                partition_by=QuizAttempt.quiz_id, order_by=(QuizAttempt.created_at, QuizAttempt.id)
            ).label("position"),
        )
        .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
        .where(*scope).order_by(*newest).limit(20)
    ).all()[::-1]
    quiz_trend = [
        QuizScorePointSchema(
            attempt=f"Attempt {idx}", score=attempt.score_percent,
            difficulty=attempt.difficulty, firstAttempt=attempt.position == 1,
        )
        for idx, attempt in enumerate(recent_attempts, start=attempt_count - len(recent_attempts) + 1)
    ]

    lectures_by_subject: dict[str, int] = defaultdict(int)
    doc_subject_map: dict[int, str] = {}
    for doc in documents:
        subj = doc.subject or "General"
        lectures_by_subject[subj] += 1
        doc_subject_map[doc.id] = subj

    subject_scores: dict[str, list[int]] = defaultdict(list)
    due_cards_by_doc: dict[int, int] = defaultdict(int)
    flashcards_due = 0
    mastered_flashcards = 0
    mastery_points = {"mastered": 100, "learning": 50, "new": 0}

    for card in flashcards:
        subj = doc_subject_map.get(card.document_id, "General")
        if card.mastery != "new" and card.next_review_label != "Known":
            subject_scores[subj].append(mastery_points.get(card.mastery, 0))
        if card.mastery == "mastered":
            mastered_flashcards += 1
        if is_flashcard_due(card, now):
            flashcards_due += 1
            due_cards_by_doc[card.document_id] += 1

    quiz_doc_map = {quiz.id: quiz.document_id for quiz in quizzes}
    latest_score_by_quiz: dict[int, int] = {}
    latest_attempts = list({a.quiz_id: a for a in attempts}.values())
    for attempt in latest_attempts:
        latest_score_by_quiz[attempt.quiz_id] = attempt.score_percent
        doc_id = quiz_doc_map.get(attempt.quiz_id)
        if doc_id is not None:
            subj = doc_subject_map.get(doc_id, "General")
            subject_scores[subj].append(attempt.score_percent)

    subject_mastery = [
        SubjectMasteryPointSchema(
            subject=subj,
            mastery=(
                round(sum(subject_scores[subj]) / len(subject_scores[subj]))
                if subject_scores[subj]
                else 0
            ),
            lectures=count,
            observations=len(subject_scores[subj]),
        )
        for subj, count in lectures_by_subject.items()
    ]

    recent_docs = documents[:5]
    fc_counts, quiz_counts = get_lecture_counts(db, [d.id for d in recent_docs])
    recent_lectures = [
        document_to_lecture_response(
            doc,
            compact=True,
            flashcard_count=fc_counts.get(doc.id, 0),
            quiz_count=quiz_counts.get(doc.id, 0),
        )
        for doc in recent_docs
    ]

    total_lectures = len(documents)
    total_materials = total_lectures
    study_note_count = (
        db.scalar(
            select(func.count(StudyNote.id)).where(StudyNote.trashed_at.is_(None), StudyNote.user_id == user.id, StudyNote.document_id.in_(doc_by_id.keys()))
        )
        or 0
    )
    generated_notes = int(study_note_count)
    total_study_minutes = round(total_study_seconds / 60)
    average_quiz_score = round(total_score / attempt_count) if attempt_count else None
    streak_days = compute_learning_streak(active_dates, today)

    assessed = [p.mastery for p in subject_mastery if subject_scores[p.subject]]
    learning_progress_percent = round(sum(assessed) / len(assessed)) if assessed else 0

    recent_topics: list[RecentTopicSchema] = []
    seen_topic_docs: set[int] = set()
    for log in logs:
        if log.document_id is None or log.document_id in seen_topic_docs:
            continue
        doc = doc_by_id.get(log.document_id)
        if doc is None:
            continue
        seen_topic_docs.add(doc.id)
        recent_topics.append(
            RecentTopicSchema(
                lectureId=str(doc.id),
                lectureTitle=doc.title or doc.filename,
                subject=doc.subject or "General",
                activityType=log.activity_type,
                studiedAt=format_uploaded_at(log.created_at),
            )
        )
        if len(recent_topics) >= 5:
            break

    lecture_mastery_map = _build_lecture_mastery_map(flashcards, quizzes, latest_attempts)
    continue_doc: Document | None = None
    last_activity_dt: datetime | None = None
    for log in logs:
        if log.document_id and log.document_id in doc_by_id:
            candidate = doc_by_id[log.document_id]
            if candidate.status == "ready":
                continue_doc = candidate
                last_activity_dt = log.created_at
                break
    if continue_doc is None:
        continue_doc = next((d for d in documents if d.status == "ready"), None)
        if continue_doc is not None:
            last_activity_dt = continue_doc.updated_at

    continue_learning = (
        ContinueLearningSchema(
            lectureId=str(continue_doc.id),
            title=continue_doc.title or continue_doc.filename,
            subject=continue_doc.subject or "General",
            sourceType=continue_doc.source_type,
            duration=continue_doc.duration or "—",
            progressPercent=lecture_mastery_map.get(
                continue_doc.id, 0
            ),
            lastActivityAt=format_uploaded_at(
                last_activity_dt or continue_doc.created_at
            ),
            href=f"/lectures/{continue_doc.id}",
        )
        if continue_doc is not None
        else None
    )

    recommended_activities = _build_recommendations(
        documents=documents,
        flashcards_due=flashcards_due,
        quizzes=quizzes,
        attempts=attempts,
        subject_mastery=[point for point in subject_mastery if subject_scores[point.subject]],
        doc_by_id=doc_by_id,
    )
    upcoming_revisions = _build_upcoming_revisions(
        doc_by_id=doc_by_id,
        due_cards_by_doc=due_cards_by_doc,
        quizzes=quizzes,
        latest_score_by_quiz=latest_score_by_quiz,
    )
    weak_areas = _build_weak_areas(
        doc_by_id=doc_by_id,
        flashcards=flashcards,
        quizzes=quizzes,
        attempts=attempts,
    )

    return {
        "user_name": user.name or user.email.split("@")[0],
        "weekly_study": weekly_study,
        "quiz_trend": quiz_trend,
        "subject_mastery": subject_mastery,
        "recent_lectures": recent_lectures,
        "total_lectures": total_lectures,
        "total_materials": total_materials,
        "total_study_minutes": total_study_minutes,
        "generated_notes": generated_notes,
        "flashcards_due": flashcards_due,
        "total_flashcards": len(flashcards),
        "mastered_flashcards": mastered_flashcards,
        "total_quizzes": len(quizzes),
        "total_quiz_attempts": attempt_count,
        "average_quiz_score": average_quiz_score,
        "streak_days": streak_days,
        "cards_reviewed_today": cards_reviewed_today,
        "study_minutes_today": round(study_seconds_today / 60),
        "daily_cards_goal": user.daily_cards_goal,
        "daily_study_minutes_goal": user.daily_study_minutes_goal,
        "learning_progress_percent": learning_progress_percent,
        "recently_studied_topics": recent_topics,
        "recommended_activities": recommended_activities,
        "upcoming_revisions": upcoming_revisions,
        "continue_learning": continue_learning,
        "weak_areas": weak_areas,
    }


def build_progress_response(db: Session, user: User) -> ProgressAnalyticsResponse:
    data = compute_user_analytics(db, user)
    return ProgressAnalyticsResponse(
        delayedRecall=_delayed_recall(db, user.id),
        totalQuizAttempts=data["total_quiz_attempts"],
        weeklyStudy=data["weekly_study"],
        quizTrend=data["quiz_trend"],
        subjectMastery=data["subject_mastery"],
        recentLectures=data["recent_lectures"],
        totalLectures=data["total_lectures"],
        totalStudyMinutes=data["total_study_minutes"],
        totalFlashcards=data["total_flashcards"],
        flashcardsDue=data["flashcards_due"],
        totalQuizzes=data["total_quizzes"],
        averageQuizScore=data["average_quiz_score"],
        streakDays=data["streak_days"],
        weakAreas=data["weak_areas"],
    )


def build_dashboard_response(db: Session, user: User) -> DashboardSummaryResponse:
    data = compute_user_analytics(db, user)
    return DashboardSummaryResponse(
        userName=data["user_name"],
        totalLectures=data["total_lectures"],
        totalMaterials=data["total_materials"],
        totalStudyMinutes=data["total_study_minutes"],
        generatedNotes=data["generated_notes"],
        flashcardsDue=data["flashcards_due"],
        totalFlashcards=data["total_flashcards"],
        masteredFlashcards=data["mastered_flashcards"],
        totalQuizzes=data["total_quizzes"],
        totalQuizAttempts=data["total_quiz_attempts"],
        averageQuizScore=data["average_quiz_score"],
        streakDays=data["streak_days"],
        cardsReviewedToday=data["cards_reviewed_today"],
        studyMinutesToday=data["study_minutes_today"],
        dailyCardsGoal=data["daily_cards_goal"],
        dailyStudyMinutesGoal=data["daily_study_minutes_goal"],
        learningProgressPercent=data["learning_progress_percent"],
        recentLectures=data["recent_lectures"],
        recentlyStudiedTopics=data["recently_studied_topics"],
        recommendedActivities=data["recommended_activities"],
        upcomingRevisions=data["upcoming_revisions"],
        continueLearning=data["continue_learning"],
        weeklyStudy=data["weekly_study"],
        subjectMastery=data["subject_mastery"],
        weakAreas=data["weak_areas"],
    )
