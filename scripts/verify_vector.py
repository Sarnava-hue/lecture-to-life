"""Run with python - from a disposable backend working directory. Everything rolls back."""

from uuid import uuid4

from sqlalchemy import text

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.lecture_chunk import LectureChunk
from app.models.tutor import TutorMessage
from app.models.user import User
from app.services.rag_service import _query_pgvector_similarities, pgvector_extension_enabled


def verify():
    if settings.ENVIRONMENT != "test":
        raise RuntimeError("Use only a disposable test environment")
    with SessionLocal() as db:
        assert db.get_bind().dialect.name == "postgresql"
        enabled = pgvector_extension_enabled(db)
        user = User(
            email=f"synthetic-{uuid4()}@example.invalid", password_hash="disabled", is_active=False
        )
        db.add(user)
        db.flush()
        doc = Document(
            user_id=user.id,
            filename="course.txt",
            title="Rivers",
            content_type="text/plain",
            storage_path="fixture.txt",
            file_size=10,
            status="ready",
        )
        db.add(doc)
        db.flush()
        chunks = []
        for index, (vector, model) in enumerate(
            [
                ([1.0, 0.0], settings.GEMINI_EMBEDDING_MODEL),
                ([1.0], settings.GEMINI_EMBEDDING_MODEL),
                ([1.0, 0.0], "retired-model"),
                (None, None),
            ]
        ):
            chunk = LectureChunk(
                document_id=doc.id,
                user_id=user.id,
                chunk_index=index,
                text="River",
                embedding=vector,
                embedding_model=model,
            )
            chunks.append(chunk)
            db.add(chunk)
        db.flush()
        for scope in (doc.id, None):
            sims = _query_pgvector_similarities(db, user.id, [1.0, 0.0], scope, 5)
            assert sims == ({chunks[0].id: 1.0} if enabled else {}), sims
        if enabled:
            # A malformed historic embedding forces the SQL vector cast to fail inside the savepoint.
            chunks[1].embedding = ["invalid", 0.0]
            db.flush()
            assert not _query_pgvector_similarities(db, user.id, [1.0, 0.0], doc.id, 5)
        db.add(
            TutorMessage(
                user_id=user.id, document_id=doc.id, role="assistant", content="River", citations=[]
            )
        )
        db.flush()
        assert db.scalar(text("SELECT 1")) == 1
        db.rollback()
        print("Vector extension", enabled, "and fallback history write passed")


if __name__ == "__main__":
    verify()
