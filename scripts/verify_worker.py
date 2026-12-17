"""Exercise redelivery and recovery with real PostgreSQL and Celery in disposable CI."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.models.user import User
from app.worker import process_lecture_task, recover_stalled_jobs

TRANSCRIPT = (
    "Water evaporates when sunlight warms a lake. Water vapour condenses to make clouds. "
    "Precipitation returns water to the surface. Rivers carry this water back to the sea."
)


def verify():
    if settings.ENVIRONMENT != "test" or not settings.CELERY_ENABLED:
        raise RuntimeError("Run only in a disposable Celery test stack")
    with SessionLocal() as db:
        assert db.get_bind().dialect.name == "postgresql"
        user = User(
            email=f"retry-{uuid4()}@example.invalid",
            password_hash="disabled",
            is_active=False,
        )
        db.add(user)
        db.flush()
        doc = Document(
            user_id=user.id,
            title="Water",
            filename="water.txt",
            source_type="txt",
            file_size=12,
            storage_path="fixture.txt",
            content_type="text/plain",
            extracted_text="Original lecture",
            status="processing",
        )
        db.add(doc)
        db.flush()
        stalled = ProcessingJob(
            document_id=doc.id,
            user_id=user.id,
            status="processing",
            job_type="reprocess",
            updated_at=datetime.now(timezone.utc)
            - timedelta(minutes=settings.JOB_STALE_MINUTES + 1),
            details={"reviewChanges": True, "localOnly": True, "targets": ["summary"]},
            proposal={"transcript": TRANSCRIPT},
        )
        db.add(stalled)
        db.flush()
        uid, lecture_id, old_id = user.id, doc.id, stalled.id
        db.commit()

    tasks = []

    def redeliver(args):
        assert args[0] == lecture_id
        for _ in range(4):
            tasks.append(process_lecture_task.apply_async(args=args))

    try:
        assert recover_stalled_jobs(SessionLocal, redeliver) == 1
        assert len(tasks) == 4
        tasks.append(process_lecture_task.delay(lecture_id, old_id))
        for task in tasks:
            task.get(timeout=60)
        assert recover_stalled_jobs(SessionLocal, redeliver) == 0
        with SessionLocal() as db:
            old, new = db.scalars(
                select(ProcessingJob)
                .where(ProcessingJob.document_id == lecture_id)
                .order_by(ProcessingJob.id)
            ).all()
            assert old.stage == "timed_out" and old.proposal is None
            assert new.status == "ready" and new.attempts == 1
            assert new.details["replaces"] == old.id and new.details["recoveries"] == 1
            assert new.details["localOnly"] and new.details["awaitingReview"]
            assert new.proposal["text"].strip() == TRANSCRIPT
            assert db.get(Document, lecture_id).extracted_text == "Original lecture"
        print(
            "Stalled draft recovered once across four deliveries and a late original task"
        )
    finally:
        with SessionLocal() as db:
            db.execute(delete(User).where(User.id == uid))
            db.commit()


if __name__ == "__main__":
    verify()
