"""Preserve source versions and study sessions."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "e71b0912ca31"
down_revision = "d4e5f6a7b8c3"


def upgrade():
    op.add_column("users", sa.Column("timezone_name", sa.String(64), nullable=False, server_default="UTC"))
    op.add_column("tutor_messages", sa.Column("thread_id", sa.String(64), nullable=False, server_default="default"))
    op.create_index("ix_tutor_messages_thread_id", "tutor_messages", ["thread_id"])
    op.create_table("lecture_revisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("content", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.create_table("quiz_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("quiz_id", sa.Integer(), sa.ForeignKey("quizzes.id", ondelete="CASCADE"), index=True, nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True)),
        sa.Column("draft", JSONB(), nullable=False),
        sa.Column("attempt_id", sa.Integer(), sa.ForeignKey("quiz_attempts.id", ondelete="CASCADE"), unique=True))
    op.execute("UPDATE study_notes SET explanation_level='University' WHERE explanation_level='University Exam'")
    op.execute("""UPDATE documents d SET summary_variants = (
        SELECT jsonb_object_agg(replace(k, 'University Exam', 'University'),
               CASE WHEN v->>'explanationLevel' = 'University Exam'
                    THEN v || jsonb_build_object('explanationLevel', 'University') ELSE v END)
        FROM jsonb_each(d.summary_variants) AS entry(k,v)
        ) WHERE summary_variants::text LIKE '%University Exam%'""")
    op.execute("""UPDATE flashcards SET mastery='new', next_review_label='New card'
                  WHERE next_review_label='Known' AND is_known=false AND next_review_at IS NULL""")


def downgrade():
    op.drop_table("quiz_runs")
    op.drop_table("lecture_revisions")
    op.drop_column("tutor_messages", "thread_id")
    op.drop_column("users", "timezone_name")
