import io
import zipfile
from types import SimpleNamespace

import docx
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.services import rag_service


def _upload_structured_lecture(client: TestClient, auth_headers: dict[str, str]) -> str:
    content = (
        b"Gradient Descent is defined as a first-order iterative optimization algorithm for finding local minima.\n\n"
        b"Loss = (y - yhat)^2 defines the mean squared error objective in linear regression.\n\n"
        b"Adam vs SGD highlights an important optimization tradeoff. "
        b"For example, Adam adapts per-parameter learning rates smoothly, giving the advantage of fast initial convergence.\n\n"
        b"Cosine annealing schedules learning rate decay toward zero across epochs."
    )
    res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("optimization_notes.txt", content, "text/plain")},
        data={
            "title": "Optimization Methods",
            "subject": "Machine Learning",
            "targets": '["summary","flashcards","quiz"]',
        },
    )
    assert res.status_code == 201
    return res.json()["lecture_id"]


def test_multimode_summarize_and_study_notes_crud_and_exports(
    client: TestClient,
    auth_headers: dict[str, str],
    second_user_headers: dict[str, str],
) -> None:
    lecture_id = _upload_structured_lecture(client, auth_headers)

    # Initial upload seeds a structured StudyNote automatically.
    notes_res = client.get("/api/v1/notes", headers=auth_headers)
    assert notes_res.status_code == 200
    notes = notes_res.json()
    assert len(notes) == 1
    seeded_note = notes[0]
    assert seeded_note["lectureId"] == lecture_id
    assert len(seeded_note["definitions"]) >= 1
    assert len(seeded_note["formulas"]) >= 1
    assert len(seeded_note["examples"]) >= 1
    assert len(seeded_note["comparisons"]) >= 1
    assert len(seeded_note["advantagesDisadvantages"]) >= 1
    assert len(seeded_note["examPoints"]) >= 1

    # Generate multiple summary variants via /lectures/{id}/summarize.
    for mode in ("quick", "exam", "revision", "topic", "chapter"):
        sum_res = client.post(
            f"/api/v1/lectures/{lecture_id}/summarize",
            headers=auth_headers,
            json={"mode": mode, "explanationLevel": "University"},
        )
        assert sum_res.status_code == 200
        body = sum_res.json()
        assert body["mode"] == mode
        assert body["explanationLevel"] == "University"
        assert body["summary"]

    detail_res = client.get(f"/api/v1/lectures/{lecture_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    variants = detail_res.json()["summaryVariants"]
    assert "quick:University" in variants
    assert "exam:University" in variants

    # Generate an exam-oriented standalone note.
    gen_res = client.post(
        "/api/v1/notes/generate",
        headers=auth_headers,
        json={
            "lectureId": lecture_id,
            "summaryMode": "exam",
            "explanationLevel": "University",
            "title": "Optimization Exam Cheat Sheet",
        },
    )
    assert gen_res.status_code == 201
    custom_note = gen_res.json()
    note_id = custom_note["id"]
    assert custom_note["summaryMode"] == "exam"

    # Edit summary, custom markdown, highlights, and annotations.
    patch_res = client.patch(
        f"/api/v1/notes/{note_id}",
        headers=auth_headers,
        json={
            "title": "Final Exam Optimization Sheet",
            "customMarkdown": "Remember to verify convexity assumptions before solving.",
            "highlights": [
                {
                    "id": "hl-1",
                    "text": "Cosine annealing schedules learning rate decay",
                    "color": "amber",
                    "section": "Section 4",
                    "note": "Asked on midterm",
                }
            ],
            "annotations": [
                {
                    "id": "ann-1",
                    "target": "Loss formula",
                    "content": "Derivative equals -2(y - yhat).",
                    "createdAt": "2026-11-30T10:00:00Z",
                }
            ],
        },
    )
    assert patch_res.status_code == 200
    patched = patch_res.json()
    assert patched["title"] == "Final Exam Optimization Sheet"
    assert "convexity assumptions" in patched["customMarkdown"]
    assert len(patched["highlights"]) == 1
    assert len(patched["annotations"]) == 1

    # Search filter finds matching notes.
    search_hit = client.get(
        "/api/v1/notes", headers=auth_headers, params={"q": "convexity"}
    )
    assert search_hit.status_code == 200
    assert [n["id"] for n in search_hit.json()] == [note_id]

    search_miss = client.get(
        "/api/v1/notes", headers=auth_headers, params={"q": "photosynthesis"}
    )
    assert search_miss.status_code == 200
    assert search_miss.json() == []

    # Export real PDF and verify parseable content via PyMuPDF.
    pdf_res = client.get(
        f"/api/v1/notes/{note_id}/export",
        headers=auth_headers,
        params={"format": "pdf"},
    )
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content.startswith(b"%PDF")
    with pymupdf.open(stream=pdf_res.content, filetype="pdf") as pdf_doc:
        pdf_text = "\n".join(page.get_text("text") for page in pdf_doc)
    assert "Final Exam Optimization Sheet" in pdf_text
    assert "convexity assumptions" in pdf_text

    # Export real DOCX and verify parseable content via python-docx.
    docx_res = client.get(
        f"/api/v1/notes/{note_id}/export",
        headers=auth_headers,
        params={"format": "docx"},
    )
    assert docx_res.status_code == 200
    assert zipfile.is_zipfile(io.BytesIO(docx_res.content))
    exported_doc = docx.Document(io.BytesIO(docx_res.content))
    doc_text = "\n".join(p.text for p in exported_doc.paragraphs)
    assert "Final Exam Optimization Sheet" in doc_text
    assert "Cosine annealing schedules learning rate decay" in doc_text

    # Invalid export format is rejected.
    bad_fmt = client.get(
        f"/api/v1/notes/{note_id}/export",
        headers=auth_headers,
        params={"format": "html"},
    )
    assert bad_fmt.status_code == 400

    # User 2 cannot inspect, modify, export, or delete User 1's note.
    assert (
        client.get(f"/api/v1/notes/{note_id}", headers=second_user_headers).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/notes/{note_id}",
            headers=second_user_headers,
            json={"title": "Hijacked"},
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/notes/{note_id}/export",
            headers=second_user_headers,
            params={"format": "pdf"},
        ).status_code
        == 404
    )
    assert (
        client.delete(f"/api/v1/notes/{note_id}", headers=second_user_headers).status_code
        == 404
    )

    # Owner deletes the custom note cleanly.
    assert client.delete(f"/api/v1/notes/{note_id}", headers=auth_headers).status_code == 204
    assert client.get(f"/api/v1/notes/{note_id}", headers=auth_headers).status_code == 404


