from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.organization import Course, Folder, Subject, Tag, document_tags
from app.models.user import User
from app.schemas.organization import (
    CourseCreate,
    CourseResponse,
    CourseUpdate,
    FolderCreate,
    FolderResponse,
    FolderUpdate,
    SubjectCreate,
    SubjectMerge,
    SubjectResponse,
    SubjectUpdate,
    TagCreate,
    TagResponse,
)
from app.services import tag_service

router = APIRouter(
    prefix="/api/v1",
    tags=["Organization"],
)


def _get_owned_or_404(model: type, entity_id: int, user_id: int, db: Session, label: str):
    row = db.scalar(
        select(model).where(model.id == entity_id, model.user_id == user_id)
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{label} not found.",
        )
    return row


@router.get("/subjects", response_model=list[SubjectResponse])
def list_subjects(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subjects = db.scalars(
        select(Subject)
        .where(Subject.user_id == current_user.id)
        .order_by(Subject.name.asc())
    ).all()
    counts = dict(
        db.execute(
            select(Document.subject_id, func.count(Document.id))
            .where(Document.user_id == current_user.id, Document.subject_id.is_not(None))
            .group_by(Document.subject_id)
        ).all()
    )
    return [
        SubjectResponse(
            id=str(s.id),
            name=s.name,
            color=s.color,
            description=s.description,
            lectureCount=counts.get(s.id, 0),
        )
        for s in subjects
    ]


@router.post("/subjects", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    existing = db.scalar(
        select(Subject).where(
            Subject.user_id == current_user.id,
            func.lower(Subject.name) == payload.name.lower(),
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject with this name already exists.",
        )
    subject = Subject(
        user_id=current_user.id,
        name=payload.name,
        color=payload.color.strip() or "#4f46e5",
        description=payload.description.strip(),
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return SubjectResponse(
        id=str(subject.id),
        name=subject.name,
        color=subject.color,
        description=subject.description,
        lectureCount=0,
    )


@router.patch("/subjects/{subject_id}", response_model=SubjectResponse)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subject = db.scalar(select(Subject).where(
        Subject.id == subject_id, Subject.user_id == current_user.id
    ).with_for_update())
    if subject is None:
        raise HTTPException(404, "Subject not found.")
    if payload.expected_name is not None and payload.expected_name != subject.name:
        raise HTTPException(409, "This subject changed. Refresh the library before renaming it.")
    if payload.name is not None:
        cleaned = payload.name.strip()
        dup = db.scalar(
            select(Subject).where(
                Subject.user_id == current_user.id,
                func.lower(Subject.name) == cleaned.lower(),
                Subject.id != subject.id,
            )
        )
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Subject with this name already exists.",
            )
        subject.name = cleaned
        db.execute(update(Document).where(
            Document.user_id == current_user.id, Document.subject_id == subject.id
        ).values(subject=cleaned))
    if payload.color is not None:
        subject.color = payload.color.strip() or "#4f46e5"
    if payload.description is not None:
        subject.description = payload.description.strip()
    db.commit()
    db.refresh(subject)
    count = (
        db.scalar(
            select(func.count(Document.id)).where(
                Document.user_id == current_user.id,
                Document.subject_id == subject.id,
            )
        )
        or 0
    )
    return SubjectResponse(
        id=str(subject.id),
        name=subject.name,
        color=subject.color,
        description=subject.description,
        lectureCount=count,
    )


def _transfer_subject(db: Session, source: Subject, target: Subject | None):
    """Keep every linked record, including archived materials and courses."""
    target_id = target.id if target else None
    for model in (Folder, Course, Document):
        changes = {"subject_id": target_id}
        if model is Document:
            changes["subject"] = target.name if target else "General"
        db.execute(update(model).where(
            model.user_id == source.user_id, model.subject_id == source.id
        ).values(**changes))
    # Use a direct delete after reassignment to avoid the ORM's course orphan cascade.
    db.execute(delete(Subject).where(Subject.id == source.id, Subject.user_id == source.user_id))
    db.commit()


@router.post("/subjects/{subject_id}/merge", status_code=status.HTTP_204_NO_CONTENT)
def merge_subjects(
    subject_id: int,
    payload: SubjectMerge,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if subject_id == payload.destination:
        raise HTTPException(422, "Select a different destination subject.")
    pair = {item.id: item for item in db.scalars(
        select(Subject).where(Subject.user_id == current_user.id,
                              Subject.id.in_([subject_id, payload.destination]))
        .order_by(Subject.id).with_for_update()
    )}
    if len(pair) != 2:
        raise HTTPException(404, "Subject unavailable.")
    source, target = pair[subject_id], pair[payload.destination]
    if source.name != payload.source_name or target.name != payload.destination_name:
        raise HTTPException(409, "The subject names changed. Refresh the library before merging.")
    _transfer_subject(db, source, target)
    return Response(status_code=204)


@router.delete("/subjects/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subject = db.scalar(select(Subject).where(
        Subject.id == subject_id, Subject.user_id == current_user.id
    ).with_for_update())
    if subject is None:
        raise HTTPException(404, "Subject unavailable.")
    _transfer_subject(db, subject, None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/courses", response_model=list[CourseResponse])
def list_courses(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    subject_id: int | None = Query(default=None, ge=1),
):
    stmt = select(Course).where(Course.user_id == current_user.id)
    if subject_id is not None:
        stmt = stmt.where(Course.subject_id == subject_id)
    courses = db.scalars(stmt.order_by(Course.title.asc())).all()

    subjects_map = {
        s.id: s.name
        for s in db.scalars(select(Subject).where(Subject.user_id == current_user.id)).all()
    }
    counts = dict(
        db.execute(
            select(Document.course_id, func.count(Document.id))
            .where(Document.user_id == current_user.id, Document.course_id.is_not(None))
            .group_by(Document.course_id)
        ).all()
    )
    return [
        CourseResponse(
            id=str(c.id),
            subjectId=str(c.subject_id) if c.subject_id else None,
            subjectName=subjects_map.get(c.subject_id) if c.subject_id else None,
            code=c.code,
            title=c.title,
            instructor=c.instructor,
            term=c.term,
            lectureCount=counts.get(c.id, 0),
        )
        for c in courses
    ]


@router.post("/courses", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    subject_name = None
    if payload.subject_id is not None:
        subj = _get_owned_or_404(
            Subject, payload.subject_id, current_user.id, db, "Subject"
        )
        subject_name = subj.name

    course = Course(
        user_id=current_user.id,
        subject_id=payload.subject_id,
        code=payload.code.strip(),
        title=payload.title,
        instructor=payload.instructor.strip(),
        term=payload.term.strip(),
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return CourseResponse(
        id=str(course.id),
        subjectId=str(course.subject_id) if course.subject_id else None,
        subjectName=subject_name,
        code=course.code,
        title=course.title,
        instructor=course.instructor,
        term=course.term,
        lectureCount=0,
    )


@router.patch("/courses/{course_id}", response_model=CourseResponse)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    course = _get_owned_or_404(Course, course_id, current_user.id, db, "Course")
    if "subject_id" in payload.model_fields_set:
        if payload.subject_id is not None:
            _get_owned_or_404(Subject, payload.subject_id, current_user.id, db, "Subject")
        course.subject_id = payload.subject_id
    if payload.title is not None:
        course.title = payload.title.strip()
    if payload.code is not None:
        course.code = payload.code.strip()
    if payload.instructor is not None:
        course.instructor = payload.instructor.strip()
    if payload.term is not None:
        course.term = payload.term.strip()
    db.commit()
    db.refresh(course)
    subject_name = None
    if course.subject_id:
        subj = db.get(Subject, course.subject_id)
        subject_name = subj.name if subj else None
    count = (
        db.scalar(
            select(func.count(Document.id)).where(
                Document.user_id == current_user.id,
                Document.course_id == course.id,
            )
        )
        or 0
    )
    return CourseResponse(
        id=str(course.id),
        subjectId=str(course.subject_id) if course.subject_id else None,
        subjectName=subject_name,
        code=course.code,
        title=course.title,
        instructor=course.instructor,
        term=course.term,
        lectureCount=count,
    )


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    course = _get_owned_or_404(Course, course_id, current_user.id, db, "Course")
    db.delete(course)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/folders", response_model=list[FolderResponse])
def list_folders(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    folders = db.scalars(
        select(Folder)
        .where(Folder.user_id == current_user.id)
        .order_by(Folder.name.asc())
    ).all()
    counts = dict(
        db.execute(
            select(Document.folder_id, func.count(Document.id))
            .where(Document.user_id == current_user.id, Document.folder_id.is_not(None))
            .group_by(Document.folder_id)
        ).all()
    )
    return [
        FolderResponse(
            id=str(f.id),
            name=f.name,
            parentId=str(f.parent_id) if f.parent_id else None,
            subjectId=str(f.subject_id) if f.subject_id else None,
            lectureCount=counts.get(f.id, 0),
        )
        for f in folders
    ]


@router.post("/folders", response_model=FolderResponse, status_code=status.HTTP_201_CREATED)
def create_folder(
    payload: FolderCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if payload.parent_id is not None:
        _get_owned_or_404(Folder, payload.parent_id, current_user.id, db, "Parent folder")
    if payload.subject_id is not None:
        _get_owned_or_404(Subject, payload.subject_id, current_user.id, db, "Subject")

    folder = Folder(
        user_id=current_user.id,
        name=payload.name,
        parent_id=payload.parent_id,
        subject_id=payload.subject_id,
    )
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parentId=str(folder.parent_id) if folder.parent_id else None,
        subjectId=str(folder.subject_id) if folder.subject_id else None,
        lectureCount=0,
    )


@router.patch("/folders/{folder_id}", response_model=FolderResponse)
def update_folder(
    folder_id: int,
    payload: FolderUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    # Order simultaneous moves by owner before checking for cycles in the tree.
    db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
    folder = _get_owned_or_404(Folder, folder_id, current_user.id, db, "Folder")
    if "parent_id" in payload.model_fields_set:
        if payload.parent_id is not None:
            if payload.parent_id == folder.id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Folder cannot be its own parent.",
                )
            cursor: Folder | None = _get_owned_or_404(
                Folder, payload.parent_id, current_user.id, db, "Parent folder"
            )
            seen_ids = {folder.id}
            while cursor is not None:
                if cursor.id in seen_ids:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Circular folder hierarchy is not allowed.",
                    )
                seen_ids.add(cursor.id)
                cursor = (
                    db.get(Folder, cursor.parent_id)
                    if cursor.parent_id is not None
                    else None
                )
        folder.parent_id = payload.parent_id
    if "subject_id" in payload.model_fields_set:
        if payload.subject_id is not None:
            _get_owned_or_404(Subject, payload.subject_id, current_user.id, db, "Subject")
        folder.subject_id = payload.subject_id
    if payload.name is not None:
        folder.name = payload.name.strip()
    db.commit()
    db.refresh(folder)
    count = (
        db.scalar(
            select(func.count(Document.id)).where(
                Document.user_id == current_user.id,
                Document.folder_id == folder.id,
            )
        )
        or 0
    )
    return FolderResponse(
        id=str(folder.id),
        name=folder.name,
        parentId=str(folder.parent_id) if folder.parent_id else None,
        subjectId=str(folder.subject_id) if folder.subject_id else None,
        lectureCount=count,
    )


@router.delete("/folders/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(
    folder_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    folder = _get_owned_or_404(Folder, folder_id, current_user.id, db, "Folder")
    # The database cascades folder deletion to children. Only allow empty leaves.
    db.refresh(folder, with_for_update=True)
    if db.scalar(select(Folder.id).where(Folder.parent_id == folder.id).limit(1)) or db.scalar(
        select(Document.id).where(Document.folder_id == folder.id).limit(1)
    ):
        raise HTTPException(409, "Move subfolders and materials, including archived files, before deleting.")
    db.delete(folder)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tags", response_model=list[TagResponse])
def list_tags(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    tags = db.scalars(
        select(Tag).where(Tag.user_id == current_user.id).order_by(Tag.name.asc())
    ).all()
    counts = dict(
        db.execute(
            select(document_tags.c.tag_id, func.count(document_tags.c.document_id))
            .join(Tag, document_tags.c.tag_id == Tag.id)
            .where(Tag.user_id == current_user.id)
            .group_by(document_tags.c.tag_id)
        ).all()
    )
    return [
        TagResponse(
            id=str(t.id),
            name=t.name,
            color=t.color,
            lectureCount=counts.get(t.id, 0),
        )
        for t in tags
    ]


@router.post("/tags", response_model=TagResponse, status_code=status.HTTP_201_CREATED)
def create_tag(
    payload: TagCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if tag_service.key(payload.name) in tag_service.user_tags(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tag already exists.",
        )
    tag = Tag(
        user_id=current_user.id,
        name=tag_service.label(payload.name),
        color=payload.color.strip(),
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return TagResponse(id=str(tag.id), name=tag.name, color=tag.color, lectureCount=0)


@router.delete("/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(
    tag_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    tag = _get_owned_or_404(Tag, tag_id, current_user.id, db, "Tag")
    db.delete(tag)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
