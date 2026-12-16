from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings
from app.schemas.auth import StrId

LectureStatus = Literal["pending", "ready", "processing", "failed"]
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


class ProcessingJobResponse(BaseModel):
    can_recover: bool = Field(default=False, alias="canRecover")
    """Serializable background processing job snapshot."""

    id: StrId
    lecture_id: StrId = Field(alias="lectureId")
    job_type: str = Field(alias="jobType")
    status: LectureStatus
    stage: str
    progress: int
    attempts: int
    max_attempts: int = Field(alias="maxAttempts")
    queue_backend: str = Field(alias="queueBackend")
    celery_task_id: str | None = Field(default=None, alias="celeryTaskId")
    error_message: str | None = Field(default=None, alias="errorMessage")
    details: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = Field(default=None, alias="startedAt")
    completed_at: str | None = Field(default=None, alias="completedAt")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )


class DiagramMask(BaseModel):
    left: int = Field(ge=0, le=99)
    top: int = Field(ge=0, le=99)
    width: int = Field(ge=1, le=100)
    height: int = Field(ge=1, le=100)
    prompt: str = Field(min_length=1, max_length=180)
    answer: str = Field(min_length=1, max_length=300)


class DiagramEdit(BaseModel):
    previous: list[DiagramMask] = Field(max_length=50)
    masks: list[DiagramMask] = Field(max_length=50)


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
    updated_at: str = Field(alias="updatedAt")
    duration: str
    status: LectureStatus
    error_message: str | None = Field(default=None, alias="errorMessage")
    processing_stage: str | None = Field(default=None, alias="processingStage")
    processing_attempts: int = Field(default=0, alias="processingAttempts")
    latest_job: ProcessingJobResponse | None = Field(default=None, alias="latestJob")
    source_type: LectureSourceType = Field(alias="sourceType")
    uploaded_at: str = Field(alias="uploadedAt")
    summary: str
    summary_variants: dict[str, Any] = Field(
        default_factory=dict, alias="summaryVariants"
    )
    key_takeaways: list[str] = Field(alias="keyTakeaways")
    source_revision: int = Field(default=0, alias="sourceRevision")
    has_transcript_override: bool = Field(default=False, alias="hasTranscriptOverride")
    diagram_masks: list[DiagramMask] = Field(default_factory=list, alias="diagramMasks")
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
    job_id: StrId | None = None
    message: str | None = None


class LectureStatusResponse(BaseModel):
    can_recover: bool = False
    """Response returned by GET /api/v1/lectures/{id}/status."""

    lecture_id: StrId
    status: LectureStatus
    progress: int | None = None
    error: str | None = None
    job_id: StrId | None = None
    stage: str | None = None
    attempts: int | None = None
    max_attempts: int | None = None
    queue_backend: str | None = None


def format_uploaded_at(dt: datetime) -> str:
    """Format a timestamp as an ISO-8601 UTC string."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def normalize_lecture_status(raw_status: str | None) -> LectureStatus:
    """Normalize persisted job/document states into the public LectureStatus union."""
    if raw_status in {"pending", "ready", "processing", "failed"}:
        return raw_status  # type: ignore[return-value]
    return "ready"


def processing_job_to_response(job: Any) -> ProcessingJobResponse:
    """Convert a ProcessingJob ORM object into ProcessingJobResponse."""
    return ProcessingJobResponse(
        canRecover=job.status in {"processing", "pending"} and job.updated_at.replace(tzinfo=timezone.utc)
        <= datetime.now(timezone.utc) - timedelta(minutes=settings.JOB_STALE_MINUTES),
        id=str(job.id),
        lectureId=str(job.document_id),
        jobType=job.job_type or "extraction",
        status=normalize_lecture_status(job.status),
        stage=job.stage or "queued",
        progress=int(job.progress or 0),
        attempts=int(job.attempts or 0),
        maxAttempts=int(job.max_attempts or 3),
        queueBackend=job.queue_backend or "background",
        celeryTaskId=job.celery_task_id,
        errorMessage=job.error_message,
        details=dict(job.details or {}),
        startedAt=format_uploaded_at(job.started_at) if job.started_at else None,
        completedAt=(
            format_uploaded_at(job.completed_at) if job.completed_at else None
        ),
        createdAt=format_uploaded_at(job.created_at),
        updatedAt=format_uploaded_at(job.updated_at),
    )


def document_to_lecture_response(
    document: Any,
    flashcard_count: int = 0,
    quiz_count: int = 0,
    latest_job: Any = None,
    compact: bool = False,
) -> LectureResponse:
    """Map a Document ORM model into the frontend Lecture contract."""
    title = document.title or document.filename
    normalized_status = normalize_lecture_status(document.status)
    raw_source = document.source_type
    normalized_source: LectureSourceType = (
        raw_source if raw_source in _ALLOWED_SOURCE_TYPES else "pdf"
    )

    course_rel = getattr(document, "course_rel", None)
    folder_rel = getattr(document, "folder_rel", None)
    doc_tags = getattr(document, "tags", None) or []
    job_schema = processing_job_to_response(latest_job) if latest_job else None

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
        updatedAt=format_uploaded_at(document.updated_at),
        duration=document.duration or "—",
        status=normalized_status,
        errorMessage=document.error_message,
        processingStage=job_schema.stage if job_schema else None,
        processingAttempts=job_schema.attempts if job_schema else 0,
        latestJob=job_schema,
        sourceType=normalized_source,
        uploadedAt=format_uploaded_at(document.created_at),
        summary=(document.summary or "")[:240] if compact else document.summary or "",
        summaryVariants={} if compact else dict(getattr(document, "summary_variants", None) or {}),
        keyTakeaways=[] if compact else list(document.key_takeaways or []),
        sourceRevision=document.source_revision or 0,
        hasTranscriptOverride=False if compact else bool(document.transcript_override),
        diagramMasks=[] if compact or document.source_type != "image" else document.diagram_masks or [],
        segments=[] if compact else [
            LectureSegmentSchema(**seg) for seg in (document.segments or [])
        ],
        conceptNodes=[] if compact else [
            ConceptNodeSchema(**node)
            for node in (document.concept_nodes or [])
        ],
        conceptEdges=[] if compact else [
            ConceptEdgeSchema(**edge)
            for edge in (document.concept_edges or [])
        ],
        flashcardCount=flashcard_count,
        quizCount=quiz_count,
    )
