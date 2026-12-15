"""add document ownership fields

Revision ID: 805211b865f1
Revises: f6c27b714e55
Create Date: 2026-09-17 18:28:49.562304

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '805211b865f1'
down_revision: Union[str, Sequence[str], None] = 'f6c27b714e55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Keep the original identity and content through the intermediate revisions.
    for name, target in (
        ("owner_id", "user_id"), ("original_filename", "filename"),
        ("file_path", "legacy_path"), ("title", "legacy_title"),
        ("updated_at", "legacy_updated"), ("extracted_text", "legacy_text"),
    ):
        op.alter_column("documents", name, new_column_name=target)
    op.add_column("documents", sa.Column("content_type", sa.String(100)))
    op.add_column("documents", sa.Column("file_size", sa.Integer()))
    op.execute("UPDATE documents SET content_type = file_type, file_size = 0")
    for col in ("content_type", "file_size"):
        op.alter_column("documents", col, nullable=False)
    op.drop_column("documents", "file_type")
    op.alter_column("documents", "created_at", type_=sa.DateTime(timezone=True))
    op.drop_index("ix_documents_owner_id", table_name="documents")
    # PostgreSQL retains the original FK on a column rename, whatever its name.
    for fk in sa.inspect(op.get_bind()).get_foreign_keys("documents"):
        if fk["constrained_columns"] == ["user_id"]:
            op.drop_constraint(op.f(fk["name"]), "documents", type_="foreignkey")
    op.create_foreign_key(None, "documents", "users", ["user_id"], ["id"], ondelete="CASCADE")


def downgrade() -> None:
    cols = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("documents")}
    for name, target, kind, fallback in (
        ("legacy_path", "file_path", sa.String(500), "'legacy/unknown'"),
        ("legacy_title", "title", sa.String(255), "filename"),
        ("legacy_updated", "updated_at", sa.DateTime(), "created_at"),
        ("legacy_text", "extracted_text", sa.Text(), None),
    ):
        if name in cols:
            op.alter_column("documents", name, new_column_name=target)
        else:
            op.add_column("documents", sa.Column(target, kind))
            if fallback:
                op.execute(f"UPDATE documents SET {target} = {fallback}")
                op.alter_column("documents", target, nullable=False)
    op.alter_column("documents", "user_id", new_column_name="owner_id")
    op.alter_column("documents", "filename", new_column_name="original_filename")
    op.alter_column("documents", "content_type", new_column_name="file_type",
                    type_=sa.String(50), postgresql_using="left(content_type, 50)")
    op.alter_column("documents", "created_at", type_=postgresql.TIMESTAMP())
    op.drop_column("documents", "file_size")
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])
