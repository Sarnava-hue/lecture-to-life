"""Keep unpublished study updates separate and make reviews portable across sessions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "f20261217a05"
down_revision = "f20261215a04"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("processing_jobs", sa.Column("proposal", sa.JSON().with_variant(JSONB(), "postgresql")))
    op.add_column("review_receipts", sa.Column("rating", sa.String(12)))
    op.add_column("review_receipts", sa.Column("reviewed_at", sa.DateTime(timezone=True)))
    op.add_column("review_receipts", sa.Column("interval_days", sa.Integer()))
    op.add_column("review_receipts", sa.Column("original_card_id", sa.Integer()))
    op.add_column("review_receipts", sa.Column("applied_version", sa.String(64)))
    op.create_index("ix_review_receipts_card_id", "review_receipts", ["card_id"])


def downgrade():
    op.drop_index("ix_review_receipts_card_id", table_name="review_receipts")
    for name in ("applied_version", "original_card_id", "interval_days", "reviewed_at", "rating"):
        op.drop_column("review_receipts", name)
    op.drop_column("processing_jobs", "proposal")
