from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import StrId

LectureStatus = Literal["ready", "processing", "failed"]
LectureSourceType = Literal[
    "pdf",
    "docx",
    "txt",
    "pptx",
    "ppt",
    "image",
    "audio",
    "video",
]
GenerationTarget = Literal["summary", "flashcards", "quiz", "conceptMap"]

ALLOWED_GENERATION_TARGETS: frozenset[str] = frozenset(
    {"summary", "flashcards", "quiz", "conceptMap"}
)

_ALLOWED_SOURCE_TYPES = frozenset(
    {"pdf", "docx", "txt", "pptx", "ppt", "image", "audio", "video"}
)


class LectureSegmentSchema(BaseModel):
    id: str
    label: str
    reference: str
    text: str


class ConceptNodeSchema(BaseModel):
    id: str
    label: str
    x: float
    y: float
    kind: Literal["root", "branch", "leaf"] = "branch"


class ConceptEdgeSchema(BaseModel):
    id: str
    source: str
    target: str
    label: str | None = None


class LectureResponse(BaseModel):
    """Full lecture representation matching frontend/types/study.ts Lecture."""

    id: StrId
    title: str
    subject: str
    subject_id: StrId | None = Field(default=None, alias="subjectId")
    course_id: StrId | None = Field(default=None, alias="courseId")
    course_title: str | None = Field(default=None, alias="courseTitle")
    folder_id: StrId | None = Field(default=None, alias="folderId")
    folder_name: str | None = Field(default=None, alias="folderName")
    tags: list[str] = Field(default_factory=list)
    filename: str = ""
    content_type: str = Field(default="", alias="contentType")
    file_size: int = Field(default=0, alias="fileSize")
    file_hash: str = Field(default="", alias="fileHash")
    is_archived: bool = Field(default=False, alias="isArchived")
    duration: str
    status: LectureStatus
    error_message: str | None = Field(default=None, alias="errorMessage")
    source_type: LectureSourceType = Field(alias="sourceType")
    uploaded_at: str = Field(alias="uploadedAt")
    summary: str
    key_takeaways: list[str] = Field(alias="keyTakeaways")
    segments: list[LectureSegmentSchema]
    concept_nodes: list[ConceptNodeSchema] = Field(alias="conceptNodes")
    concept_edges: list[ConceptEdgeSchema] = Field(alias="conceptEdges")
    flashcard_count: int = Field(default=0, alias="flashcardCount")
    quiz_count: int = Field(default=0, alias="quizCount")

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class UpdateLectureRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    subject: str | None = Field(default=None, min_length=1, max_length=150)
    subject_id: int | None = Field(default=None, alias="subjectId")
    course_id: int | None = Field(default=None, alias="courseId")
    folder_id: int | None = Field(default=None, alias="folderId")
    tags: list[str] | None = None
    is_archived: bool | None = Field(default=None, alias="isArchived")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("title", "subject")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank whitespace.")
        return cleaned


class UploadLectureResponse(BaseModel):
    """Response returned by POST /api/v1/lectures/upload."""

    lecture_id: StrId
    status: LectureStatus
    message: str | None = None


class LectureStatusResponse(BaseModel):
    """Response returned by GET /api/v1/lectures/{id}/status."""

    lecture_id: StrId
    status: LectureStatus
    progress: int | None = None
    error: str | None = None


def format_uploaded_at(dt: datetime) -> str:
    """Format a timestamp as an ISO-8601 UTC string."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def document_to_lecture_response(
    document: Any,
    flashcard_count: int = 0,
    quiz_count: int = 0,
) -> LectureResponse:
    """Map a Document ORM model into the frontend Lecture contract."""
    title = document.title or document.filename
    raw_status = document.status
    normalized_status: LectureStatus = (
        raw_status
        if raw_status in {"ready", "processing", "failed"}
        else "ready"
    )
    raw_source = document.source_type
    normalized_source: LectureSourceType = (
        raw_source if raw_source in _ALLOWED_SOURCE_TYPES else "pdf"
    )

    course_rel = getattr(document, "course_rel", None)
    folder_rel = getattr(document, "folder_rel", None)
    doc_tags = getattr(document, "tags", None) or []

    return LectureResponse(
        id=str(document.id),
        title=title,
        subject=document.subject or "General",
        subjectId=str(document.subject_id) if document.subject_id else None,
        courseId=str(document.course_id) if document.course_id else None,
        courseTitle=course_rel.title if course_rel else None,
        folderId=str(document.folder_id) if document.folder_id else None,
        folderName=folder_rel.name if folder_rel else None,
        tags=[t.name for t in doc_tags],
        filename=document.filename or "",
        contentType=document.content_type or "",
        fileSize=int(document.file_size or 0),
        fileHash=getattr(document, "file_hash", "") or "",
        isArchived=bool(getattr(document, "is_archived", False)),
        duration=document.duration or "—",
        status=normalized_status,
        errorMessage=document.error_message,
        sourceType=normalized_source,
        uploadedAt=format_uploaded_at(document.created_at),
        summary=document.summary or "",
        keyTakeaways=list(document.key_takeaways or []),
        segments=[
            LectureSegmentSchema(**seg) for seg in (document.segments or [])
        ],
        conceptNodes=[
            ConceptNodeSchema(**node)
            for node in (document.concept_nodes or [])
        ],
        conceptEdges=[
            ConceptEdgeSchema(**edge)
            for edge in (document.concept_edges or [])
        ],
        flashcardCount=flashcard_count,
        quizCount=quiz_count,
    )
