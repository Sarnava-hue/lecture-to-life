"""add user profile preferences, sessions, and password reset tokens

Revision ID: 7b3e1a9d4c2f
Revises: 4f8a9d2c1b0e
Create Date: 2026-11-28 23:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7b3e1a9d4c2f"
down_revision: Union[str, Sequence[str], None] = "4f8a9d2c1b0e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add user profile/preference columns plus user_sessions and password_reset_tokens."""
    op.add_column(
        "users",
        sa.Column(
            "field_of_study",
            sa.String(length=150),
            server_default="",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column("bio", sa.Text(), server_default="", nullable=False),
    )
    op.add_column(
        "users",
        sa.Column(
            "daily_cards_goal",
            sa.Integer(),
            server_default="20",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "daily_study_minutes_goal",
            sa.Integer(),
            server_default="45",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "preferred_quiz_difficulty",
            sa.String(length=20),
            server_default="Medium",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "preferred_explanation_level",
            sa.String(length=30),
            server_default="Intermediate",
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("session_token_id", sa.String(length=64), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column(
            "user_agent",
            sa.String(length=255),
            server_default="",
            nullable=False,
        ),
        sa.Column(
            "ip_address",
            sa.String(length=64),
            server_default="",
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_sessions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_sessions")),
    )
    op.create_index(
        op.f("ix_user_sessions_id"), "user_sessions", ["id"], unique=False
    )
    op.create_index(
        op.f("ix_user_sessions_refresh_token_hash"),
        "user_sessions",
        ["refresh_token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_user_sessions_session_token_id"),
        "user_sessions",
        ["session_token_id"],
        unique=True,
    )
    op.create_index(
        op.f("ix_user_sessions_user_id"), "user_sessions", ["user_id"], unique=False
    )

    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_reset_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_tokens")),
    )
    op.create_index(
        op.f("ix_password_reset_tokens_id"),
        "password_reset_tokens",
        ["id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_password_reset_tokens_token_hash"),
        "password_reset_tokens",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        op.f("ix_password_reset_tokens_user_id"),
        "password_reset_tokens",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    """Revert user profile columns, sessions, and password reset tokens."""
    op.drop_table("password_reset_tokens")
    op.drop_table("user_sessions")
    for col in (
        "updated_at",
        "preferred_explanation_level",
        "preferred_quiz_difficulty",
        "daily_study_minutes_goal",
        "daily_cards_goal",
        "bio",
        "field_of_study",
    ):
        op.drop_column("users", col)
