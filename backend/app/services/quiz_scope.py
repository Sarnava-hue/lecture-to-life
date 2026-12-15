"""A mixed quiz is available only while all its lectures are available."""

from sqlalchemy import select

from app.models.document import Document
from app.models.quiz import Quiz, QuizQuestion


def available_quiz():
    archived = select(Document.id).where(Document.is_archived.is_(True)).correlate(None)
    dependent = (
        select(QuizQuestion.quiz_id)
        .where(QuizQuestion.source_document_id.in_(archived))
        .correlate(None)
    )
    return Quiz.document_id.not_in(archived) & Quiz.id.not_in(dependent)
