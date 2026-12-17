from datetime import datetime, timezone
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, load_only

from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_study_budget
from app.db.dependencies import get_db
from app.models.document import Document
from app.models.flashcard import Flashcard
from app.models.practice import ReviewReceipt
from app.models.tutor import StudyActivityLog
from app.models.user import User
from app.schemas.document import format_uploaded_at
from app.schemas.study import (
    CardSelection,
    CreateFlashcardRequest,
    FlashcardMastery,
    FlashcardResponse,
    GenerateFlashcardsRequest,
    MergeCardsRequest,
    OrganizeCardsRequest,
    ReviewFlashcardRequest,
    UpdateFlashcardRequest,
)
from app.services.analytics_service import is_flashcard_due
from app.services.gemini_service import generate_custom_flashcards
from app.services.planned_practice import finish_practice
from app.services.spaced_repetition import compute_sm2_schedule

router = APIRouter(
    prefix="/api/v1/flashcards",
    tags=["Flashcards"],
)


def _to_flashcard_response(card: Flashcard, doc: Document) -> FlashcardResponse:
    mastery: FlashcardMastery = (
        card.mastery if card.mastery in {"new", "learning", "mastered"} else "new"
    )
    now = datetime.now(timezone.utc)
    return FlashcardResponse(
        id=str(card.id), updatedAt=format_uploaded_at(card.updated_at),
        deck=card.deck, suspended=card.suspended,
        outdated=card.source_revision is not None and card.source_revision != doc.source_revision,
        lectureId=str(card.document_id),
        lectureTitle=doc.title or doc.filename,
        subject=doc.subject or "General",
        front=card.front,
        back=card.back,
        hint=card.hint,
        topic=getattr(card, "topic", "") or "",
        difficulty=getattr(card, "difficulty", "Medium") or "Medium",
        sourceRef=getattr(card, "source_ref", "") or "",
        isBookmarked=bool(getattr(card, "is_bookmarked", False)),
        isKnown=bool(getattr(card, "is_known", False)),
        mastery=mastery,
        nextReviewLabel=("Due now" if card.next_review_at and is_flashcard_due(card, now)
                         else card.next_review_label or "New card"),
        intervals={rating: compute_sm2_schedule(
            rating, card.ease_factor, card.interval_days, card.repetitions, now
        ).next_review_label for rating in ("again", "hard", "good", "easy")},
        nextReviewAt=(
            format_uploaded_at(card.next_review_at) if card.next_review_at else None
        ),
        isDue=is_flashcard_due(card, now),
        intervalDays=int(card.interval_days or 0),
        repetitions=int(card.repetitions or 0),
        easeFactor=float(card.ease_factor or 2.5),
    )


def _get_owned_lecture_or_404(
    raw_lecture_id: str, user_id: int, db: Session
) -> Document:
    try:
        doc_id = int(raw_lecture_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid lectureId.",
        ) from exc

    doc = db.scalar(
        select(Document).where(
            Document.id == doc_id, Document.is_archived.is_(False),
            Document.user_id == user_id,
        )
    )
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lecture not found.",
        )
    return doc


@router.get("", response_model=list[FlashcardResponse])
def list_flashcards(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    lecture_id: int | None = Query(default=None, ge=1),
    due_only: bool = Query(default=False),
    bookmarked_only: bool = Query(default=False),
    difficulty: str | None = Query(default=None),
    topic: str | None = Query(default=None),
):
    """List flashcards for the user with optional spaced-repetition and tag filters."""
    stmt = (
        select(Flashcard, Document)
        .join(Document, Flashcard.document_id == Document.id)
        .options(load_only(Document.source_revision, Document.id, Document.subject, Document.title, Document.filename))
        .where(Flashcard.user_id == current_user.id, Document.is_archived.is_(False))
    )
    if lecture_id is not None:
        stmt = stmt.where(Flashcard.document_id == lecture_id)
    if bookmarked_only:
        stmt = stmt.where(Flashcard.is_bookmarked.is_(True))
    if difficulty and difficulty.strip():
        stmt = stmt.where(Flashcard.difficulty == difficulty.strip())
    if topic and topic.strip():
        stmt = stmt.where(Flashcard.topic.ilike(f"%{topic.strip()}%"))

    if due_only:
        stmt = stmt.where((Flashcard.next_review_at <= datetime.now(timezone.utc)) |
                          (Flashcard.next_review_at.is_(None) & Flashcard.is_known.is_(False)))
    stmt = stmt.order_by(Flashcard.created_at.desc(), Flashcard.id.desc()).offset(offset).limit(limit)
    rows = db.execute(stmt).all()
    responses = [_to_flashcard_response(card, doc) for card, doc in rows]
    if due_only:
        responses = [item for item in responses if item.is_due]
    return responses


