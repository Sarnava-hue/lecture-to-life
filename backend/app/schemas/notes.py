from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import StrId
from app.schemas.study import ExplanationLevel, SummaryMode


class SummarySectionSchema(BaseModel):
    heading: str
    content: str
    source_ref: str = Field(default="", alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class SummarizeLectureRequest(BaseModel):
    mode: SummaryMode = "detailed"
    explanation_level: ExplanationLevel | None = Field(
        default=None, alias="explanationLevel"
    )
    regenerate: bool = False

    model_config = ConfigDict(populate_by_name=True)


class LectureSummaryVariantResponse(BaseModel):
    generation_version: int | None = Field(default=None, alias="generationVersion")
    source_revision: int | None = Field(default=None, alias="sourceRevision")
    method: str = ""
    lecture_id: StrId = Field(alias="lectureId")
    mode: SummaryMode
    explanation_level: ExplanationLevel = Field(alias="explanationLevel")
    summary: str
    key_takeaways: list[str] = Field(default_factory=list, alias="keyTakeaways")
    sections: list[SummarySectionSchema] = Field(default_factory=list)
    updated_at: str = Field(alias="updatedAt")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteSectionSchema(BaseModel):
    heading: str
    subheading: str = ""
    explanation: str
    source_ref: str = Field(default="", alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteDefinitionSchema(BaseModel):
    term: str
    definition: str
    source_ref: str = Field(default="", alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteFormulaSchema(BaseModel):
    name: str
    expression: str
    explanation: str = ""
    source_ref: str = Field(default="", alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteExampleSchema(BaseModel):
    title: str
    content: str
    source_ref: str = Field(default="", alias="sourceRef")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteComparisonSchema(BaseModel):
    title: str
    left_label: str = Field(alias="leftLabel")
    left_points: list[str] = Field(default_factory=list, alias="leftPoints")
    right_label: str = Field(alias="rightLabel")
    right_points: list[str] = Field(default_factory=list, alias="rightPoints")
    summary: str = ""

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteProsConsSchema(BaseModel):
    topic: str
    advantages: list[str] = Field(default_factory=list)
    disadvantages: list[str] = Field(default_factory=list)


class StudyNoteHighlightSchema(BaseModel):
    id: str
    text: str
    color: str = "amber"
    section: str = ""
    note: str = ""


class StudyNoteAnnotationSchema(BaseModel):
    id: str
    target: str = ""
    content: str
    created_at: str = Field(default="", alias="createdAt")

    model_config = ConfigDict(populate_by_name=True)


class StudyNoteResponse(BaseModel):
    outdated: bool = False
    id: StrId
    lecture_id: StrId = Field(alias="lectureId")
    lecture_title: str = Field(alias="lectureTitle")
    subject: str
    title: str
    summary_mode: SummaryMode = Field(alias="summaryMode")
    explanation_level: ExplanationLevel = Field(alias="explanationLevel")
    summary_text: str = Field(alias="summaryText")
    sections: list[StudyNoteSectionSchema] = Field(default_factory=list)
    definitions: list[StudyNoteDefinitionSchema] = Field(default_factory=list)
    important_concepts: list[str] = Field(
        default_factory=list, alias="importantConcepts"
    )
    formulas: list[StudyNoteFormulaSchema] = Field(default_factory=list)
    examples: list[StudyNoteExampleSchema] = Field(default_factory=list)
    comparisons: list[StudyNoteComparisonSchema] = Field(default_factory=list)
    advantages_disadvantages: list[StudyNoteProsConsSchema] = Field(
        default_factory=list, alias="advantagesDisadvantages"
    )
    key_facts: list[str] = Field(default_factory=list, alias="keyFacts")
    exam_points: list[str] = Field(default_factory=list, alias="examPoints")
    revision_points: list[str] = Field(
        default_factory=list, alias="revisionPoints"
    )
    source_references: list[str] = Field(
        default_factory=list, alias="sourceReferences"
    )
    highlights: list[StudyNoteHighlightSchema] = Field(default_factory=list)
    annotations: list[StudyNoteAnnotationSchema] = Field(default_factory=list)
    custom_markdown: str = Field(default="", alias="customMarkdown")
    created_at: str = Field(alias="createdAt")
    updated_at: str = Field(alias="updatedAt")

    model_config = ConfigDict(populate_by_name=True)


class GenerateStudyNoteRequest(BaseModel):
    lecture_id: str = Field(alias="lectureId")
    summary_mode: SummaryMode = Field(default="detailed", alias="summaryMode")
    explanation_level: ExplanationLevel | None = Field(
        default=None, alias="explanationLevel"
    )
    title: str | None = Field(default=None, max_length=255)

    model_config = ConfigDict(populate_by_name=True)


class UpdateStudyNoteRequest(BaseModel):
    expected_update: str | None = Field(default=None, alias="expectedUpdate")
    title: str | None = Field(default=None, min_length=1, max_length=255)
    summary_mode: SummaryMode | None = Field(default=None, alias="summaryMode")
    explanation_level: ExplanationLevel | None = Field(
        default=None, alias="explanationLevel"
    )
    summary_text: str | None = Field(default=None, alias="summaryText")
    sections: list[dict[str, Any]] | None = None
    definitions: list[dict[str, Any]] | None = None
    important_concepts: list[str] | None = Field(
        default=None, alias="importantConcepts"
    )
    formulas: list[dict[str, Any]] | None = None
    examples: list[dict[str, Any]] | None = None
    comparisons: list[dict[str, Any]] | None = None
    advantages_disadvantages: list[dict[str, Any]] | None = Field(
        default=None, alias="advantagesDisadvantages"
    )
    key_facts: list[str] | None = Field(default=None, alias="keyFacts")
    exam_points: list[str] | None = Field(default=None, alias="examPoints")
    revision_points: list[str] | None = Field(
        default=None, alias="revisionPoints"
    )
    source_references: list[str] | None = Field(
        default=None, alias="sourceReferences"
    )
    highlights: list[StudyNoteHighlightSchema] | None = None
    annotations: list[StudyNoteAnnotationSchema] | None = None
    custom_markdown: str | None = Field(default=None, alias="customMarkdown")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Note title cannot be blank.")
        return cleaned
