"""add rich flashcard/quiz fields and study_plan_tasks table

Revision ID: d4e5f6a7b8c3
Revises: c3d4e5f6a7b2
Create Date: 2026-11-30 17:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "d4e5f6a7b8c3"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_col() -> sa.JSON:
    return sa.JSON().with_variant(
        postgresql.JSONB(astext_type=sa.Text()), "postgresql"
    )


def upgrade() -> None:
    """Extend flashcards/quizzes/quiz_attempts and create study_plan_tasks."""
    op.add_column(
        "flashcards",
        sa.Column("topic", sa.String(length=150), server_default="", nullable=False),
    )
    op.add_column(
        "flashcards",
        sa.Column(
            "difficulty",
            sa.String(length=20),
            server_default="Medium",
            nullable=False,
        ),
    )
    op.add_column(
        "flashcards",
        sa.Column(
            "source_ref", sa.String(length=255), server_default="", nullable=False
        ),
    )
    op.add_column(
        "flashcards",
        sa.Column(
            "is_bookmarked", sa.Boolean(), server_default="false", nullable=False
        ),
    )
    op.add_column(
        "flashcards",
        sa.Column("is_known", sa.Boolean(), server_default="false", nullable=False),
    )

    op.add_column(
        "quizzes",
        sa.Column("topic", sa.String(length=150), server_default="", nullable=False),
    )
    op.add_column(
        "quizzes",
        sa.Column("time_limit_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "quizzes",
        sa.Column(
            "quiz_mode",
            sa.String(length=20),
            server_default="practice",
            nullable=False,
        ),
    )

    op.add_column(
        "quiz_questions",
        sa.Column(
            "question_type",
            sa.String(length=32),
            server_default="mcq",
            nullable=False,
        ),
    )
    op.add_column(
        "quiz_questions",
        sa.Column("topic", sa.String(length=150), server_default="", nullable=False),
    )
    op.add_column(
        "quiz_questions",
        sa.Column("correct_answer", sa.Text(), nullable=True),
    )

    op.add_column(
        "quiz_attempts",
        sa.Column(
            "mode", sa.String(length=20), server_default="practice", nullable=False
        ),
    )
    op.add_column(
        "quiz_attempts",
        sa.Column("weak_topics", _json_col(), nullable=True),
    )
    op.add_column(
        "quiz_attempts",
        sa.Column("question_results", _json_col(), nullable=True),
    )
    op.execute("UPDATE quiz_attempts SET weak_topics = '[]' WHERE weak_topics IS NULL")
    op.execute(
        "UPDATE quiz_attempts SET question_results = '[]' WHERE question_results IS NULL"
    )
    op.alter_column("quiz_attempts", "weak_topics", nullable=False)
    op.alter_column("quiz_attempts", "question_results", nullable=False)

    op.create_table(
        "study_plan_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "subject",
            sa.String(length=150),
            server_default="General",
            nullable=False,
        ),
        sa.Column(
            "task_type",
            sa.String(length=32),
            server_default="revision",
            nullable=False,
        ),
        sa.Column("scheduled_date", sa.Date(), nullable=False),
        sa.Column(
            "duration_minutes",
            sa.Integer(),
            server_default="30",
            nullable=False,
        ),
        sa.Column(
            "priority",
            sa.String(length=16),
            server_default="medium",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), server_default="", nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_study_plan_tasks_document_id_documents"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_study_plan_tasks_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_study_plan_tasks")),
    )
    op.create_index(
        op.f("ix_study_plan_tasks_id"), "study_plan_tasks", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_study_plan_tasks_user_id"),
        "study_plan_tasks",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_plan_tasks_document_id"),
        "study_plan_tasks",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_plan_tasks_scheduled_date"),
        "study_plan_tasks",
        ["scheduled_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_study_plan_tasks_status"),
        "study_plan_tasks",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop study_plan_tasks and revert flashcard/quiz extensions."""
    op.drop_index(op.f("ix_study_plan_tasks_status"), table_name="study_plan_tasks")
    op.drop_index(
        op.f("ix_study_plan_tasks_scheduled_date"), table_name="study_plan_tasks"
    )
    op.drop_index(
        op.f("ix_study_plan_tasks_document_id"), table_name="study_plan_tasks"
    )
    op.drop_index(op.f("ix_study_plan_tasks_user_id"), table_name="study_plan_tasks")
    op.drop_index(op.f("ix_study_plan_tasks_id"), table_name="study_plan_tasks")
    op.drop_table("study_plan_tasks")

    op.drop_column("quiz_attempts", "question_results")
    op.drop_column("quiz_attempts", "weak_topics")
    op.drop_column("quiz_attempts", "mode")

    op.drop_column("quiz_questions", "correct_answer")
    op.drop_column("quiz_questions", "topic")
    op.drop_column("quiz_questions", "question_type")

    op.drop_column("quizzes", "quiz_mode")
    op.drop_column("quizzes", "time_limit_seconds")
    op.drop_column("quizzes", "topic")

    op.drop_column("flashcards", "is_known")
    op.drop_column("flashcards", "is_bookmarked")
    op.drop_column("flashcards", "source_ref")
    op.drop_column("flashcards", "difficulty")
    op.drop_column("flashcards", "topic")
