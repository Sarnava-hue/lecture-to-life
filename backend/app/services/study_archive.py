"""Portable student data, with a separate file for each collection."""
import json
from tempfile import SpooledTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, LectureRevision
from app.models.flashcard import Flashcard
from app.models.organization import Course, Folder, Subject, Tag, document_tags
from app.models.planner import StudyPlanTask
from app.models.practice import RecallObservation, ReviewReceipt
from app.models.quiz import Quiz, QuizAttempt, QuizQuestion, QuizRun
from app.models.study_note import StudyNote
from app.models.tutor import StudyActivityLog, TutorMessage
from app.models.user import User
from app.schemas.auth import UserResponse


def build_study_archive(db: Session, user: User):
    # Never export ORM user/session rows, credentials, internal paths, or job diagnostics.
    output = SpooledTemporaryFile(max_size=8 * 1024 * 1024)
    try:
        with ZipFile(output, mode="w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("profile.json", UserResponse.model_validate(user).model_dump_json(by_alias=True))
            docs = select(Document.id).where(Document.user_id == user.id)
            quizzes = select(Quiz.id).where(Quiz.user_id == user.id)
            tables = {
                model.__tablename__: select(model.__table__).where(model.user_id == user.id)
                for model in (Course, Subject, Tag, Folder, StudyNote, Quiz, QuizAttempt,
                              RecallObservation, ReviewReceipt, Flashcard, StudyPlanTask, TutorMessage, StudyActivityLog)
            }
            public_fields = [column for column in Document.__table__.columns
                             if column.name not in {"storage_path", "file_hash", "error_message", "upload_key"}]
            tables.update(
                documents=select(*public_fields).where(Document.user_id == user.id),
                revisions=select(LectureRevision.__table__).where(LectureRevision.document_id.in_(docs)),
                document_tags=select(document_tags).where(document_tags.c.document_id.in_(docs)),
                questions=select(QuizQuestion.__table__).where(QuizQuestion.quiz_id.in_(quizzes)),
                runs=select(QuizRun.__table__).where(QuizRun.quiz_id.in_(quizzes)),
            )
            for name, statement in tables.items():
                with archive.open(f"{name}.jsonl", "w") as target:
                    rows = db.execute(statement.execution_options(yield_per=20)).mappings()
                    for row in rows:
                        line = json.dumps(dict(row), default=str, ensure_ascii=False)
                        target.write((line + "\n").encode("utf-8"))
        output.seek(0)
        return output
    except Exception:
        output.close()
        raise


def stream_archive(output):
    with output:
        while block := output.read(65536):
            yield block
