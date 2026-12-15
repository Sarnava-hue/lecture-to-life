from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class StudyNote(Base):
    """Structured AI & user-annotated study notebook linked to a lecture document."""

    __tablename__ = "study_notes"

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
    trashed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_revision: Mapped[int | None]
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="",
        server_default="",
    )
    summary_mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="detailed",
        server_default="detailed",
    )
    explanation_level: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="Intermediate",
        server_default="Intermediate",
    )
    summary_text: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
    )
    sections: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    definitions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    important_concepts: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    formulas: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    examples: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    comparisons: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    advantages_disadvantages: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    key_facts: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    exam_points: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    revision_points: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    source_references: Mapped[list[str]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    highlights: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    annotations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONVariant,
        default=list,
        nullable=False,
    )
    custom_markdown: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="",
        server_default="",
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

    document = relationship("Document", back_populates="study_notes")
