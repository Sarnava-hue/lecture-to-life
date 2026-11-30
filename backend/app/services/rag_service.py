import logging
import re
from typing import Any, Literal

from sqlalchemy import select, text
from sqlalchemy.orm import Session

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


def _tokenize(text_value: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{3,}", text_value.lower())
        if token not in _STOPWORDS
    }


def _bigrams(tokens: list[str]) -> set[str]:
    return {f"{tokens[i]} {tokens[i + 1]}" for i in range(len(tokens) - 1)}


def pgvector_extension_enabled(db: Session) -> bool:
    """Return True when connected PostgreSQL database has the vector extension active."""
    bind = db.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        return False
    try:
        installed = db.execute(
            text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        if installed:
            return True
        available = db.execute(
            text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
        ).scalar()
        if available:
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.flush()
            return True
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
        rows = db.execute(
            text(
                """
                SELECT id, 1.0 - (CAST(embedding::text AS vector) <=> CAST(:qvec AS vector)) AS sim
                FROM lecture_chunks
                WHERE user_id = :user_id
                  AND embedding IS NOT NULL
                  AND (:doc_id IS NULL OR document_id = :doc_id)
                ORDER BY CAST(embedding::text AS vector) <=> CAST(:qvec AS vector)
                LIMIT :lim
                """
            ),
            {
                "qvec": vec_literal,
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
        .where(LectureChunk.user_id == user_id)
    )
    if document_id is not None:
        stmt = stmt.where(LectureChunk.document_id == document_id)

    rows = db.execute(stmt).all()
    if not rows:
        return []

    query_tokens = _tokenize(question)
    ordered_query_words = [
        t for t in re.findall(r"[a-z0-9]{3,}", question.lower()) if t not in _STOPWORDS
    ]
    query_bigrams = _bigrams(ordered_query_words)

    has_embeddings = any(chunk.embedding for chunk, _ in rows)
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
        elif query_embedding and chunk.embedding:
            semantic = max(0.0, cosine_similarity(query_embedding, chunk.embedding))
        else:
            semantic = 0.0

        if query_embedding:
            score = 0.62 * semantic + 0.28 * overlap + 0.10 * phrase_bonus
        else:
            score = 0.80 * overlap + 0.20 * phrase_bonus

        scored.append((score, semantic, overlap, chunk, lecture_title))

    scored.sort(key=lambda item: (item[0], -item[3].chunk_index), reverse=True)
    selected = scored[:top_k]

    # When querying specifically with substantive keywords and nothing overlaps either lexically or
    # semantically, return [] so lecture-mode tutor honestly states the material doesn't cover it.
    if query_tokens and selected:
        top_score, top_sem, top_lex, _c, _t = selected[0]
        if top_lex == 0.0 and top_sem <= 0.15 and top_score < 0.08:
            return []

    return [
        {
            "chunkId": chunk.id,
            "lectureId": str(chunk.document_id),
            "lectureTitle": lecture_title or "Lecture",
            "reference": chunk.reference or chunk.label or f"Chunk {chunk.chunk_index + 1}",
            "text": chunk.text,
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
) -> tuple[str, list[dict[str, str]]]:
    """Retrieve grounded lecture chunks and synthesize a cited tutor answer."""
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
    for chunk in chunks:
        key = (chunk["lectureId"], chunk["reference"])
        if key not in seen_citations:
            seen_citations.add(key)
            citations.append(
                {
                    "lectureId": chunk["lectureId"],
                    "lectureTitle": chunk["lectureTitle"],
                    "reference": chunk["reference"],
                }
            )

    return answer, citations
