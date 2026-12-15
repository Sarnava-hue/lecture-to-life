"""Allow students to opt out of sending material to an AI provider."""
import sqlalchemy as sa
from alembic import op

revision = "f12ac7402d11"
down_revision = "e71b0912ca31"


def upgrade():
    op.add_column("users", sa.Column("local_only", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("users", "local_only")
