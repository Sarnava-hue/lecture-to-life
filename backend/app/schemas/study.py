from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.auth import StrId
from app.schemas.document import LectureResponse

FlashcardMastery = Literal["new", "learning", "mastered"]
ReviewRating = Literal["again", "hard", "good", "easy"]
QuizDifficulty = Literal["Easy", "Medium", "Hard"]
SummaryMode = Literal[
    "quick", "detailed", "topic", "chapter", "exam", "revision"
]
ExplanationLevel = Literal["Beginner", "Intermediate", "Advanced", "University"]
TutorMode = Literal["lecture", "general"]
TutorResponseStyle = Literal[
    "explanation",
    "step_by_step",
    "example",
    "comparison",
    "exam",
    "formula",
    "practice",
]


class FlashcardResponse(BaseModel):
    id: StrId
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    front: str
    back: str
    hint: str | None = None
    mastery: FlashcardMastery
    next_review_label: str = Field(alias="nextReviewLabel")

    model_config = ConfigDict(populate_by_name=True)


class CreateFlashcardRequest(BaseModel):
    lecture_id: str = Field(alias="lectureId")
    front: str = Field(..., min_length=1, max_length=2000)
    back: str = Field(..., min_length=1, max_length=4000)
    hint: str | None = Field(default=None, max_length=1000)

    model_config = ConfigDict(populate_by_name=True)


class ReviewFlashcardRequest(BaseModel):
    flashcard_id: str | None = Field(default=None, alias="flashcardId")
    rating: ReviewRating
    next_mastery: FlashcardMastery | None = Field(default=None, alias="nextMastery")
    next_review_label: str | None = Field(default=None, alias="nextReviewLabel")

    model_config = ConfigDict(populate_by_name=True)


class QuizQuestionResponse(BaseModel):
    id: StrId
    question: str
    options: list[str]
    correct_index: int | None = Field(default=None, alias="correctIndex")
    explanation: str | None = None
    source_ref: str = Field(alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class QuizCheckQuestionRequest(BaseModel):
    question_id: str = Field(alias="questionId")
    selected_index: int = Field(..., ge=0, alias="selectedIndex")

    model_config = ConfigDict(populate_by_name=True)


class QuizQuestionResultSchema(BaseModel):
    question_id: StrId = Field(alias="questionId")
    selected_index: int | None = Field(default=None, alias="selectedIndex")
    correct_index: int = Field(alias="correctIndex")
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
    estimated_minutes: int = Field(alias="estimatedMinutes")
    questions: list[QuizQuestionResponse]

    model_config = ConfigDict(populate_by_name=True)


class SubmitQuizRequest(BaseModel):
    quiz_id: str | None = Field(default=None, alias="quizId")
    answers: dict[str, int] = Field(default_factory=dict)
    elapsed_seconds: int = Field(default=0, ge=0, alias="elapsedSeconds")

    model_config = ConfigDict(populate_by_name=True)


class SubmitQuizResponse(BaseModel):
    quiz_id: StrId = Field(alias="quizId")
    score_percent: int = Field(alias="scorePercent")
    correct_count: int = Field(alias="correctCount")
    total_questions: int = Field(alias="totalQuestions")
    results: list[QuizQuestionResultSchema] = Field(default_factory=list)

    model_config = ConfigDict(populate_by_name=True)


class TutorCitationSchema(BaseModel):
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    reference: str

    model_config = ConfigDict(populate_by_name=True)


class TutorAskRequest(BaseModel):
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


class SubjectMasteryPointSchema(BaseModel):
    subject: str
    mastery: int
    lectures: int


class ProgressAnalyticsResponse(BaseModel):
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

    model_config = ConfigDict(populate_by_name=True)