@router.post("", response_model=FlashcardResponse, status_code=status.HTTP_201_CREATED)
def create_flashcard(
    payload: CreateFlashcardRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Create a custom flashcard linked to an owned lecture."""
    doc = _get_owned_lecture_or_404(payload.lecture_id, current_user.id, db)

    card = Flashcard(
        user_id=current_user.id,
        document_id=doc.id,
        source_revision=doc.source_revision, deck=payload.deck.strip() or "General",
        front=payload.front.strip(),
        back=payload.back.strip(),
        hint=payload.hint.strip() if payload.hint else None,
        topic=payload.topic.strip()[:150],
        difficulty=payload.difficulty.strip()[:20] or "Medium",
        source_ref=payload.source_ref.strip()[:255],
        mastery="new",
        next_review_label="New card",
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return _to_flashcard_response(card, doc)


@router.post(
    "/generate",
    response_model=list[FlashcardResponse],
    status_code=status.HTTP_201_CREATED,
)
def generate_flashcards_for_lecture(
    payload: GenerateFlashcardsRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Generate targeted flashcards from an owned lecture and persist them."""
    doc = _get_owned_lecture_or_404(payload.lecture_id, current_user.id, db)
    if doc.status != "ready":
        raise HTTPException(409, "Finish extraction before generating cards.")
    enforce_study_budget(request, current_user.id)
    gemini_client = False if current_user.local_only else getattr(request.app.state, "gemini_client", None)
    generated = generate_custom_flashcards(
        title=doc.title or doc.filename,
        subject=doc.subject or "General",
        extracted_text=doc.extracted_text or doc.summary or "",
        segments=list(doc.segments or []),
        topic=payload.topic.strip(),
        difficulty=payload.difficulty,
        count=payload.count,
        client=gemini_client,
    )

    created_cards: list[Flashcard] = []
    for item in generated:
        card = Flashcard(
            user_id=current_user.id,
            document_id=doc.id,
            source_revision=doc.source_revision, deck=payload.deck.strip() or "General",
            front=item["front"],
            back=item["back"],
            hint=item["hint"],
            topic=item["topic"],
            difficulty=item["difficulty"],
            source_ref=item["source_ref"],
            mastery="new",
            next_review_label="New card",
        )
        db.add(card)
        created_cards.append(card)

    db.commit()
    for card in created_cards:
        db.refresh(card)
    return [_to_flashcard_response(card, doc) for card in created_cards]


@router.patch("/{flashcard_id}", response_model=FlashcardResponse)
def update_flashcard(
    flashcard_id: int,
    payload: UpdateFlashcardRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Update bookmark/known state, content, topic, or difficulty on an owned flashcard."""
    row = db.execute(
        select(Flashcard, Document)
        .join(Document, Flashcard.document_id == Document.id)
        .where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == current_user.id,
        ).with_for_update(of=Flashcard)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flashcard not found.",
        )

    card, doc = row
    if payload.expected_update and payload.expected_update != format_uploaded_at(card.updated_at):
        raise HTTPException(409, "This card changed. Reload before editing it again.")
    if payload.deck is not None:
        card.deck = payload.deck.strip() or "General"
    if payload.suspended is not None:
        card.suspended = payload.suspended
    if payload.front is not None or payload.back is not None:
        card.source_revision = doc.source_revision
    if payload.front is not None:
        card.front = payload.front.strip()
    if payload.back is not None:
        card.back = payload.back.strip()
    if payload.hint is not None:
        card.hint = payload.hint.strip() or None
    if payload.topic is not None:
        card.topic = payload.topic.strip()[:150]
    if payload.difficulty is not None:
        card.difficulty = payload.difficulty.strip()[:20] or "Medium"
    if payload.is_bookmarked is not None:
        card.is_bookmarked = payload.is_bookmarked
    if payload.is_known is not None:
        card.is_known = payload.is_known
        if payload.is_known:
            card.mastery = "mastered"
            card.next_review_label = "Known"
            card.next_review_at = None
        elif not payload.is_known and card.next_review_label == "Known":
            card.mastery = "learning" if card.repetitions else "new"
            card.next_review_label = "Due now" if card.repetitions else "New card"

    db.commit()
    db.refresh(card)
    return _to_flashcard_response(card, doc)


@router.post("/decks/organize", response_model=dict[str, str])
def organize_cards(
    payload: OrganizeCardsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Apply one operation to an explicit selection and return the new card versions."""
    if (payload.action == "move") != (payload.destination is not None):
        raise HTTPException(422, "Supply a destination only when moving cards.")
    cards = _selected_cards(payload, current_user, db)
    updated_at = datetime.now(timezone.utc)
    for card in cards:
        card.updated_at = updated_at
        if payload.destination is not None:
            card.deck = payload.destination
        else:
            card.suspended = payload.action == "suspend"
    db.flush()
    versions = {str(card.id): format_uploaded_at(card.updated_at) for card in cards}
    db.commit()
    return versions


def _selected_cards(payload: CardSelection, current_user: User, db: Session):
    ids = [int(key) for key in payload.versions]
    cards = db.scalars(
        select(Flashcard)
        .join(Document, Document.id == Flashcard.document_id)
        .where(
            Flashcard.id.in_(ids), Flashcard.user_id == current_user.id,
            Document.user_id == current_user.id, Document.is_archived.is_(False),
        )
        .order_by(Flashcard.id)
        .with_for_update(of=Flashcard)
    ).all()
    if len(cards) != len(ids):
        raise HTTPException(404, "One or more cards are unavailable. Reload before retrying.")
    for card in cards:
        if payload.versions[str(card.id)] != format_uploaded_at(card.updated_at):
            raise HTTPException(409, "A selected card changed. Reload and select the cards again.")
    return cards


@router.post("/decks/merge", response_model=FlashcardResponse)
def merge_duplicates(
    payload: MergeCardsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    cards = _selected_cards(payload, current_user, db)
    kept = next((card for card in cards if card.id == payload.keep), None)
    if not kept or len(cards) < 2:
        raise HTTPException(422, "Choose at least two copies and select one to keep.")
    identities = {
        (c.document_id, c.source_revision, c.source_ref, c.front, c.back, c.hint, c.topic, c.difficulty)
        for c in cards
    }
    if len(identities) != 1:
        raise HTTPException(409, "Only identical cards from the same lecture and source revision can merge.")
    others = [card.id for card in cards if card.id != kept.id]
    # Preserve event identity and all ratings. Only the chosen schedule advances in future.
    db.execute(update(ReviewReceipt).where(
        ReviewReceipt.user_id == current_user.id, ReviewReceipt.card_id.in_(others)
    ).values(original_card_id=func.coalesce(ReviewReceipt.original_card_id, ReviewReceipt.card_id),
             card_id=kept.id))
    kept.is_bookmarked = any(card.is_bookmarked for card in cards)
    kept.updated_at = datetime.now(timezone.utc)
    for card in cards:
        if card.id != kept.id:
            db.delete(card)
    db.commit()
    return _to_flashcard_response(kept, kept.document)


@router.get("/reviews/history")
def review_history(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    before: int | None = Query(default=None, gt=0),
    limit: int = Query(default=30, ge=1, le=100),
):
    stmt = (
        select(ReviewReceipt, Flashcard.front, Document.title, Document.filename)
        .join(Flashcard, Flashcard.id == ReviewReceipt.card_id)
        .join(Document, Document.id == Flashcard.document_id)
        .where(ReviewReceipt.user_id == current_user.id, Flashcard.user_id == current_user.id,
               Document.user_id == current_user.id, Document.is_archived.is_(False))
    )
    if before:
        stmt = stmt.where(ReviewReceipt.id < before)
    rows = db.execute(stmt.order_by(ReviewReceipt.id.desc()).limit(limit + 1)).all()
    return {
        "items": [{
            "id": r.id, "cardId": str(r.card_id), "front": front, "lecture": title or filename,
            "rating": r.rating, "reviewedAt": format_uploaded_at(r.reviewed_at or r.created_at),
            "intervalDays": r.interval_days, "merged": r.original_card_id not in (None, r.card_id),
        } for r, front, title, filename in rows[:limit]],
        "before": rows[limit - 1][0].id if len(rows) > limit else None,
    }


@router.post("/{flashcard_id}/review", response_model=FlashcardResponse)
def review_flashcard(
    flashcard_id: int,
    payload: ReviewFlashcardRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Apply SM-2 spaced-repetition update for a flashcard review rating."""
    if payload.event_id:
        # Serialize duplicate deliveries, including reuse of an event ID on a different card.
        db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
        receipt = db.scalar(select(ReviewReceipt).where(
            ReviewReceipt.user_id == current_user.id, ReviewReceipt.event_id == payload.event_id))
        if receipt:
            if flashcard_id not in (receipt.card_id, receipt.original_card_id) or (
                receipt.rating and receipt.rating != payload.rating
            ):
                raise HTTPException(409, "That review ID was used for a different rating or card.")
            saved = db.scalar(select(Flashcard).where(
                Flashcard.user_id == current_user.id, Flashcard.id == receipt.card_id))
            if not saved or saved.document.is_archived:
                raise HTTPException(404, "Card unavailable.")
            return _to_flashcard_response(saved, saved.document)
    row = db.execute(
        select(Flashcard, Document)
        .join(Document, Flashcard.document_id == Document.id)
        .where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == current_user.id,
        ).with_for_update(of=Flashcard)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flashcard not found.",
        )

    card, doc = row
    if doc.is_archived or (card.suspended and not payload.history_only):
        raise HTTPException(409, "Resume this card before reviewing it.")
    now = datetime.now(timezone.utc)
    reviewed = min(payload.reviewed_at or now, now)
    receipt = ReviewReceipt(
        event_id=payload.event_id or uuid4().hex, user_id=current_user.id, card_id=card.id,
        original_card_id=card.id, reviewed_at=reviewed, rating=payload.rating,
    )
    if payload.history_only:
        if not payload.event_id:
            raise HTTPException(422, "A saved review requires an event ID.")
        db.add(receipt)
        db.commit()
        return _to_flashcard_response(card, doc)
    version = format_uploaded_at(card.updated_at)
    if payload.previous_event:
        prior = db.scalar(select(ReviewReceipt).where(
            ReviewReceipt.user_id == current_user.id, ReviewReceipt.card_id == card.id,
            ReviewReceipt.event_id == payload.previous_event))
        if not prior or prior.applied_version != version:
            raise HTTPException(409, "An earlier rating needs to sync or this card changed elsewhere.")
    elif payload.expected_update and payload.expected_update != version:
        raise HTTPException(409, "This card changed. Review the current version before syncing.")
    schedule = compute_sm2_schedule(
        rating=payload.rating,
        current_ease_factor=card.ease_factor,
        current_interval_days=card.interval_days,
        current_repetitions=card.repetitions,
        now=reviewed,
    )

    card.mastery = schedule.mastery
    card.ease_factor = schedule.ease_factor
    card.interval_days = schedule.interval_days
    card.repetitions = schedule.repetitions
    card.next_review_at = schedule.next_review_at
    card.next_review_label = schedule.next_review_label
    card.updated_at = now
    receipt.applied_version = format_uploaded_at(now)
    receipt.interval_days = schedule.interval_days
    db.add(receipt)
    finish_practice(db, payload.task_id, current_user.id, doc.id, "flashcards")
    card.is_known = payload.rating in {"good", "easy"}

    db.add(
        StudyActivityLog(
            user_id=current_user.id,
            document_id=doc.id,
            activity_type="flashcard_review",
            duration_seconds=0,
            cards_count=1,
        )
    )
    db.commit()
    db.refresh(card)
    return _to_flashcard_response(card, doc)


@router.delete("/{flashcard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_flashcard(
    flashcard_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    """Delete a flashcard owned by the authenticated user."""
    card = db.scalar(
        select(Flashcard).where(
            Flashcard.id == flashcard_id,
            Flashcard.user_id == current_user.id,
        )
    )
    if card is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Flashcard not found.",
        )
    db.delete(card)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
