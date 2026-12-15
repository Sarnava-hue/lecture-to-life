from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.dependencies import get_db
from app.models.user import User, UserSession

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_current_token_payload(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
) -> dict:
    """Decode and validate the Bearer access JWT payload."""
    preview = request.method == "GET" and request.url.path.endswith("/preview")
    if not token and preview:
        token = request.cookies.get("ltl_media")
    payload = decode_access_token(token) if token else None
    if payload and "preview" in payload:
        if not preview or request.url.path != payload["preview"]:
            payload = None
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(
    payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve and validate the authenticated active user and session from a Bearer JWT."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    sub = payload.get("sub")
    if sub is None:
        raise credentials_exception

    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise credentials_exception

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise credentials_exception

    jti = payload.get("jti")
    if jti:
        now = datetime.now(timezone.utc)
        session = db.scalar(
            select(UserSession).where(
                UserSession.session_token_id == str(jti),
                UserSession.user_id == user.id,
            )
        )
        if (
            session is None
            or session.revoked_at is not None
            or _as_utc(session.expires_at) <= now
        ):
            raise credentials_exception

    return user
