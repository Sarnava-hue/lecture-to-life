from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.schemas.auth import StrId
from app.schemas.document import LectureResponse

FlashcardMastery = Literal["new", "learning", "mastered"]
ReviewRating = Literal["again", "hard", "good", "easy"]
QuizDifficulty = Literal["Easy", "Medium", "Hard"]
QuizQuestionType = Literal[
    "mcq",
    "true_false",
    "fill_blank",
    "short_answer",
    "long_answer",
    "conceptual",
    "numerical",
]
SummaryMode = Literal[
    "quick", "detailed", "topic", "chapter", "exam", "revision"
]
ExplanationLevel = Literal["Beginner", "Intermediate", "Advanced", "University"]
TutorMode = Literal["lecture", "general"]
TutorResponseStyle = Literal[
    "hint",
    "explanation",
    "step_by_step",
    "example",
    "comparison",
    "exam",
    "formula",
    "practice",
]


class FlashcardResponse(BaseModel):
    deck: str
    suspended: bool
    updated_at: str = Field(alias="updatedAt")
    outdated: bool = False
    id: StrId
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    front: str
    back: str
    hint: str | None = None
    topic: str = ""
    difficulty: str = "Medium"
    source_ref: str = Field(default="", alias="sourceRef")
    is_bookmarked: bool = Field(default=False, alias="isBookmarked")
    is_known: bool = Field(default=False, alias="isKnown")
    mastery: FlashcardMastery
    next_review_label: str = Field(alias="nextReviewLabel")
    next_review_at: str | None = Field(default=None, alias="nextReviewAt")
    is_due: bool = Field(default=True, alias="isDue")
    interval_days: int = Field(default=0, alias="intervalDays")
    repetitions: int = 0
    intervals: dict[str, str] = Field(default_factory=dict)
    ease_factor: float = Field(default=2.5, alias="easeFactor")

    model_config = ConfigDict(populate_by_name=True)


