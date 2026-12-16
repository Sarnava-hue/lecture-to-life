import logging
import re
import unicodedata
from collections import Counter
from contextlib import nullcontext
from typing import Any, Literal

from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.lecture_chunk import LectureChunk
from app.services.gemini_service import (
    answer_grounded_question,
    cosine_similarity,
    embed_texts,
)

logger = logging.getLogger(__name__)

_STOPWORDS = frozenset(
    {
        "the", "how", "why", "can", "for", "and", "are", "was", "did", "you", "its", "our", "his", "has", "had", "will", "please", "lecture", "material", "overview", "summary", "tell", "give", "main", "points", "key", "ideas", "concepts", "topic", "more", "detail", "it", "is", "of", "in", "to", "me", "my", "on", "an", "as", "by", "or", "do",
        "what",
        "when",
        "where",
        "which",
        "while",
        "with",
        "from",
        "that",
        "this",
        "these",
        "those",
        "about",
        "into",
        "your",
        "have",
        "does",
        "explain",
        "compare",
        "summarize",
        "between",
    }
)


def _words(value: str) -> list[str]:
    # Keep vowel signs and other combining marks attached to letters.
    normalized = "".join(
        char if char.isalnum() or unicodedata.category(char).startswith("M") else " "
        for char in value.lower()
    )
    return [word for word in normalized.split() if (len(word) >= 2 or word in "πθαβγλμωσδ") and word not in _STOPWORDS]


def _tokenize(text_value: str) -> set[str]:
    return set(_words(text_value))


def _passage(value: str, terms: list[str]) -> str:
    """Keep the quoted evidence in view even near the end of a long chunk."""
    if len(value) <= 240 or not terms:
        return value
    matches = list(re.finditer("|".join(map(re.escape, terms)), value, re.I))
    if not matches:
        return value
    offsets = [max(0, min(match.start() - 55, len(value) - 240)) for match in matches[:100]]
    def coverage(start: int) -> int:
        return len(set(_words(value[start:start + 240])).intersection(terms))
    return value[max(offsets, key=coverage):]


def _bigrams(tokens: list[str]) -> set[str]:
    return {f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)}


