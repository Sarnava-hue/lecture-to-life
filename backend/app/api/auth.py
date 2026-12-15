import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import (
    get_current_token_payload,
    get_current_user,
)
from app.core.rate_limit import enforce_auth_rate_limit, enforce_auth_scope
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.db.dependencies import get_db
from app.models.user import PasswordResetToken, User, UserSession
from app.schemas.auth import (
    ChangePasswordRequest,
    ConfirmEmailRequest,
    EmailChangeRequest,
    ForgotPasswordRequest,
    LogoutAllRequest,
    LogoutRequest,
    MessageResponse,
    RefreshTokenRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserProfileUpdateRequest,
    UserResponse,
    UserSessionResponse,
)
from app.services.email_service import dispatch_password_reset_email, send_account_message
from app.services.study_archive import build_study_archive, stream_archive

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"],
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_dt(dt: datetime) -> str:
    return _as_utc(dt).isoformat()


def _extract_client_metadata(request: Request) -> tuple[str, str]:
    user_agent = (request.headers.get("user-agent") or "")[:255]
    forwarded_for = request.headers.get("x-forwarded-for", "")
    ip = (
        forwarded_for.split(",")[0].strip()
        if forwarded_for
        else (request.client.host if request.client else "")
    )[:64]
    return user_agent, ip


def _authenticate_user(db: Session, email: str, password: str) -> User:
    """Validate credentials and active status, raising HTTP errors on failure."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))

    if user is None or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    return user


WEB_COOKIE = "ltl_refresh"
COOKIE_PATH = "/api/v1/auth"


def _web(request: Request) -> bool:
    return request.headers.get("X-LTL-Client") == "web"


def _deliver_refresh(request: Request, response: Response, token: str) -> str | None:
    response.headers["Cache-Control"] = "no-store"
    if not _web(request):
        return token
    response.set_cookie(
        WEB_COOKIE, token, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path=COOKIE_PATH, httponly=True, samesite="strict",
        secure=settings.ENVIRONMENT.lower() == "production" or request.url.scheme == "https",
    )
    return None


def _save_profile(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Email is already registered.") from exc


def _create_session_and_tokens(
    response: Response,
    db: Session,
    user: User,
    request: Request,
) -> TokenResponse:
    """Create a persistent UserSession and issue paired access & refresh tokens."""
    now = datetime.now(timezone.utc)
    session_token_id = generate_opaque_token(24)
    raw_refresh_token = generate_opaque_token(48)
    user_agent, ip_address = _extract_client_metadata(request)

    session = UserSession(
        user_id=user.id,
        session_token_id=session_token_id,
        refresh_token_hash=hash_token(raw_refresh_token),
        user_agent=user_agent,
        ip_address=ip_address,
        expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        last_active_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    access_token = create_access_token(
        data={"sub": str(user.id)},
        session_token_id=session_token_id,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=_deliver_refresh(request, response, raw_refresh_token),
        session_id=str(session.id),
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def register(
    response: Response,
    user_data: UserCreate,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """Create a new user account and immediately issue a session-backed token pair."""
    normalized_email = user_data.email.strip().lower()
    existing_user = db.scalar(select(User).where(User.email == normalized_email))

    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    user = User(
        name=user_data.name,
        email=normalized_email,
        password_hash=hash_password(user_data.password),
    )

    db.add(user)
    _save_profile(db)
    db.refresh(user)

    return _create_session_and_tokens(response, db, user, request)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login(
    response: Response,
    credentials: UserLogin,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """Authenticate with JSON email and password (used by the web frontend)."""
    user = _authenticate_user(db, credentials.email, credentials.password)
    return _create_session_and_tokens(response, db, user, request)


@router.post(
    "/token",
    response_model=TokenResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def login_for_access_token(
    response: Response,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """OAuth2 form-encoded login endpoint for Swagger UI Authorize flow."""
    user = _authenticate_user(db, form_data.username, form_data.password)
    return _create_session_and_tokens(response, db, user, request)


@router.post(
    "/refresh",
    response_model=TokenResponse,
)
def refresh_access_token(
    response: Response,
    payload: RefreshTokenRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """Rotate refresh token and issue a fresh access token if session is active."""
    now = datetime.now(timezone.utc)
    raw = request.cookies.get(WEB_COOKIE) if _web(request) else payload.refresh_token
    if not raw:
        enforce_auth_rate_limit(request)
        raise HTTPException(401, "Session expired. Sign in again.")
    token_digest = hash_token(raw)
    session = db.scalar(
        select(UserSession).where(UserSession.refresh_token_hash == token_digest).with_for_update()
    )
    if (
        session is None
        or session.revoked_at is not None
        or _as_utc(session.expires_at) <= now
    ):
        enforce_auth_rate_limit(request)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Valid rotations belong to the session, even on shared campus networks.
    enforce_auth_scope(request, f"session:{session.id}")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )

    new_session_token_id = session.session_token_id if _web(request) else generate_opaque_token(24)
    new_raw_refresh = generate_opaque_token(48)
    user_agent, ip_address = _extract_client_metadata(request)

    session.session_token_id = new_session_token_id
    session.refresh_token_hash = hash_token(new_raw_refresh)
    session.last_active_at = now
    session.expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    if user_agent:
        session.user_agent = user_agent
    if ip_address:
        session.ip_address = ip_address
    db.commit()

    access_token = create_access_token(
        data={"sub": str(user.id)},
        session_token_id=new_session_token_id,
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=_deliver_refresh(request, response, new_raw_refresh),
        session_id=str(session.id),
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    response: Response,
    current_user: Annotated[User, Depends(get_current_user)],
    token_payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
    body: LogoutRequest | None = Body(default=None),
):
    """Revoke the current session (and optional refresh token) immediately."""
    now = datetime.now(timezone.utc)
    response.delete_cookie(WEB_COOKIE, path=COOKIE_PATH)
    jti = token_payload.get("jti")
    if jti:
        db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == current_user.id,
                UserSession.session_token_id == str(jti),
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    if body and body.refresh_token:
        db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == current_user.id,
                UserSession.refresh_token_hash == hash_token(body.refresh_token),
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    db.commit()
    return MessageResponse(message="Signed out successfully.")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    token_payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
    body: LogoutAllRequest | None = Body(default=None),
):
    """Revoke all active sessions for the current user, optionally keeping the current one."""
    now = datetime.now(timezone.utc)
    stmt = update(UserSession).where(
        UserSession.user_id == current_user.id,
        UserSession.revoked_at.is_(None),
    )
    current_jti = token_payload.get("jti")
    if body and body.keep_current and current_jti:
        stmt = stmt.where(UserSession.session_token_id != str(current_jti))

    db.execute(stmt.values(revoked_at=now))
    db.commit()
    return MessageResponse(message="Sessions revoked successfully.")


@router.get("/sessions", response_model=list[UserSessionResponse])
def list_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    token_payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
):
    """List active, non-expired sessions owned by the authenticated user."""
    now = datetime.now(timezone.utc)
    current_jti = str(token_payload.get("jti") or "")
    rows = db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
        )
        .order_by(UserSession.last_active_at.desc(), UserSession.id.desc())
    ).all()

    return [
        UserSessionResponse(
            id=str(sess.id),
            userAgent=sess.user_agent or "Web browser",
            ipAddress=sess.ip_address or "Unknown IP",
            createdAt=_format_dt(sess.created_at),
            lastActiveAt=_format_dt(sess.last_active_at),
            expiresAt=_format_dt(sess.expires_at),
            isCurrent=bool(current_jti and sess.session_token_id == current_jti),
        )
        for sess in rows
        if _as_utc(sess.expires_at) > now
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Revoke a specific active session owned by the current user."""
    session = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == current_user.id,
            UserSession.revoked_at.is_(None),
        )
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found.",
        )

    session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/profile", response_model=UserResponse)
