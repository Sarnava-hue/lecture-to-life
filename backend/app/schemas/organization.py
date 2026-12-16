from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import StrId


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    color: str = Field(default="#4f46e5", max_length=32)
    description: str = Field(default="", max_length=1000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name is required.")
        return cleaned


class SubjectMerge(BaseModel):
    destination: int = Field(gt=0)
    source_name: str = Field(alias="sourceName", min_length=1, max_length=150)
    destination_name: str = Field(alias="destinationName", min_length=1, max_length=150)


class SubjectUpdate(BaseModel):
    expected_name: str | None = Field(default=None, alias="expectedName", max_length=150)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    color: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name cannot be empty.")
        return cleaned


class SubjectResponse(BaseModel):
    id: StrId
    name: str
    color: str
    description: str
    lecture_count: int = Field(default=0, alias="lectureCount")

    model_config = ConfigDict(populate_by_name=True)


class CourseCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    code: str = Field(default="", max_length=50)
    instructor: str = Field(default="", max_length=150)
    term: str = Field(default="", max_length=80)
    subject_id: int | None = Field(default=None, alias="subjectId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Course title is required.")
        return cleaned


class CourseUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    code: str | None = Field(default=None, max_length=50)
    instructor: str | None = Field(default=None, max_length=150)
    term: str | None = Field(default=None, max_length=80)
    subject_id: int | None = Field(default=None, alias="subjectId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("title")
    @classmethod
    def clean_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Course title cannot be empty.")
        return cleaned


class CourseResponse(BaseModel):
    id: StrId
    subject_id: StrId | None = Field(default=None, alias="subjectId")
    subject_name: str | None = Field(default=None, alias="subjectName")
    code: str
    title: str
    instructor: str
    term: str
    lecture_count: int = Field(default=0, alias="lectureCount")

    model_config = ConfigDict(populate_by_name=True)


class FolderCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    parent_id: int | None = Field(default=None, alias="parentId")
    subject_id: int | None = Field(default=None, alias="subjectId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Folder name is required.")
        return cleaned


class FolderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_id: int | None = Field(default=None, alias="parentId")
    subject_id: int | None = Field(default=None, alias="subjectId")

    model_config = ConfigDict(populate_by_name=True)

    @field_validator("name")
    @classmethod
    def clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Folder name cannot be empty.")
        return cleaned


class FolderResponse(BaseModel):
    id: StrId
    name: str
    parent_id: StrId | None = Field(default=None, alias="parentId")
    subject_id: StrId | None = Field(default=None, alias="subjectId")
    lecture_count: int = Field(default=0, alias="lectureCount")

    model_config = ConfigDict(populate_by_name=True)


class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    color: str = Field(default="", max_length=32)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Tag name is required.")
        return cleaned


class TagResponse(BaseModel):
    id: StrId
    name: str
    color: str
    lecture_count: int = Field(default=0, alias="lectureCount")

    model_config = ConfigDict(populate_by_name=True)
