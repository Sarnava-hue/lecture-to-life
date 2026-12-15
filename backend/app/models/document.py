from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.organization import document_tags

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class Document(Base):
    """Uploaded lecture document or recording and its extracted study artifacts."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="",
        server_default="",
    )

    subject: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
        default="General",
        server_default="General",
    )

    subject_id: Mapped[int | None] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    course_id: Mapped[int | None] = mapped_column(
        ForeignKey("courses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    folder_id: Mapped[int | None] = mapped_column(
        ForeignKey("folders.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        index=True,
    )

    is_archived: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )

    filename: Mapped[str] = mapped_column(String(255), nullable=False)

    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    source_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pdf",
        server_default="pdf",
    )

    duration: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="—",
        server_default="—",
    )

    file_size: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    storage_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(50),
        default="pending",
        server_default="pending",
        nullable=False,
    )

    progress: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    targets: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )

    extracted_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    summary: Mapped[str] = mapped_column(
        Text,
        default="",
        server_default="",
        nullable=False,
    )

    summary_variants: Mapped[dict[str, Any]] = mapped_column(
        JSONVariant,
        default=dict,
        nullable=False,
    )

    key_takeaways: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )

    upload_key: Mapped[str | None] = mapped_column(String(80), index=True)
    source_revision: Mapped[int] = mapped_column(default=0, server_default="0")
    transcript_override: Mapped[str | None] = mapped_column(Text, deferred=True)
    diagram_masks: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant, default=list, server_default="[]", nullable=False, deferred=True
    )

    segments: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )

    concept_nodes: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )

    concept_edges: Mapped[list[dict[str, Any]]] = mapped_column(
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

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship(
        "User",
        back_populates="documents",
    )
    subject_rel = relationship(
        "Subject",
        back_populates="documents",
    )
    course_rel = relationship(
        "Course",
        back_populates="documents",
    )
    folder_rel = relationship(
        "Folder",
        back_populates="documents",
    )
    tags = relationship(
        "Tag",
        secondary=document_tags,
        back_populates="documents",
    )
    chunks = relationship(
        "LectureChunk",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    flashcards = relationship(
        "Flashcard",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    quizzes = relationship(
        "Quiz",
        back_populates="document",
        cascade="all, delete-orphan",
    )
    processing_jobs = relationship(
        "ProcessingJob",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="ProcessingJob.id.desc()",
    )
    study_notes = relationship(
        "StudyNote",
        back_populates="document",
        cascade="all, delete-orphan",
        order_by="StudyNote.updated_at.desc(), StudyNote.id.desc()",
    )

class LectureRevision(Base):
    """A read-only snapshot of a published version before replacement."""
    __tablename__ = "lecture_revisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    content: Mapped[dict] = mapped_column(JSONVariant)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
