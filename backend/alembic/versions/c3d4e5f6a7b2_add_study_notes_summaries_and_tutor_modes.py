"""add study_notes table, summary_variants on documents, and tutor_messages mode

Revision ID: c3d4e5f6a7b2
Revises: b2c3d4e5f6a1
Create Date: 2026-11-30 17:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c3d4e5f6a7b2"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_col() -> sa.JSON:
    return sa.JSON().with_variant(
        postgresql.JSONB(astext_type=sa.Text()), "postgresql"
    )


def upgrade() -> None:
    """Create study_notes table and extend documents & tutor_messages."""
    op.create_table(
        "study_notes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), server_default="", nullable=False),
        sa.Column(
            "summary_mode",
            sa.String(length=32),
            server_default="detailed",
            nullable=False,
        ),
        sa.Column(
            "explanation_level",
            sa.String(length=32),
            server_default="Intermediate",
            nullable=False,
        ),
        sa.Column("summary_text", sa.Text(), server_default="", nullable=False),
        sa.Column("sections", _json_col(), nullable=False),
        sa.Column("definitions", _json_col(), nullable=False),
        sa.Column("important_concepts", _json_col(), nullable=False),
        sa.Column("formulas", _json_col(), nullable=False),
        sa.Column("examples", _json_col(), nullable=False),
        sa.Column("comparisons", _json_col(), nullable=False),
        sa.Column("advantages_disadvantages", _json_col(), nullable=False),
        sa.Column("key_facts", _json_col(), nullable=False),
        sa.Column("exam_points", _json_col(), nullable=False),
        sa.Column("revision_points", _json_col(), nullable=False),
        sa.Column("source_references", _json_col(), nullable=False),
        sa.Column("highlights", _json_col(), nullable=False),
        sa.Column("annotations", _json_col(), nullable=False),
        sa.Column("custom_markdown", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_study_notes_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_study_notes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_study_notes")),
    )
    op.create_index(op.f("ix_study_notes_id"), "study_notes", ["id"], unique=False)
    op.create_index(
        op.f("ix_study_notes_user_id"), "study_notes", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_study_notes_document_id"),
        "study_notes",
        ["document_id"],
        unique=False,
    )

    op.add_column(
        "documents",
        sa.Column("summary_variants", _json_col(), nullable=True),
    )
    op.execute(
        "UPDATE documents SET summary_variants = '{}' WHERE summary_variants IS NULL"
    )
    op.alter_column("documents", "summary_variants", nullable=False)

    op.add_column(
        "tutor_messages",
        sa.Column(
            "mode",
            sa.String(length=24),
            server_default="lecture",
            nullable=False,
        ),
    )
    op.add_column(
        "tutor_messages",
        sa.Column(
            "response_style",
            sa.String(length=32),
            server_default="explanation",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Drop study_notes table and remove summary_variants and tutor_messages columns."""
    op.drop_column("tutor_messages", "response_style")
    op.drop_column("tutor_messages", "mode")
    op.drop_column("documents", "summary_variants")
    op.drop_index(op.f("ix_study_notes_document_id"), table_name="study_notes")
    op.drop_index(op.f("ix_study_notes_user_id"), table_name="study_notes")
    op.drop_index(op.f("ix_study_notes_id"), table_name="study_notes")
    op.drop_table("study_notes")