def profile(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Return the currently authenticated user's profile and study preferences."""
    return current_user


@router.patch("/profile", response_model=UserResponse)
def update_profile(
    payload: UserProfileUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Persist updates to the authenticated user's profile and study preferences."""
    if payload.local_only is not None:
        current_user.local_only = payload.local_only
    if payload.timezone_name:
        current_user.timezone_name = payload.timezone_name
    if payload.email is not None:
        normalized_email = payload.email.strip().lower()
        if normalized_email != current_user.email:
            existing = db.scalar(
                select(User).where(
                    User.email == normalized_email,
                    User.id != current_user.id,
                )
            )
            if existing is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already registered to another account.",
                )
            raise HTTPException(400, "Confirm a new sign-in email in Settings before using it.")

    if payload.name is not None:
        current_user.name = payload.name
    if payload.field_of_study is not None:
        current_user.field_of_study = payload.field_of_study.strip()
    if payload.bio is not None:
        current_user.bio = payload.bio.strip()
    if payload.daily_cards_goal is not None:
        current_user.daily_cards_goal = payload.daily_cards_goal
    if payload.daily_study_minutes_goal is not None:
        current_user.daily_study_minutes_goal = payload.daily_study_minutes_goal
    if payload.preferred_quiz_difficulty is not None:
        current_user.preferred_quiz_difficulty = payload.preferred_quiz_difficulty
    if payload.preferred_explanation_level is not None:
        current_user.preferred_explanation_level = payload.preferred_explanation_level

    _save_profile(db)
    db.refresh(current_user)
    return current_user


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    token_payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
):
    """Verify current password, update password hash, and revoke other active sessions."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )

    _clear_pending_address(current_user)
    current_user.password_hash = hash_password(payload.new_password)
    db.execute(update(PasswordResetToken).where(
        PasswordResetToken.user_id == current_user.id, PasswordResetToken.used_at.is_(None)
    ).values(used_at=datetime.now(timezone.utc)))
    now = datetime.now(timezone.utc)
    current_jti = token_payload.get("jti")
    stmt = update(UserSession).where(
        UserSession.user_id == current_user.id,
        UserSession.revoked_at.is_(None),
    )
    if current_jti:
        stmt = stmt.where(UserSession.session_token_id != str(current_jti))
    db.execute(stmt.values(revoked_at=now))
    db.commit()
    return MessageResponse(message="Password updated successfully.")


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    """Initiate a password reset without revealing whether the email exists."""
    normalized_email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email).with_for_update())
    if user is not None and user.is_active:
        now = datetime.now(timezone.utc)
        # Invalidate any prior unused reset tokens for this user.
        db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )
        raw_token = generate_opaque_token(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
            )
        )
        db.commit()

        notifier = getattr(request.app.state, "password_reset_notifier", None)
        try:
            dispatch_password_reset_email(user.email, raw_token, notifier=notifier)
        except OSError:
            logging.getLogger(__name__).error("Recovery email delivery failed. Check the SMTP service.")

    return MessageResponse(
        message="If an account matches that email, password reset instructions have been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(enforce_auth_rate_limit)],
)
def reset_password(
    payload: ResetPasswordRequest,
    db: Annotated[Session, Depends(get_db)],
):
    """Verify a one-time reset token, update the user's password, and revoke active sessions."""
    now = datetime.now(timezone.utc)
    reset_record = db.scalar(
        select(PasswordResetToken).with_for_update().where(
            PasswordResetToken.token_hash == hash_token(payload.token.strip())
        )
    )
    if (
        reset_record is None
        or reset_record.used_at is not None
        or _as_utc(reset_record.expires_at) <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset token is invalid or has expired.",
        )

    user = db.get(User, reset_record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User account is unavailable.",
        )

    _clear_pending_address(user)
    user.password_hash = hash_password(payload.new_password)
    reset_record.used_at = now
    db.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.commit()
    return MessageResponse(message="Password has been reset. You can now sign in.")


