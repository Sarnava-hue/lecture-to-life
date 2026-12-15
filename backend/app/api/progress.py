from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.tutor import StudyActivityLog
from app.models.user import User
from app.schemas.study import ProgressAnalyticsResponse
from app.services.analytics_service import build_progress_response

router = APIRouter(
    prefix="/api/v1/progress",
    tags=["Progress"],
)


@router.get("", response_model=ProgressAnalyticsResponse)
def get_progress_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Aggregate weekly study activity, quiz scores, and subject mastery."""
    return build_progress_response(db, current_user)


class StudyInterval(BaseModel):
    seconds: int = Field(ge=1, le=30)


@router.post("/activity")
def record_activity(
    interval: StudyInterval,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Count recent active time once per account, including overlapping tabs."""
    db.execute(select(User.id).where(User.id == current_user.id).with_for_update())
    last = db.scalar(select(StudyActivityLog.created_at).where(
        StudyActivityLog.user_id == current_user.id,
        StudyActivityLog.activity_type == "study_session",
    ).order_by(StudyActivityLog.id.desc()).limit(1))
    now = datetime.now(timezone.utc)
    seconds = interval.seconds
    if last is not None:
        elapsed = (now - last.replace(tzinfo=timezone.utc)).total_seconds()
        seconds = max(0, min(seconds, int(elapsed)))
    if seconds:
        db.add(StudyActivityLog(user_id=current_user.id, activity_type="study_session",
                                created_at=now, duration_seconds=seconds))
    db.commit()
    return {"creditedSeconds": seconds}
