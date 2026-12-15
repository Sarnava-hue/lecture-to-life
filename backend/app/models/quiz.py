from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class Quiz(Base):
    """Practice quiz generated for a lecture."""

    __tablename__ = "quizzes"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    difficulty: Mapped[str] = mapped_column(
        String(20),
        default="Medium",
        server_default="Medium",
        nullable=False,
    )
    topic: Mapped[str] = mapped_column(
        String(150),
        default="",
        server_default="",
        nullable=False,
    )
    time_limit_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiz_mode: Mapped[str] = mapped_column(
        String(20),
        default="practice",
        server_default="practice",
        nullable=False,
    )
    estimated_minutes: Mapped[int] = mapped_column(
        Integer,
        default=5,
        server_default="5",
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    document = relationship("Document", back_populates="quizzes")
    questions = relationship(
        "QuizQuestion",
        back_populates="quiz",
        cascade="all, delete-orphan",
        order_by="QuizQuestion.question_index",
    )
    attempts = relationship(
        "QuizAttempt",
        back_populates="quiz",
        cascade="all, delete-orphan",
    )


class QuizQuestion(Base):
    """Multiple-choice question belonging to a Quiz."""

    __tablename__ = "quiz_questions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    quiz_id: Mapped[int] = mapped_column(
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    source_revision: Mapped[int | None]
    dispute: Mapped[str | None] = mapped_column(String(300))
    question_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    question_type: Mapped[str] = mapped_column(
        String(32),
        default="mcq",
        server_default="mcq",
        nullable=False,
    )
    topic: Mapped[str] = mapped_column(
        String(150),
        default="",
        server_default="",
        nullable=False,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    options: Mapped[list[str]] = mapped_column(JSONVariant, nullable=False)
    correct_index: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source_ref: Mapped[str] = mapped_column(String(255), nullable=False, default="")

    quiz = relationship("Quiz", back_populates="questions")


class QuizAttempt(Base):
    """Submitted attempt and score for a Quiz."""

    __tablename__ = "quiz_attempts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    quiz_id: Mapped[int] = mapped_column(
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    counted: Mapped[bool] = mapped_column(default=True, server_default="true")
    answers: Mapped[dict[str, int]] = mapped_column(JSONVariant, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False)
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    score_percent: Mapped[int] = mapped_column(Integer, nullable=False)
    elapsed_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mode: Mapped[str] = mapped_column(
        String(20),
        default="practice",
        server_default="practice",
        nullable=False,
    )
    weak_topics: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    question_results: Mapped[list[dict]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    quiz = relationship("Quiz", back_populates="attempts")

class QuizRun(Base):
    __tablename__ = "quiz_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quizzes.id", ondelete="CASCADE"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[list] = mapped_column(JSONVariant, default=list, server_default="[]")
    draft: Mapped[dict] = mapped_column(JSONVariant, default=dict)
    attempt_id: Mapped[int | None] = mapped_column(ForeignKey("quiz_attempts.id", ondelete="CASCADE"), unique=True)