def _clear_pending_address(user: User) -> None:
    user.pending_email = None
    user.email_code_hash = None
    user.email_code_expires = None


@router.post("/email/request", response_model=MessageResponse, dependencies=[Depends(enforce_auth_rate_limit)])
def request_address_change(
    payload: EmailChangeRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    db.refresh(current_user, with_for_update=True)
    if not verify_password(payload.password, current_user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    address = payload.email.lower()
    if db.scalar(select(User.id).where(User.email == address)):
        raise HTTPException(409, "This email is already in use.")
    code = generate_opaque_token(12)
    current_user.pending_email = address
    current_user.email_code_hash = hash_token(code)
    current_user.email_code_expires = datetime.now(timezone.utc) + timedelta(minutes=15)
    try:
        send_account_message(address, code)
    except OSError as exc:
        db.rollback()
        raise HTTPException(503, "Unable to send the verification code. Your email is unchanged.") from exc
    db.commit()
    return MessageResponse(message="Check your new email for the verification code.")


@router.post("/email/confirm", response_model=UserResponse, dependencies=[Depends(enforce_auth_rate_limit)])
def verify_address_change(
    payload: ConfirmEmailRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    token_payload: Annotated[dict, Depends(get_current_token_payload)],
    db: Annotated[Session, Depends(get_db)],
):
    db.refresh(current_user, with_for_update=True)
    now = datetime.now(timezone.utc)
    if (not current_user.pending_email or not current_user.email_code_expires
            or _as_utc(current_user.email_code_expires) <= now
            or not secrets.compare_digest(hash_token(payload.code.strip()), current_user.email_code_hash or "")):
        raise HTTPException(400, "The verification code is invalid or expired.")
    previous = current_user.email
    current_user.email = current_user.pending_email
    _clear_pending_address(current_user)
    with db.no_autoflush:
        db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == current_user.id,
            PasswordResetToken.used_at.is_(None)).values(used_at=now))
        db.execute(update(UserSession).where(UserSession.user_id == current_user.id,
            UserSession.session_token_id != token_payload["jti"], UserSession.revoked_at.is_(None)
        ).values(revoked_at=now))
    _save_profile(db)
    try:
        send_account_message(previous)
    except OSError:
        logging.getLogger(__name__).error("Email change notice could not be delivered.")
    return current_user


@router.get("/export", response_class=StreamingResponse, dependencies=[Depends(enforce_auth_rate_limit)])
def export_study_data(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Download personal study records, including archived lectures, as JSON Lines."""
    output = build_study_archive(db, current_user)
    return StreamingResponse(stream_archive(output), media_type="application/zip", headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": 'attachment; filename="lecture-to-life.zip"',
    })
