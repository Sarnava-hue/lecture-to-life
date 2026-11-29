import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

import redis
from celery import Celery
from fastapi import BackgroundTasks
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.session import SessionLocal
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

    return {
        "lecture_id": lecture_id,
        "job_id": job_id,
        "status": "ready",
        "attempt": attempt,
    }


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
                exc,
            )
            fallback_reason = str(exc)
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
