"""Link follow-up study blocks to a particular quiz."""
import sqlalchemy as sa
from alembic import op

revision = "f20261215a04"
down_revision = "f20261215a03"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("study_plan_tasks", sa.Column("quiz_id", sa.Integer(),
                  sa.ForeignKey("quizzes.id", ondelete="CASCADE"), nullable=True))
    op.create_index("ix_study_plan_tasks_quiz_id", "study_plan_tasks", ["quiz_id"])


def downgrade():
    op.drop_index("ix_study_plan_tasks_quiz_id", table_name="study_plan_tasks")
    op.drop_column("study_plan_tasks", "quiz_id")
