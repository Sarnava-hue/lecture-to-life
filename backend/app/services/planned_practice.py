from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.planner import StudyPlanTask


def finish_practice(
    db: Session,
    task_id: int | None,
    user_id: int,
    document_id: int,
    kind: str,
    quiz_id: int | None = None,
):
    """Only close the pending block the student launched from their plan."""
    if task_id:
        db.execute(
            update(StudyPlanTask)
            .where(
                StudyPlanTask.id == task_id,
                StudyPlanTask.user_id == user_id,
                StudyPlanTask.document_id == document_id,
                StudyPlanTask.task_type == kind,
                StudyPlanTask.quiz_id.is_(None) | (StudyPlanTask.quiz_id == quiz_id),
                StudyPlanTask.status == "pending",
            )
            .values(status="completed", completed_at=datetime.now(timezone.utc))
        )