class CreateFlashcardRequest(BaseModel):
    deck: str = Field(default="General", max_length=100)
    lecture_id: str = Field(alias="lectureId")
    front: str = Field(..., min_length=1, max_length=2000)
    back: str = Field(..., min_length=1, max_length=4000)
    hint: str | None = Field(default=None, max_length=1000)
    topic: str = Field(default="", max_length=150)
    difficulty: str = Field(default="Medium", max_length=20)
    source_ref: str = Field(default="", max_length=255, alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class CardSelection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    versions: dict[
        Annotated[str, Field(pattern=r"^[1-9][0-9]{0,9}$")],
        Annotated[str, Field(min_length=1, max_length=64)],
    ] = Field(min_length=1, max_length=500)


class MergeCardsRequest(CardSelection):
    keep: int = Field(gt=0)


class OrganizeCardsRequest(CardSelection):
    action: Literal["move", "suspend", "resume"]
    destination: str | None = Field(default=None, min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$")


class UpdateFlashcardRequest(BaseModel):
    expected_update: str | None = Field(default=None, alias="expectedUpdate")
    deck: str | None = Field(default=None, max_length=100)
    suspended: bool | None = None
    front: str | None = Field(default=None, min_length=1, max_length=2000)
    back: str | None = Field(default=None, min_length=1, max_length=4000)
    hint: str | None = Field(default=None, max_length=1000)
    topic: str | None = Field(default=None, max_length=150)
    difficulty: str | None = Field(default=None, max_length=20)
    is_bookmarked: bool | None = Field(default=None, alias="isBookmarked")
    is_known: bool | None = Field(default=None, alias="isKnown")

    model_config = ConfigDict(populate_by_name=True)


class GenerateFlashcardsRequest(BaseModel):
    deck: str = Field(default="General", max_length=100)
    lecture_id: str = Field(alias="lectureId")
    topic: str = Field(default="", max_length=150)
    difficulty: str = Field(default="Medium", max_length=20)
    count: int = Field(default=5, ge=1, le=20)

    model_config = ConfigDict(populate_by_name=True)


class ReviewFlashcardRequest(BaseModel):
    reviewed_at: AwareDatetime | None = Field(default=None, alias="reviewedAt")
    previous_event: str | None = Field(default=None, alias="previousEvent", min_length=8, max_length=64)
    history_only: bool = Field(default=False, alias="historyOnly")
    task_id: int | None = Field(default=None, alias="taskId", gt=0)
    event_id: str | None = Field(default=None, alias="eventId", min_length=8, max_length=64)
    expected_update: str | None = Field(default=None, alias="expectedUpdate")
    flashcard_id: str | None = Field(default=None, alias="flashcardId")
    rating: ReviewRating
    next_mastery: FlashcardMastery | None = Field(default=None, alias="nextMastery")
    next_review_label: str | None = Field(default=None, alias="nextReviewLabel")

    model_config = ConfigDict(populate_by_name=True)


class QuizQuestionResponse(BaseModel):
    source_document_id: StrId | None = Field(default=None, alias="sourceDocumentId")
    source_revision: int | None = Field(default=None, alias="sourceRevision")
    disputed: bool = False
    id: StrId
    question_type: QuizQuestionType = Field(
        default="mcq", alias="questionType"
    )
    topic: str = ""
    question: str
    options: list[str]
    correct_index: int | None = Field(default=None, alias="correctIndex")
    explanation: str | None = None
    source_ref: str = Field(alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class QuizCheckQuestionRequest(BaseModel):
    question_id: str = Field(alias="questionId")
    selected_index: int | None = Field(
        default=None, ge=0, alias="selectedIndex"
    )
    answer_text: str | None = Field(default=None, alias="answerText")

    model_config = ConfigDict(populate_by_name=True)


class QuizQuestionResultSchema(BaseModel):
    prompt: str = ""
    choices: list[str] = Field(default_factory=list)
    needs_review: bool = Field(default=False, alias="needsReview")
    self_assessed: bool = Field(default=False, alias="selfAssessed")
    disputed: bool = False
    question_id: StrId = Field(alias="questionId")
    question_type: QuizQuestionType = Field(
        default="mcq", alias="questionType"
    )
    topic: str = ""
    selected_index: int | None = Field(default=None, alias="selectedIndex")
    answer_text: str | None = Field(default=None, alias="answerText")
    correct_index: int = Field(alias="correctIndex")
    correct_answer: str | None = Field(default=None, alias="correctAnswer")
    is_correct: bool = Field(alias="isCorrect")
    explanation: str
    source_ref: str = Field(alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class QuizResponse(BaseModel):
    id: StrId
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    title: str
    difficulty: QuizDifficulty
    topic: str = ""
    time_limit_seconds: int | None = Field(
        default=None, alias="timeLimitSeconds"
    )
    quiz_mode: Literal["practice", "exam"] = Field(
        default="practice", alias="quizMode"
    )
    estimated_minutes: int = Field(alias="estimatedMinutes")
    attempt_count: int = Field(default=0, alias="attemptCount")
    best_score: int | None = Field(default=None, alias="bestScore")
    questions: list[QuizQuestionResponse]

    model_config = ConfigDict(populate_by_name=True)


class GenerateQuizRequest(BaseModel):
    lecture_id: str = Field(alias="lectureId")
    topic: str = Field(default="", max_length=150)
    difficulty: QuizDifficulty = "Medium"
    question_count: int = Field(default=5, ge=1, le=20, alias="questionCount")
    question_types: list[QuizQuestionType] = Field(
        default_factory=lambda: ["mcq"], alias="questionTypes"
    )
    time_limit_minutes: int | None = Field(
        default=None, ge=1, le=180, alias="timeLimitMinutes"
    )
    mode: Literal["practice", "exam"] = "practice"

    model_config = ConfigDict(populate_by_name=True)


class QuizDraft(BaseModel):
    answers: dict[str, int] = Field(default_factory=dict, max_length=100)
    text_answers: dict[str, str] = Field(default_factory=dict, alias="textAnswers", max_length=100)
    index: int = Field(default=0, ge=0)
    version: int = Field(default=0, ge=0)


class SubmitQuizRequest(BaseModel):
    task_id: int | None = Field(default=None, alias="taskId", gt=0)
    run_id: str | None = Field(default=None, alias="runId")
    quiz_id: str | None = Field(default=None, alias="quizId")
    answers: dict[str, int] = Field(default_factory=dict)
    text_answers: dict[str, str] = Field(
        default_factory=dict, alias="textAnswers"
    )
    elapsed_seconds: int = Field(default=0, ge=0, alias="elapsedSeconds")
    mode: Literal["practice", "exam"] = "practice"

    model_config = ConfigDict(populate_by_name=True)


class SubmitQuizResponse(BaseModel):
    counted: bool = True
    attempt_id: StrId | None = Field(default=None, alias="attemptId")
    quiz_id: StrId = Field(alias="quizId")
    score_percent: int = Field(alias="scorePercent")
    correct_count: int = Field(alias="correctCount")
    total_questions: int = Field(alias="totalQuestions")
    weak_topics: list[str] = Field(default_factory=list, alias="weakTopics")
    results: list[QuizQuestionResultSchema] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)


class QuizAttemptHistoryItem(BaseModel):
    counted: bool = True
    missed: list[QuizQuestionResultSchema] = Field(default_factory=list)
    id: StrId
    quiz_id: StrId = Field(alias="quizId")
    quiz_title: str = Field(alias="quizTitle")
    lecture_id: StrId = Field(alias="lectureId")
    subject: str
    mode: str
    score_percent: int = Field(alias="scorePercent")
    correct_count: int = Field(alias="correctCount")
    total_questions: int = Field(alias="totalQuestions")
    elapsed_seconds: int = Field(alias="elapsedSeconds")
    weak_topics: list[str] = Field(default_factory=list, alias="weakTopics")
    created_at: str = Field(alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


def study_level(level: str) -> str:
    return "University" if level == "University Exam" else level


class TutorCitationSchema(BaseModel):
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    reference: str
    segment_id: str = Field(default="", alias="segmentId")
    quote: str = ""

    model_config = ConfigDict(populate_by_name=True)


class TutorAskRequest(BaseModel):
    thread_id: str = Field(default="default", min_length=1, max_length=64, alias="threadId")
    question: str = Field(..., min_length=1, max_length=2000)
    lecture_id: str | None = Field(default=None, alias="lectureId")
    mode: TutorMode = "lecture"
    response_style: TutorResponseStyle = Field(
        default="explanation", alias="responseStyle"
    )

    model_config = ConfigDict(populate_by_name=True)


class TutorAskResponse(BaseModel):
    answer: str
    citations: list[TutorCitationSchema]
    mode: TutorMode = "lecture"
    response_style: TutorResponseStyle = Field(
        default="explanation", alias="responseStyle"
    )

    model_config = ConfigDict(populate_by_name=True)


class TutorHistoryMessageResponse(BaseModel):
    thread_id: str = Field(alias="threadId")
    id: StrId
    role: Literal["user", "assistant"]
    content: str
    timestamp: str
    mode: TutorMode = "lecture"
    response_style: TutorResponseStyle = Field(
        default="explanation", alias="responseStyle"
    )
    citations: list[TutorCitationSchema] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)


class WeeklyStudyPointSchema(BaseModel):
    day: str
    minutes: int
    cards: int


class QuizScorePointSchema(BaseModel):
    attempt: str
    score: int
    difficulty: str
    first_attempt: bool = Field(alias="firstAttempt")


class SubjectMasteryPointSchema(BaseModel):
    observations: int = 0
    subject: str
    mastery: int
    lectures: int


class WeakAreaSchema(BaseModel):
    topic: str
    lecture_id: StrId | None = Field(default=None, alias="lectureId")
    lecture_title: str = Field(default="", alias="lectureTitle")
    subject: str
    mastery_percent: int = Field(alias="masteryPercent")
    reason: str
    href: str

    model_config = ConfigDict(populate_by_name=True)


class DelayedRecall(BaseModel):
    quizzes: int
    first: int | None
    later: int | None


class ProgressAnalyticsResponse(BaseModel):
    delayed_recall: DelayedRecall = Field(alias="delayedRecall")
    total_quiz_attempts: int = Field(alias="totalQuizAttempts")
    weekly_study: list[WeeklyStudyPointSchema] = Field(alias="weeklyStudy")
    quiz_trend: list[QuizScorePointSchema] = Field(alias="quizTrend")
    subject_mastery: list[SubjectMasteryPointSchema] = Field(alias="subjectMastery")
    recent_lectures: list[LectureResponse] = Field(alias="recentLectures")
    total_lectures: int = Field(default=0, alias="totalLectures")
    total_study_minutes: int = Field(default=0, alias="totalStudyMinutes")
    total_flashcards: int = Field(alias="totalFlashcards")
    flashcards_due: int = Field(default=0, alias="flashcardsDue")
    total_quizzes: int = Field(alias="totalQuizzes")
    average_quiz_score: int | None = Field(default=None, alias="averageQuizScore")
    streak_days: int = Field(default=0, alias="streakDays")
    weak_areas: list[WeakAreaSchema] = Field(default_factory=list, alias="weakAreas")

    model_config = ConfigDict(populate_by_name=True)


class RecentTopicSchema(BaseModel):
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    activity_type: str = Field(alias="activityType")
    studied_at: str = Field(alias="studiedAt")

    model_config = ConfigDict(populate_by_name=True)


class RecommendedActivitySchema(BaseModel):
    id: str
    title: str
    description: str
    category: str
    href: str
    priority: Literal["high", "medium", "low"] = "medium"


class UpcomingRevisionSchema(BaseModel):
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    due_count: int = Field(alias="dueCount")
    reason: str
    href: str

    model_config = ConfigDict(populate_by_name=True)


class ContinueLearningSchema(BaseModel):
    lecture_id: StrId = Field(alias="lectureId")
    title: str
    subject: str
    source_type: str = Field(alias="sourceType")
    duration: str
    progress_percent: int = Field(alias="progressPercent")
    last_activity_at: str = Field(alias="lastActivityAt")
    href: str

    model_config = ConfigDict(populate_by_name=True)


class DashboardSummaryResponse(BaseModel):
    user_name: str = Field(alias="userName")
    total_lectures: int = Field(alias="totalLectures")
    total_materials: int = Field(alias="totalMaterials")
    total_study_minutes: int = Field(alias="totalStudyMinutes")
    generated_notes: int = Field(alias="generatedNotes")
    flashcards_due: int = Field(alias="flashcardsDue")
    total_flashcards: int = Field(alias="totalFlashcards")
    mastered_flashcards: int = Field(alias="masteredFlashcards")
    total_quizzes: int = Field(alias="totalQuizzes")
    total_quiz_attempts: int = Field(alias="totalQuizAttempts")
    average_quiz_score: int | None = Field(alias="averageQuizScore")
    streak_days: int = Field(alias="streakDays")
    cards_reviewed_today: int = Field(default=0, alias="cardsReviewedToday")
    study_minutes_today: int = Field(default=0, alias="studyMinutesToday")
    daily_cards_goal: int = Field(default=20, alias="dailyCardsGoal")
    daily_study_minutes_goal: int = Field(default=45, alias="dailyStudyMinutesGoal")
    learning_progress_percent: int = Field(alias="learningProgressPercent")
    recent_lectures: list[LectureResponse] = Field(alias="recentLectures")
    recently_studied_topics: list[RecentTopicSchema] = Field(
        alias="recentlyStudiedTopics"
    )
    recommended_activities: list[RecommendedActivitySchema] = Field(
        alias="recommendedActivities"
    )
    upcoming_revisions: list[UpcomingRevisionSchema] = Field(
        alias="upcomingRevisions"
    )
    continue_learning: ContinueLearningSchema | None = Field(
        default=None, alias="continueLearning"
    )
    weekly_study: list[WeeklyStudyPointSchema] = Field(alias="weeklyStudy")
    subject_mastery: list[SubjectMasteryPointSchema] = Field(alias="subjectMastery")
    weak_areas: list[WeakAreaSchema] = Field(default_factory=list, alias="weakAreas")

    model_config = ConfigDict(populate_by_name=True)
