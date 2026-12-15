"""Read-only, expiring, explicit snapshots. Credentials never enter URLs on the API."""

import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_auth_rate_limit
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.practice import StudyShare
from app.models.user import User

router = APIRouter(prefix="/api/v1/shares", tags=["Sharing"])
Owner = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]


class Selection(BaseModel):
    lectureId: int
    sections: list[Annotated[str, Field(max_length=200)]] = Field(
        default_factory=list, max_length=12
    )
    summary: bool = False
    days: Literal[1, 7, 30] = 7


class Publication(Selection):
    previewHash: str = Field(min_length=64, max_length=64)


class Access(BaseModel):
    token: str = Field(min_length=32, max_length=128)


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def snapshot(payload: Selection, user: User, db: Session):
    doc = db.scalar(
        select(Document)
        .where(
            Document.id == payload.lectureId,
            Document.user_id == user.id,
            Document.is_archived.is_(False),
            Document.status == "ready",
        )
        .with_for_update()
    )
    if not doc:
        raise HTTPException(404, "Choose a ready lecture.")
    chosen = set(payload.sections)
    passages = [
        {"reference": s.get("reference", ""), "text": s.get("text", "")}
        for s in doc.segments
        if str(s.get("id")) in chosen
    ]
    if len(passages) != len(chosen):
        raise HTTPException(409, "The lecture has changed. Select the passages again.")
    public = {
        "title": doc.title,
        "summary": doc.summary if payload.summary else "",
        "passages": passages,
        "revision": doc.source_revision,
    }
    if not passages and not public["summary"]:
        raise HTTPException(422, "Choose a summary or a passage.")
    serialized = json.dumps(public, sort_keys=True, ensure_ascii=False)
    if len(serialized) > 50000:
        raise HTTPException(413, "Select fewer or shorter passages.")
    return {"content": public, "previewHash": digest(serialized)}


@router.post("/preview")
def preview(payload: Selection, user: Owner, db: Database):
    return snapshot(payload, user, db)


@router.post("", dependencies=[Depends(enforce_auth_rate_limit)])
def publish(payload: Publication, user: Owner, db: Database, response: Response):
    previewed = snapshot(payload, user, db)
    if payload.previewHash != previewed["previewHash"]:
        raise HTTPException(409, "The selection changed. Preview it again.")
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=payload.days)
    share = StudyShare(
        user_id=user.id,
        document_id=payload.lectureId,
        snapshot=previewed["content"],
        expires_at=expires,
        token_hash=digest(token),
    )
    db.execute(
        delete(StudyShare).where(
            StudyShare.user_id == user.id, StudyShare.expires_at <= datetime.now(timezone.utc)
        )
    )
    db.add(share)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"id": share.id, "token": token, "expiresAt": expires}


@router.get("")
def active_shares(user: Owner, db: Database, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(StudyShare)
        .where(StudyShare.user_id == user.id, StudyShare.expires_at > now)
        .order_by(StudyShare.id.desc())
    )
    return [
        {
            "id": row.id,
            "title": row.snapshot["title"],
            "lectureId": row.document_id,
            "expiresAt": row.expires_at,
            "revision": row.snapshot["revision"],
        }
        for row in rows
    ]


@router.delete("/{share_id}", status_code=204)
def revoke(share_id: int, user: Owner, db: Database):
    result = db.execute(
        delete(StudyShare).where(StudyShare.id == share_id, StudyShare.user_id == user.id)
    )
    if not result.rowcount:
        raise HTTPException(404, "Link unavailable.")
    db.commit()
    return Response(status_code=204)


@router.post("/view", dependencies=[Depends(enforce_auth_rate_limit)])
def view(payload: Access, db: Database, response: Response):
    row = db.scalar(
        select(StudyShare)
        .join(Document)
        .where(
            StudyShare.token_hash == digest(payload.token),
            StudyShare.expires_at > datetime.now(timezone.utc),
            Document.is_archived.is_(False),
            Document.user_id == StudyShare.user_id,
        )
    )
    if not row:
        raise HTTPException(404, "This link has expired or been revoked.")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return row.snapshot
