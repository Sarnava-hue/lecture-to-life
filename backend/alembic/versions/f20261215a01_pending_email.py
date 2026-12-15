"""Verify email ownership before changing the sign-in address."""
import sqlalchemy as sa
from alembic import op

revision = "f20261215a01"
down_revision = "f12ac7402d11"


def upgrade():
    op.add_column("users", sa.Column("pending_email", sa.String(255)))
    op.add_column("users", sa.Column("email_code_hash", sa.String(64)))
    op.add_column("users", sa.Column("email_code_expires", sa.DateTime(timezone=True)))


def downgrade():
    for name in ("email_code_expires", "email_code_hash", "pending_email"):
        op.drop_column("users", name)
