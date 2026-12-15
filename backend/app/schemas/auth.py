from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, EmailStr, Field, field_validator

from app.core.security import MAX_BCRYPT_PASSWORD_BYTES

StrId = Annotated[str, BeforeValidator(str)]
QuizDifficultyPref = Literal["Easy", "Medium", "Hard"]
ExplanationLevelPref = Literal[
    "Beginner",
    "Intermediate",
    "Advanced",
    "University Exam",
]


def _format_iso_timestamp(value: datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _validate_password_length(value: str) -> str:
    if len(value.encode("utf-8")) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError("Password must not exceed 72 UTF-8 bytes.")
    return value


class UserCreate(BaseModel):
    """Payload for registering a new user account."""

    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        return _validate_password_length(value)


class UserLogin(BaseModel):
    """Payload for JSON email/password sign-in."""

    email: EmailStr
    password: str


class UserResponse(BaseModel):
    local_only: bool = Field(default=False, alias="localOnly")
    timezone_name: str = Field(default="UTC", alias="timezoneName")
    """Public user profile & study preferences returned by auth endpoints."""

    id: StrId
    name: str
    email: EmailStr
    is_active: bool = True
    field_of_study: str = Field(default="", alias="fieldOfStudy")
    bio: str = ""
    daily_cards_goal: int = Field(default=20, alias="dailyCardsGoal")
    daily_study_minutes_goal: int = Field(default=45, alias="dailyStudyMinutesGoal")
    preferred_quiz_difficulty: str = Field(
        default="Medium", alias="preferredQuizDifficulty"
    )
    preferred_explanation_level: str = Field(
        default="Intermediate", alias="preferredExplanationLevel"
    )
    created_at: str | None = Field(default=None, alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    @field_validator("name", mode="before")
    @classmethod
    def coerce_nullable_name(cls, value: str | None) -> str:
        return value or ""

    @field_validator("created_at", mode="before")
    @classmethod
    def serialize_created_at(cls, value: datetime | str | None) -> str | None:
        return _format_iso_timestamp(value)


class UserProfileUpdateRequest(BaseModel):
    local_only: bool | None = Field(default=None, alias="localOnly")
    timezone_name: str | None = Field(default=None, alias="timezoneName", max_length=64)

    @field_validator("timezone_name")
    @classmethod
    def valid_zone(cls, value):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        if value:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError("Unknown time zone") from exc
        return value or None

    """Payload for updating the authenticated user's profile and study settings."""

    name: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    field_of_study: str | None = Field(
        default=None, max_length=150, alias="fieldOfStudy"
    )
    bio: str | None = Field(default=None, max_length=1000)
    daily_cards_goal: int | None = Field(
        default=None, ge=5, le=200, alias="dailyCardsGoal"
    )
    daily_study_minutes_goal: int | None = Field(
        default=None, ge=5, le=720, alias="dailyStudyMinutesGoal"
    )
    preferred_quiz_difficulty: QuizDifficultyPref | None = Field(
        default=None, alias="preferredQuizDifficulty"
    )
    preferred_explanation_level: ExplanationLevelPref | None = Field(
        default=None, alias="preferredExplanationLevel"
    )

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("name")
    @classmethod
    def strip_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Name must be at least 2 characters.")
        return cleaned


class TokenResponse(BaseModel):
    """JWT access & refresh token response paired with the authenticated user profile."""

    access_token: str
    refresh_token: str | None = None
    session_id: StrId | None = None
    token_type: str = "bearer"
    user: UserResponse


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=512)


class LogoutAllRequest(BaseModel):
    keep_current: bool = Field(default=False, alias="keepCurrent")

    model_config = ConfigDict(populate_by_name=True)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=72, alias="currentPassword")
    new_password: str = Field(..., min_length=8, max_length=72, alias="newPassword")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("new_password")
    @classmethod
    def validate_new_password_bytes(cls, value: str) -> str:
        return _validate_password_length(value)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=72, alias="newPassword")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("new_password")
    @classmethod
    def validate_reset_password_bytes(cls, value: str) -> str:
        return _validate_password_length(value)


class UserSessionResponse(BaseModel):
    id: StrId
    user_agent: str = Field(alias="userAgent")
    ip_address: str = Field(alias="ipAddress")
    created_at: str = Field(alias="createdAt")
    last_active_at: str = Field(alias="lastActiveAt")
    expires_at: str = Field(alias="expiresAt")
    is_current: bool = Field(alias="isCurrent")

    model_config = ConfigDict(populate_by_name=True)


class MessageResponse(BaseModel):
    message: str


class EmailChangeRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value: str) -> str:
        return _validate_password_length(value)


class ConfirmEmailRequest(BaseModel):
    code: str = Field(min_length=8, max_length=128)
