from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.dependencies import get_db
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
