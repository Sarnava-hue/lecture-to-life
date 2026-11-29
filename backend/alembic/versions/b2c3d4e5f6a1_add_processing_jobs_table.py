"""add processing_jobs table and pending document status default

Revision ID: b2c3d4e5f6a1
Revises: a1f4c8d2e9b0
Create Date: 2026-11-30 02:55:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "b2c3d4e5f6a1"
down_revision: Union[str, Sequence[str], None] = "a1f4c8d2e9b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create persistent processing_jobs table and set pending default status."""
    op.create_table(
        "processing_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "job_type",
            sa.String(length=40),
            server_default="extraction",
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "stage",
            sa.String(length=64),
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "progress",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default="3",
            nullable=False,
        ),
        sa.Column(
            "queue_backend",
            sa.String(length=32),
            server_default="background",
            nullable=False,
        ),
        sa.Column("celery_task_id", sa.String(length=150), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "details",
            sa.JSON().with_variant(
                postgresql.JSONB(astext_type=sa.Text()), "postgresql"
            ),
            nullable=False,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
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
            name=op.f("fk_processing_jobs_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_processing_jobs_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_processing_jobs")),
    )
    op.create_index(
        op.f("ix_processing_jobs_id"), "processing_jobs", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_processing_jobs_document_id"),
        "processing_jobs",
        ["document_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_user_id"),
        "processing_jobs",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_status"),
        "processing_jobs",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_celery_task_id"),
        "processing_jobs",
        ["celery_task_id"],
        unique=False,
    )

    op.alter_column(
        "documents",
        "status",
        existing_type=sa.String(length=50),
        server_default="pending",
        existing_nullable=False,
    )


def downgrade() -> None:
    """Drop processing_jobs table and restore document status server default."""
    op.alter_column(
        "documents",
        "status",
        existing_type=sa.String(length=50),
        server_default="processing",
        existing_nullable=False,
    )
    op.drop_index(
        op.f("ix_processing_jobs_celery_task_id"), table_name="processing_jobs"
    )
    op.drop_index(op.f("ix_processing_jobs_status"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_user_id"), table_name="processing_jobs")
    op.drop_index(
        op.f("ix_processing_jobs_document_id"), table_name="processing_jobs"
    )
    op.drop_index(op.f("ix_processing_jobs_id"), table_name="processing_jobs")
    op.drop_table("processing_jobs")
