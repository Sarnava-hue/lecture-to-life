"""Keep student-supplied transcripts and diagram prompts with the original."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f20261215a02"
down_revision = "f20261215a01"


def upgrade():
    op.add_column("documents", sa.Column("transcript_override", sa.Text()))
    op.add_column("documents", sa.Column(
        "diagram_masks", sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
        nullable=False, server_default="[]",
    ))


def downgrade():
    op.drop_column("documents", "diagram_masks")
    op.drop_column("documents", "transcript_override")
