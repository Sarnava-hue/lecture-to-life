import logging
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import redis
from celery import Celery
from fastapi import BackgroundTasks
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.services.lecture_processor import (
    RetryableProcessingError,
    process_lecture_background,
)

logger = logging.getLogger(__name__)

celery_app = Celery(
    "lecture_to_life",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "recover-stalled-lectures": {
            "task": "lectures.recover_stalled",
            "schedule": 300.0,
        }
    },
)


def is_redis_broker_available(timeout_seconds: float = 0.5) -> bool:
    """Return True if the configured Redis Celery broker answers a quick ping."""
    try:
        client = redis.Redis.from_url(
            settings.CELERY_BROKER_URL,
            socket_connect_timeout=timeout_seconds,
            socket_timeout=timeout_seconds,
        )
        return bool(client.ping())
    except (redis.RedisError, OSError, ValueError):
        return False


@celery_app.task(
    name="lectures.process_lecture",
    bind=True,
    max_retries=settings.CELERY_TASK_MAX_RETRIES,
)
def process_lecture_task(
    self: Any,
    lecture_id: int,
    job_id: int | None = None,
) -> dict[str, Any]:
    """Celery entrypoint for asynchronous multimodal extraction & study generation."""
    retries = int(getattr(self.request, "retries", 0) or 0)
    attempt = retries + 1

    try:
        process_lecture_background(
            lecture_id=lecture_id,
            session_factory=SessionLocal,
            upload_dir=settings.upload_dir_path,
            gemini_client=None,
            job_id=job_id,
            attempt=attempt,
            raise_on_retryable=True,
        )
    except RetryableProcessingError as exc:
        countdown = min(
            60,
            max(1, settings.CELERY_RETRY_BACKOFF_SECONDS) * (2 ** retries),
        )
        raise self.retry(exc=exc, countdown=countdown)

    with SessionLocal() as db:
        record = db.get(ProcessingJob, job_id) if job_id else db.get(Document, lecture_id)
        outcome = record.status if record else "deleted"
    return {
        "lecture_id": lecture_id,
        "job_id": job_id,
        "status": outcome,
        "attempt": attempt,
    }


def recover_stalled_jobs(session_factory, enqueue, *, now=None) -> int:
    """Reclaim only the newest inactive lease, with a bounded recovery chain."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=settings.JOB_STALE_MINUTES)
    with session_factory() as db:
        latest = select(func.max(ProcessingJob.id)).group_by(ProcessingJob.document_id)
        candidates = list(db.scalars(select(ProcessingJob.document_id).where(
            ProcessingJob.id.in_(latest), ProcessingJob.status.in_(("pending", "processing")),
            ProcessingJob.updated_at < cutoff,
        ).order_by(ProcessingJob.updated_at).limit(25)))

    queued = 0
    for lecture_id in candidates:
        with session_factory() as db:
            doc = db.scalar(select(Document).where(Document.id == lecture_id)
                            .with_for_update(skip_locked=True))
            if not doc or doc.status not in {"pending", "processing"}:
                continue
            old = db.scalar(select(ProcessingJob).where(ProcessingJob.document_id == lecture_id)
                            .order_by(ProcessingJob.id.desc()).limit(1).with_for_update())
            if (not old or old.status not in {"pending", "processing"}
                    or old.updated_at.replace(tzinfo=timezone.utc) >= cutoff):
                continue
            old.status = "failed"
            old.completed_at = now
            old.stage = "timed_out"
            old.error_message = "Processing stopped before completion."
            details = old.details or {}
            retries = int(details.get("recoveries", 0))
            preview = bool(details.get("reviewChanges"))
            proposal = old.proposal if preview else None
            old.proposal = None
            doc.progress = 0
            if retries >= settings.CELERY_TASK_MAX_RETRIES:
                doc.status = "ready" if preview and doc.extracted_text else "failed"
                if doc.status == "ready":
                    doc.progress = 100
                doc.error_message = "Processing timed out repeatedly. Check the source and retry."
                db.commit()
                continue
            doc.status, doc.error_message = "pending", None
            replacement = ProcessingJob(
                user_id=doc.user_id, document_id=lecture_id, job_type=old.job_type,
                status="pending", stage="queued", queue_backend="celery", max_attempts=old.max_attempts,
                proposal=proposal,
                details={"localOnly": bool(details.get("localOnly")), "targets": details.get("targets", doc.targets),
                         "reviewChanges": preview,
                         "recoveries": retries + 1, "replaces": old.id},
            )
            db.add(replacement)
            db.flush()
            job_id = replacement.id
            db.commit()
        # Dispatch only after commit. An unavailable broker leaves a recoverable row.
        try:
            enqueue(args=[lecture_id, job_id])
            queued += 1
        except Exception as exc:
            logger.error("Could not dispatch recovered job %s (%s)", job_id, type(exc).__name__)
    return queued


@celery_app.task(name="lectures.recover_stalled")
def recover_stalled_task() -> int:
    return recover_stalled_jobs(SessionLocal, process_lecture_task.apply_async)


def dispatch_lecture_job(
    *,
    lecture_id: int,
    job_id: int,
    background_tasks: BackgroundTasks | None,
    session_factory: sessionmaker = SessionLocal,
    upload_dir: Path | None = None,
    gemini_client: Any = None,
    celery_sender: Callable[..., Any] | None = None,
) -> tuple[str, str | None, str | None]:
    """Enqueue lecture processing via Celery when configured & healthy, else BackgroundTasks.

    Returns ``(queue_backend, celery_task_id, fallback_reason)``.
    """
    use_celery = celery_sender is not None or (
        settings.CELERY_ENABLED
        and gemini_client is None
        and is_redis_broker_available()
    )
    fallback_reason: str | None = None

    if use_celery:
        sender = celery_sender or process_lecture_task.apply_async
        try:
            async_result = sender(args=[lecture_id, job_id])
            task_id = getattr(async_result, "id", None)
            return ("celery", str(task_id) if task_id else None, None)
        except Exception as exc:
            logger.warning(
                "Celery enqueue failed for lecture %s; falling back to BackgroundTasks: %s",
                lecture_id,
                type(exc).__name__,
            )
            fallback_reason = "Queue unavailable. Running locally."
    elif settings.CELERY_ENABLED and gemini_client is None:
        fallback_reason = "Redis broker unavailable; fell back to FastAPI BackgroundTasks."

    if background_tasks is not None:
        background_tasks.add_task(
            process_lecture_background,
            lecture_id,
            session_factory,
            upload_dir,
            gemini_client,
            job_id,
        )
    else:
        process_lecture_background(
            lecture_id=lecture_id,
            session_factory=session_factory,
            upload_dir=upload_dir,
            gemini_client=gemini_client,
            job_id=job_id,
        )
    return ("background", None, fallback_reason)