def pgvector_extension_enabled(db: Session) -> bool:
    """Return True when connected PostgreSQL database has the vector extension active."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return False
    try:
        with db.begin_nested():
            return bool(db.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar())
    except Exception as exc:
        logger.debug("pgvector availability check skipped: %s", exc)
    return False


def _query_pgvector_similarities(
    db: Session,
    user_id: int,
    query_embedding: list[float],
    document_id: int | None,
    limit: int,
) -> dict[int, float]:
    """Use pgvector cosine distance (<=>) when running against a pgvector PostgreSQL DB."""
    if not query_embedding or not pgvector_extension_enabled(db):
        return {}
    vec_literal = "[" + ",".join(f"{float(v):.8f}" for v in query_embedding) + "]"
    try:
        with db.begin_nested() if isinstance(db, Session) else nullcontext():
            rows = db.execute(
                text(
                    """
                    SELECT c.id, 1.0 - (CAST(c.embedding::text AS vector) <=> CAST(:qvec AS vector)) AS sim
                    FROM lecture_chunks c JOIN documents d ON d.id = c.document_id
                    WHERE c.user_id = :user_id AND d.user_id = :user_id
                      AND d.status = 'ready' AND NOT d.is_archived
                      AND c.embedding_model = :model
                      AND CASE WHEN jsonb_typeof(c.embedding::jsonb) = 'array'
                               THEN jsonb_array_length(c.embedding::jsonb) ELSE 0 END = :dimensions
                      AND (:doc_id IS NULL OR c.document_id = :doc_id)
                    ORDER BY CAST(c.embedding::text AS vector) <=> CAST(:qvec AS vector)
                    LIMIT :lim
                    """
                ),
                {
                    "qvec": vec_literal,
                    "dimensions": len(query_embedding),
                    "model": settings.GEMINI_EMBEDDING_MODEL,
                    "user_id": user_id,
                    "doc_id": document_id,
                    "lim": limit,
                },
            ).all()
        return {int(row[0]): max(0.0, float(row[1])) for row in rows if row[1] is not None}
    except Exception as exc:
        logger.debug("pgvector SQL query fell back to Python cosine: %s", exc)
        return {}


def retrieve_relevant_chunks(
    db: Session,
    user_id: int,
    question: str,
    document_id: int | None = None,
    top_k: int = 5,
    gemini_client: Any = None,
) -> list[dict[str, Any]]:
    """Rank user-owned lecture chunks with hybrid vector (pgvector/Python) + lexical reranking."""
    stmt = (
        select(LectureChunk, Document.title)
        .join(Document, LectureChunk.document_id == Document.id)
        .where(LectureChunk.user_id == user_id, Document.user_id == user_id,
               Document.status == "ready", Document.is_archived.is_(False))
    )
    if document_id is not None:
        stmt = stmt.where(LectureChunk.document_id == document_id)

    query_tokens = _tokenize(question)
    ordered_query_words = _words(question)
    query_bigrams = _bigrams(ordered_query_words)

    overview = bool(re.search(r"overview|summari[sz]e|summary|main points|key (?:ideas|concepts)", question, re.I))
    if overview:
        query_tokens -= {"summarize", "summarise", "course", "lectures", "give", "explain"}
        overview = not query_tokens
    if not query_tokens and not overview:
        return []
    # Bound the result set before transferring text and embeddings.
    terms = sorted(query_tokens, key=lambda t: (-len(t), t))[:12]
    weight = sum((case((LectureChunk.text.ilike(f"%{word}%"), 1), else_=0)
                  for word in terms), case((LectureChunk.id < 0, 1), else_=0))
    if overview:
        # Sample evenly across the ordered library. Fetch only the selected full rows.
        ranked = stmt.with_only_columns(
            LectureChunk.id,
            func.ntile(min(64, max(1, top_k))).over(order_by=(
                LectureChunk.document_id, LectureChunk.chunk_index, LectureChunk.id
            )).label("bucket"),
        ).subquery()
        picks = select(case((ranked.c.bucket == min(64, max(1, top_k)), func.max(ranked.c.id)),
                            else_=func.min(ranked.c.id))).group_by(ranked.c.bucket)
        rows = db.execute(stmt.where(LectureChunk.id.in_(picks)).order_by(LectureChunk.id)).all()
    else:
        rows = db.execute(stmt.order_by(weight.desc(), LectureChunk.chunk_index, LectureChunk.id).limit(64)).all()
    has_embeddings = not overview and any(chunk.embedding for chunk, _ in rows)
    if not overview and rows and not has_embeddings and gemini_client is not False:
        has_embeddings = bool(db.scalar(stmt.with_only_columns(LectureChunk.id).where(
            LectureChunk.embedding_model == settings.GEMINI_EMBEDDING_MODEL).limit(1)))
    query_embedding: list[float] | None = None
    pgvec_sims: dict[int, float] = {}
    if has_embeddings:
        query_embedding = embed_texts([question], client=gemini_client)[0]
        if query_embedding:
            pgvec_sims = _query_pgvector_similarities(
                db=db,
                user_id=user_id,
                query_embedding=query_embedding,
                document_id=document_id,
                limit=max(top_k * 4, 20),
            )

    if pgvec_sims:
        missing = pgvec_sims.keys() - {c.id for c, _ in rows}
        if missing:
            rows.extend(db.execute(stmt.where(LectureChunk.id.in_(missing))).all())
    scored: list[tuple[float, float, float, LectureChunk, str]] = []
    for chunk, lecture_title in rows:
        combined_text = f"{chunk.label} {chunk.reference} {chunk.text}"
        chunk_tokens = _tokenize(combined_text)
        if query_tokens and chunk_tokens:
            overlap = len(query_tokens & chunk_tokens) / len(query_tokens)
        else:
            overlap = 0.0

        phrase_bonus = 0.0
        if query_bigrams:
            lowered = combined_text.lower()
            matched_bigrams = sum(1 for bg in query_bigrams if bg in lowered)
            phrase_bonus = matched_bigrams / len(query_bigrams)
        elif question.strip() and question.strip().lower() in combined_text.lower():
            phrase_bonus = 1.0

        if chunk.id in pgvec_sims:
            semantic = pgvec_sims[chunk.id]
        elif query_embedding and chunk.embedding and chunk.embedding_model in (None, settings.GEMINI_EMBEDDING_MODEL):
            semantic = max(0.0, cosine_similarity(query_embedding, chunk.embedding))
        else:
            semantic = 0.0

        if query_embedding:
            score = 0.62 * semantic + 0.28 * overlap + 0.10 * phrase_bonus
        else:
            score = 0.80 * overlap + 0.20 * phrase_bonus

        if not overview and overlap == 0 and semantic < 0.65:
            continue
        scored.append((score, semantic, overlap, chunk, lecture_title))

    scored.sort(key=lambda item: (item[0], -item[3].chunk_index), reverse=True)
    selected = scored[:top_k]

    # When querying specifically with substantive keywords and nothing overlaps either lexically or
    # semantically, return [] so lecture-mode tutor honestly states the material doesn't cover it.
    if query_tokens and selected and not overview:
        top_score, top_sem, top_lex, _c, _t = selected[0]
        if top_lex == 0.0 and top_sem <= 0.15 and top_score < 0.08:
            return []

    return [
        {
            "chunkId": chunk.id,
            "segmentId": chunk.segment_id,
            "lectureId": str(chunk.document_id),
            "lectureTitle": lecture_title or "Lecture",
            "reference": chunk.reference or chunk.label or f"Chunk {chunk.chunk_index + 1}",
            "text": _passage(chunk.text, terms),
            "score": round(score, 4),
        }
        for score, _sem, _lex, chunk, lecture_title in selected
    ]


def ask_tutor_with_rag(
    db: Session,
    user_id: int,
    question: str,
    document_id: int | None = None,
    explanation_level: str = "Intermediate",
    mode: Literal["lecture", "general"] = "lecture",
    response_style: str = "explanation",
    gemini_client: Any = None,
    previous_question: str = "",
) -> tuple[str, list[dict[str, str]]]:
    """Retrieve grounded lecture chunks and synthesize a cited tutor answer."""
    followup = previous_question and (not _tokenize(question) or re.search(
        r"\b(it|that|those|this|them|again|example|why|simpler|more)\b", question, re.I))
    if followup:
        question = f"Previous question: {previous_question[:500]}\nFollow-up: {question}"
    chunks = retrieve_relevant_chunks(
        db=db,
        user_id=user_id,
        question=question,
        document_id=document_id,
        top_k=5,
        gemini_client=gemini_client,
    )
    answer = answer_grounded_question(
        question=question,
        context_chunks=chunks,
        explanation_level=explanation_level,
        mode=mode,
        response_style=response_style,
        client=gemini_client,
    )

    seen_citations: set[tuple[str, str]] = set()
    citations: list[dict[str, str]] = []
    numbers = {int(n) for n in re.findall(r"\[Source (\d{1,3})\b", answer, re.I)}
    references = Counter(c["reference"].casefold() for c in chunks)
    for number, chunk in enumerate(chunks, start=1):
        ref = chunk["reference"]
        if numbers:
            if number not in numbers:
                continue
        elif (references[ref.casefold()] != 1
              or not re.search(rf"(?<!\w){re.escape(ref)}(?!\w)", answer, re.I)):
            continue
        key = (chunk["lectureId"], chunk["reference"])
        if key not in seen_citations:
            seen_citations.add(key)
            citations.append(
                {
                    "lectureId": chunk["lectureId"],
                    "lectureTitle": chunk["lectureTitle"],
                    "reference": chunk["reference"],
                    "quote": chunk["text"][:240],
                    "segmentId": chunk["segmentId"],
                }
            )

    return answer, citations
