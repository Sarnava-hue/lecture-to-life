from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.planner import StudyPlanTask
from app.models.user import User
from app.schemas.auth import StrId
from app.schemas.document import format_uploaded_at
from app.services.analytics_service import compute_user_analytics

router = APIRouter(
    prefix="/api/v1/planner",
    tags=["Study Planner"],
)

TaskType = Literal["revision", "flashcards", "quiz", "reading", "custom"]
TaskPriority = Literal["high", "medium", "low"]
TaskStatus = Literal["pending", "completed", "skipped"]


class StudyPlanTaskResponse(BaseModel):
    quiz_id: StrId | None = Field(default=None, alias="quizId")
    id: StrId
    lecture_id: StrId | None = Field(default=None, alias="lectureId")
    title: str
    subject: str
    task_type: TaskType = Field(alias="taskType")
    scheduled_date: str = Field(alias="scheduledDate")
    duration_minutes: int = Field(alias="durationMinutes")
    priority: TaskPriority
    status: TaskStatus
    notes: str = ""
    completed_at: str | None = Field(default=None, alias="completedAt")
    created_at: str = Field(alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


class CreateStudyPlanTaskRequest(BaseModel):
    lecture_id: str | None = Field(default=None, alias="lectureId")
    title: str = Field(..., min_length=1, max_length=255)
    subject: str = Field(default="General", min_length=1, max_length=150)
    task_type: TaskType = Field(default="revision", alias="taskType")
    scheduled_date: date | None = Field(default=None, alias="scheduledDate")
    duration_minutes: int = Field(default=30, ge=5, le=480, alias="durationMinutes")
    priority: TaskPriority = "medium"
    notes: str = ""

    model_config = ConfigDict(populate_by_name=True)


class UpdateStudyPlanTaskRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    subject: str | None = Field(default=None, min_length=1, max_length=150)
    task_type: TaskType | None = Field(default=None, alias="taskType")
    scheduled_date: date | None = Field(default=None, alias="scheduledDate")
    duration_minutes: int | None = Field(
        default=None, ge=5, le=480, alias="durationMinutes"
    )
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    notes: str | None = None

    model_config = ConfigDict(populate_by_name=True)


def _task_to_response(task: StudyPlanTask) -> StudyPlanTaskResponse:
    return StudyPlanTaskResponse(
        id=str(task.id),
        quizId=str(task.quiz_id) if task.quiz_id else None,
        lectureId=str(task.document_id) if task.document_id else None,
        title=task.title,
        subject=task.subject,
        taskType=task.task_type if task.task_type in {"revision", "flashcards", "quiz", "reading", "custom"} else "revision",  # type: ignore[arg-type]
        scheduledDate=task.scheduled_date.isoformat(),
        durationMinutes=task.duration_minutes,
        priority=task.priority if task.priority in {"high", "medium", "low"} else "medium",  # type: ignore[arg-type]
        status=task.status if task.status in {"pending", "completed", "skipped"} else "pending",  # type: ignore[arg-type]
        notes=task.notes or "",
        completedAt=format_uploaded_at(task.completed_at) if task.completed_at else None,
        createdAt=format_uploaded_at(task.created_at),
    )


def _resolve_optional_doc_id(
    raw_id: str | None, user_id: int, db: Session
) -> tuple[int | None, str | None]:
    if not raw_id or raw_id == "none":
        return None, None
    try:
        doc_id = int(raw_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid lectureId."
        ) from exc
    doc = db.scalar(
        select(Document).where(Document.id == doc_id, Document.user_id == user_id)
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lecture not found."
        )
    return doc.id, doc.subject or "General"


@router.get("/tasks", response_model=list[StudyPlanTaskResponse])
def list_planner_tasks(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: str | None = Query(default=None, alias="status"),
):
    """List scheduled study tasks for the authenticated user ordered by date."""
    stmt = select(StudyPlanTask).where(StudyPlanTask.user_id == current_user.id)
    if status_filter in {"pending", "completed", "skipped"}:
        stmt = stmt.where(StudyPlanTask.status == status_filter)
    tasks = db.scalars(
        stmt.order_by(StudyPlanTask.scheduled_date.asc(), StudyPlanTask.id.asc())
    ).all()
    return [_task_to_response(t) for t in tasks]


@router.post(
    "/tasks",
    response_model=StudyPlanTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_planner_task(
    payload: CreateStudyPlanTaskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Create a custom scheduled study task linked optionally to a lecture."""
    doc_id, doc_subject = _resolve_optional_doc_id(
        payload.lecture_id, current_user.id, db
    )
    task = StudyPlanTask(
        user_id=current_user.id,
        document_id=doc_id,
        title=payload.title.strip(),
        subject=(payload.subject.strip() or doc_subject or "General")[:150],
        task_type=payload.task_type,
        scheduled_date=payload.scheduled_date or datetime.now(ZoneInfo(current_user.timezone_name)).date(),
        duration_minutes=payload.duration_minutes,
        priority=payload.priority,
        status="pending",
        notes=payload.notes.strip(),
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return _task_to_response(task)


class Availability(BaseModel):
    minutes: list[Annotated[int, Field(ge=0, le=480)]] | None = Field(default=None, min_length=7, max_length=7)
    examDate: date | None = None


@router.get("/availability")
def availability(current_user: Annotated[User, Depends(get_current_user)]):
    week = current_user.week_minutes
    return {"minutes": list(map(int, week.split(","))) if week else [current_user.daily_study_minutes_goal] * 7,
            "examDate": current_user.exam_date, "custom": bool(week), "timezone": current_user.timezone_name}


@router.put("/availability")
def set_availability(payload: Availability, current_user: Annotated[User, Depends(get_current_user)],
                     db: Annotated[Session, Depends(get_db)]):
    current_user.week_minutes = ",".join(map(str, payload.minutes)) if payload.minutes else None
    current_user.exam_date = payload.examDate.isoformat() if payload.examDate else None
    db.commit()
    return availability(current_user)


@router.post(
    "/auto-schedule",
    response_model=list[StudyPlanTaskResponse],
    status_code=status.HTTP_201_CREATED,
)
def auto_schedule_study_plan(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    preview: bool = False,
):
    """Auto-generate study tasks for weak areas, due flashcards, and pending revisions."""
    db.refresh(current_user, with_for_update=True)
    analytics = compute_user_analytics(db, current_user)
    today = datetime.now(ZoneInfo(current_user.timezone_name)).date()

    tasks = db.scalars(select(StudyPlanTask).where(
        StudyPlanTask.user_id == current_user.id, StudyPlanTask.status != "skipped"
    )).all()
    existing_pending_titles = {(t.document_id, t.title) for t in tasks if t.status == "pending"}
    created: list[StudyPlanTask] = []
    minutes = availability(current_user)["minutes"]
    deadline = date.fromisoformat(current_user.exam_date) if current_user.exam_date else None
    week = [today + timedelta(days=i) for i in range(7)]
    capacity = {day: minutes[day.weekday()] for day in week if deadline is None or day < deadline}
    for task in tasks:
        if task.scheduled_date in capacity:
            capacity[task.scheduled_date] -= task.duration_minutes

    def schedule(task: StudyPlanTask) -> None:
        key = (task.document_id, task.title)
        if key in existing_pending_titles:
            return
        available = [day for day, free in capacity.items() if free >= 5]
        if not available:
            return
        day = min(available, key=lambda date: (-capacity[date], date))
        task.duration_minutes = min(capacity[day], task.duration_minutes)
        capacity[day] -= task.duration_minutes
        task.scheduled_date = day
        if preview:
            task.id = -(len(created)+1)
            task.created_at = datetime.now(timezone.utc)
        else:
            db.add(task)
        created.append(task)
        existing_pending_titles.add(key)

    for weak in analytics.get("weak_areas", [])[:4]:
        title = f"Reinforce weak topic: {weak.topic}"
        doc_id = int(weak.lecture_id) if weak.lecture_id else None
        task = StudyPlanTask(
            user_id=current_user.id,
            document_id=doc_id,
            title=title[:255],
            subject=weak.subject[:150],
            task_type="revision",
            duration_minutes=min(45, max(15, current_user.daily_study_minutes_goal)),
            priority="high",
            status="pending",
            notes=weak.reason,
        )
        schedule(task)

    for rev in analytics.get("upcoming_revisions", [])[:4]:
        is_quiz = "/quizzes" in rev.href
        title = (
            f"Retake/complete quiz: {rev.lecture_title}"
            if is_quiz
            else f"Review due flashcards: {rev.lecture_title}"
        )
        task = StudyPlanTask(
            user_id=current_user.id,
            document_id=int(rev.lecture_id),
            title=title[:255],
            subject=rev.subject[:150],
            task_type="quiz" if is_quiz else "flashcards",
            duration_minutes=25 if is_quiz else 20,
            priority="high" if is_quiz else "medium",
            status="pending",
            notes=rev.reason,
        )
        schedule(task)

    if preview:
        return [_task_to_response(t) for t in created]
    db.commit()
    for task in created:
        db.refresh(task)
    return [_task_to_response(t) for t in created]


@router.patch("/tasks/{task_id}", response_model=StudyPlanTaskResponse)
def update_planner_task(
    task_id: int,
    payload: UpdateStudyPlanTaskRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Update a study task's schedule, priority, or completion state."""
    task = db.scalar(
        select(StudyPlanTask).where(
            StudyPlanTask.id == task_id,
            StudyPlanTask.user_id == current_user.id,
        )
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study task not found."
        )

    was_completed = task.status == "completed"
    if payload.title is not None:
        task.title = payload.title.strip()[:255]
    if payload.subject is not None:
        task.subject = payload.subject.strip()[:150]
    if payload.task_type is not None:
        task.task_type = payload.task_type
        if payload.task_type != "quiz":
            task.quiz_id = None
    if payload.scheduled_date is not None:
        task.scheduled_date = payload.scheduled_date
    if payload.duration_minutes is not None:
        task.duration_minutes = payload.duration_minutes
    if payload.priority is not None:
        task.priority = payload.priority
    if payload.notes is not None:
        task.notes = payload.notes.strip()
    if payload.status is not None:
        task.status = payload.status
        if payload.status == "completed":
            if not was_completed:
                task.completed_at = datetime.now(timezone.utc)
        else:
            task.completed_at = None

    db.commit()
    db.refresh(task)
    return _task_to_response(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_planner_task(
    task_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Delete an owned study planner task."""
    task = db.scalar(
        select(StudyPlanTask).where(
            StudyPlanTask.id == task_id,
            StudyPlanTask.user_id == current_user.id,
        )
    )
    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study task not found."
        )
    db.delete(task)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

