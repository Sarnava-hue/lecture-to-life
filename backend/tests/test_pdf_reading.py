"""Exercise scanned, mixed and longer PDFs without network or model dependencies."""

from io import BytesIO

import httpx
import pymupdf
from PIL import Image

from app.core.config import settings
from app.services import extraction_service as extract
from app.services import pdf_reading
from app.services.gemini_service import SUMMARY_VERSION
from app.services.pdf_reading import PageReading


def upload(client, auth_headers, pages):
    with pymupdf.open() as doc:
        for text in pages:
            page = doc.new_page(width=390, height=220)
            if text:
                page.insert_text((10, 24), text)
            else:
                page.draw_rect(pymupdf.Rect(10, 10, 250, 190))
        body = doc.tobytes()
    result = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("course.pdf", body, "application/pdf")},
    )
    assert result.is_success
    path = "/api/v1/lectures/" + result.json()["lecture_id"]
    return path, client.get(path, headers=auth_headers).json()


def test_low_confidence_text_never_becomes_study_material(client, auth_headers, monkeypatch):
    monkeypatch.setattr(extract.shutil, "which", lambda _: "tesseract")
    monkeypatch.setattr(
        extract.pytesseract,
        "image_to_data",
        lambda *a, **kw: {
            "text": ["StRangH", "qppwo", "garbled"],
            "conf": [4, 18, 12],
            "line_num": [1] * 3,
            "block_num": [1] * 3,
            "par_num": [1] * 3,
        },
    )
    _, doc = upload(client, auth_headers, [None, None])
    assert doc["status"] == "failed"
    assert "reliably" in doc["errorMessage"]
    assert not doc["summary"] and not doc["segments"]
    assert doc["latestJob"]["attempts"] == 1
    for collection in ("flashcards", "notes", "quizzes"):
        assert client.get("/api/v1/" + collection, headers=auth_headers).json() == []


def test_page_numbers_and_digests_survive_cache_publication_and_regeneration(
    client, auth_headers, monkeypatch
):
    reading = PageReading(
        text="The root is the only tree node with no parent. Leaves have no children.",
        heading="Tree vocabulary",
        summary="A root has no parent and leaves have no children.",
    )
    reads = iter([reading, None])
    monkeypatch.setattr(extract, "read_scan", lambda _, **kwargs: next(reads))
    monkeypatch.setattr(extract, "_run_ocr_on_bytes", lambda *args, **kwargs: "")
    pages = [f"Trees are used to represent hierarchies in example {i}." for i in range(1, 20)]
    pages[1] = pages[9] = None
    path, doc = upload(client, auth_headers, pages)
    assert doc["status"] == "ready" and len(doc["segments"]) == 19
    assert doc["segments"][1]["text"] == reading.text
    assert doc["latestJob"]["details"]["unreadablePages"] == ["Page 10"]
    initial = doc["summaryVariants"]["detailed"]
    assert initial["generationVersion"] == SUMMARY_VERSION
    sections = initial["sections"]
    assert [item["sourceRef"] for item in sections] == [f"Page {n}" for n in range(1, 20)]
    assert sections[1]["content"] == reading.summary
    assert sections[9]["heading"] == "Check original page"
    assert "19." in sections[-1]["content"]
    for regenerate in (False, True):
        result = client.post(
            path + "/summarize",
            headers=auth_headers,
            json={"mode": "detailed", "regenerate": regenerate},
        )
        assert result.is_success and result.json()["sections"] == sections


def test_bad_text_layer_triggers_reread_and_local_only_blocks_cloud(tmp_path, monkeypatch):
    source = tmp_path / "broken.pdf"
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 40), "(cid:12) (cid:14) (cid:19) (cid:42)")
        doc.save(source)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-disabled")
    monkeypatch.setattr(extract.shutil, "which", lambda _: None)
    monkeypatch.setattr(
        "app.services.gemini_service.ocr_image_bytes_with_gemini",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("cloud call")),
    )
    text, segments, _ = extract.extract_lecture_content(source, "pdf", 33, gemini_client=False)
    assert text == "" and not segments[0]["text"]


def test_unrelated_local_summary_cannot_replace_page_text():
    assert not pdf_reading.grounded("Cities and motorways.", "Binary trees contain nodes.")
    assert not pdf_reading.unreliable("জল বাষ্পে পরিণত হয়।")
    assert not pdf_reading.unreliable("E = mc²\nπr²\n二叉树的根节点没有父节点。")
    assert pdf_reading.unreliable("wrong mapping " * 15)
    assert pdf_reading.unreliable("No readable text found.")
    assert pdf_reading.unreliable("\ufffd" * 10)


def test_blank_sheet_never_reaches_a_generative_reader(tmp_path, monkeypatch):
    path = tmp_path / "blank.pdf"
    with pymupdf.open() as doc:
        doc.new_page()
        doc.save(path)

    def unexpected(*args, **kwargs):
        raise AssertionError("A blank page reached a vision model")

    monkeypatch.setattr(extract, "read_scan", unexpected)
    text, segments, _ = extract.extract_lecture_content(path, "pdf", 22)
    assert not text and not segments[0]["text"]


def test_local_model_is_opt_in_and_ignores_incomplete_output(monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (16, 16), "white").save(buf, "PNG")
    calls = []
    result = PageReading(
        text="A root node has no parent.", heading="Roots", summary="The root has no parent."
    ).model_dump_json()

    def respond(self, url, json):
        calls.append((url, json))
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "done_reason": "length" if len(calls) == 1 else "stop",
                "message": {"content": result},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", respond)
    monkeypatch.setattr(settings, "LOCAL_PDF_VISION", False)
    assert pdf_reading.read_scan(buf.getvalue()) is None and not calls
    monkeypatch.setattr(settings, "LOCAL_PDF_VISION", True)
    monkeypatch.setattr(settings, "OLLAMA_ON_DOCKER_HOST", True)
    assert pdf_reading.read_scan(buf.getvalue()) is None
    assert pdf_reading.read_scan(buf.getvalue()).heading == "Roots"
    assert calls[1][0] == "http://host.docker.internal:11434/api/chat"
    assert calls[1][1]["model"] == "qwen3-vl:4b-instruct"
    assert len(calls[1][1]["messages"][0]["images"]) == 1


def test_summary_without_transcription_requires_a_second_read(monkeypatch):
    sizes = []

    def read(prompt, schema, image, *, resolution=1120):
        sizes.append(resolution)
        if len(sizes) == 1:
            return schema(text="", heading="Unknown", summary="Unsupported claims.")
        return schema(
            text="x squared equals x times x.",
            heading="Powers",
            summary="Squaring multiplies x by itself.",
        )

    monkeypatch.setattr(pdf_reading, "_ask_local", read)
    result = pdf_reading.read_scan(b"test")
    assert sizes == [1120, 1700]
    assert result.heading == "Powers" and "Unknown" not in result.summary


def test_diagram_labels_do_not_become_summary_prose():
    sentence = "Split the sequence at the root to find each subtree."
    text = "②\nA\nX Y Z W P Q\n" + sentence
    assert pdf_reading.concise_text(text) == sentence
    assert pdf_reading.concise_text("E = mc²") == "E = mc²"
    diagram = f"{sentence}\nOrder: D A B C E F\n{sentence}\nPath: (K G L P) A"
    assert pdf_reading.concise_text(diagram) == sentence
    assert not pdf_reading.grounded("The root is visited first (A B D E C).", diagram)