def test_rag_tutor_lecture_vs_general_mode_and_hybrid_reranking(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lecture_id = _upload_structured_lecture(client, auth_headers)

    # Out-of-scope question in Lecture Mode states uploaded notes don't cover it.
    unmatched = client.post(
        "/api/v1/tutor/ask",
        headers=auth_headers,
        json={
            "question": "Explain hydrothermal vents in Mariana Trench.",
            "lectureId": lecture_id,
            "mode": "lecture",
            "responseStyle": "explanation",
        },
    )
    assert unmatched.status_code == 200
    assert "do not appear to cover" in unmatched.json()["answer"].lower()
    assert unmatched.json()["citations"] == []

    # General mode handles broader questions and clearly labels sections.
    general_res = client.post(
        "/api/v1/tutor/ask",
        headers=auth_headers,
        json={
            "question": "How does cosine annealing relate to learning rate warmup?",
            "lectureId": lecture_id,
            "mode": "general",
            "responseStyle": "step_by_step",
        },
    )
    assert general_res.status_code == 200
    gen_body = general_res.json()
    assert gen_body["mode"] == "general"
    assert gen_body["responseStyle"] == "step_by_step"
    assert "[General Knowledge Context" in gen_body["answer"]
    assert len(gen_body["citations"]) >= 1

    # Persisted tutor history preserves mode & responseStyle.
    hist_res = client.get(
        "/api/v1/tutor/history",
        headers=auth_headers,
        params={"lecture_id": lecture_id},
    )
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist[-1]["mode"] == "general"
    assert hist[-1]["responseStyle"] == "step_by_step"

    # Verify pgvector distance SQL helper formats vector literals cleanly when Postgres vector ext is active.
    executed_sql: list[tuple[str, dict]] = []

    class _FakePostgresSession:
        def get_bind(self):
            return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

        def execute(self, stmt, params=None):
            executed_sql.append((str(stmt), dict(params or {})))
            return SimpleNamespace(
                scalar=lambda: 1,
                all=lambda: [(12, 0.9125)],
            )

    monkeypatch.setattr(rag_service, "pgvector_extension_enabled", lambda _db: True)
    sims = rag_service._query_pgvector_similarities(
        db=_FakePostgresSession(),  # type: ignore[arg-type]
        user_id=7,
        query_embedding=[0.5, 0.25],
        document_id=3,
        limit=10,
    )
    assert sims == {12: 0.9125}
    assert executed_sql
    assert "<=>" in executed_sql[0][0]
    assert executed_sql[0][1]["qvec"] == "[0.50000000,0.25000000]"
