from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base with deterministic constraint naming."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


from app.models import (  # noqa: E402
    Course,
    Document,
    Flashcard,
    Folder,
    LectureChunk,
    PasswordResetToken,
    ProcessingJob,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    StudyActivityLog,
    StudyNote,
    StudyPlanTask,
    Subject,
    Tag,
    TutorMessage,
    User,
    UserSession,
    document_tags,
)

__all__ = [
    "Base",
    "User",
    "UserSession",
    "PasswordResetToken",
    "Subject",
    "Course",
    "Folder",
    "Tag",
    "document_tags",
    "Document",
    "ProcessingJob",
    "StudyNote",
    "StudyPlanTask",
    "LectureChunk",
    "Flashcard",
    "Quiz",
    "QuizQuestion",
    "QuizAttempt",
    "TutorMessage",
    "StudyActivityLog",
]
