"""Resolve tags consistently across SQL backends, including SQLite."""
from unicodedata import normalize

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.organization import Tag
from app.models.user import User


def label(value: str) -> str:
    return normalize("NFC", value.strip())[:64]


def key(value: str) -> str:
    return label(value).casefold()


def user_tags(db: Session, user_id: int) -> dict[str, Tag]:
    db.execute(select(User.id).where(User.id == user_id).with_for_update())
    return {key(t.name): t for t in db.scalars(select(Tag).where(Tag.user_id == user_id))}
