import json
from pathlib import Path
from types import SimpleNamespace

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.services import extraction_service, lecture_processor


def test_job_retries_and_recovers_on_transient_failure(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts_seen: list[int] = []
    real_extract = lecture_processor.extract_lecture_content

    def flaky_extract(**kwargs):
        attempts_seen.append(1)
        if len(attempts_seen) == 1:
            raise RuntimeError("Transient extraction timeout")
        return real_extract(**kwargs)

    monkeypatch.setattr(lecture_processor, "extract_lecture_content", flaky_extract)

    upload_res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("retry_doc.txt", b"Eigenvalues and eigenvectors explain transformations.", "text/plain")},
        data={"title": "Retry Recovery Test", "targets": '["summary"]'},
    )
    assert upload_res.status_code == 201
    lecture_id = upload_res.json()["lecture_id"]

    assert len(attempts_seen) == 2

    status_res = client.get(f"/api/v1/lectures/{lecture_id}/status", headers=auth_headers)
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["status"] == "ready"
    assert status_data["stage"] == "completed"
    assert status_data["attempts"] == 2

    jobs_res = client.get(f"/api/v1/lectures/{lecture_id}/jobs", headers=auth_headers)
    assert jobs_res.status_code == 200
    jobs = jobs_res.json()
    assert len(jobs) == 1
    assert jobs[0]["attempts"] == 2
    assert jobs[0]["status"] == "ready"


def test_exhausted_retries_mark_failed_and_allow_manual_reprocess(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def always_fail(**_kwargs):
        raise RuntimeError("Permanent upstream extraction failure")

    monkeypatch.setattr(lecture_processor, "extract_lecture_content", always_fail)

    upload_res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("broken_note.txt", b"Lecture notes payload", "text/plain")},
        data={"title": "Failing Lecture", "targets": '["summary"]'},
    )
    assert upload_res.status_code == 201
    lecture_id = upload_res.json()["lecture_id"]

    status_failed = client.get(
        f"/api/v1/lectures/{lecture_id}/status", headers=auth_headers
    ).json()
    assert status_failed["status"] == "failed"
    assert status_failed["stage"] == "failed"
    assert "Permanent upstream extraction failure" in status_failed["error"]
    assert status_failed["attempts"] == status_failed["max_attempts"]

    # Fix extractor and verify reprocess recovers clean ready state.
    monkeypatch.setattr(
        lecture_processor,
        "extract_lecture_content",
        extraction_service.extract_lecture_content,
    )
    reprocess_res = client.post(
        f"/api/v1/lectures/{lecture_id}/reprocess", headers=auth_headers
    )
    assert reprocess_res.status_code == 202
    assert reprocess_res.json()["status"] == "pending"

    status_recovered = client.get(
        f"/api/v1/lectures/{lecture_id}/status", headers=auth_headers
    ).json()
    assert status_recovered["status"] == "ready"
    assert status_recovered["stage"] == "completed"

    jobs = client.get(f"/api/v1/lectures/{lecture_id}/jobs", headers=auth_headers).json()
    assert [j["status"] for j in jobs] == ["ready", "failed"]


def test_celery_raise_on_retryable_updates_retrying_stage(
    client: TestClient,
    auth_headers: dict[str, str],
    db_session_factory,
    upload_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        lecture_processor,
        "extract_lecture_content",
        lambda **_k: ("recovered", [{"id": "1-s1", "label": "S1", "reference": "S1", "text": "recovered"}], "1 min read"),
    )
    res = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("celery_probe.txt", b"Initial text", "text/plain")},
        data={"title": "Celery Probe", "targets": '["summary"]'},
    )
    lecture_id = int(res.json()["lecture_id"])
    job_id = int(res.json()["job_id"])

    monkeypatch.setattr(
        lecture_processor,
        "extract_lecture_content",
        lambda **_k: (_ for _ in ()).throw(RuntimeError("Worker transient error")),
    )

    # Simulate a newly queued delivery. Completed jobs are now idempotent.
    with db_session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        job.status = "pending"
        job.attempts = 0
        db.commit()
    with pytest.raises(lecture_processor.RetryableProcessingError):
        lecture_processor.process_lecture_background(
            lecture_id=lecture_id,
            session_factory=db_session_factory,
            upload_dir=upload_dir,
            job_id=job_id,
            attempt=1,
            raise_on_retryable=True,
        )

    with db_session_factory() as db:
        doc = db.get(Document, lecture_id)
        job = db.get(ProcessingJob, job_id)
        assert doc is not None and job is not None
        assert doc.status == "pending"
        assert job.status == "pending"
        assert job.stage == "retrying"
        assert job.attempts == 1


def test_celery_dispatch_and_redis_unavailable_fallback(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatched: list[list[int]] = []

    def fake_celery_sender(*, args):
        dispatched.append(list(args))
        return SimpleNamespace(id="celery-task-abc-123")

    app.state.celery_sender = fake_celery_sender
    res_celery = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("celery_dispatch.txt", b"Asynchronous Celery dispatch.", "text/plain")},
        data={"title": "Celery Dispatch Test", "targets": '["summary"]'},
    )
    app.state.celery_sender = None

    assert res_celery.status_code == 201
    lecture_id = res_celery.json()["lecture_id"]
    job_id = res_celery.json()["job_id"]
    assert dispatched == [[int(lecture_id), int(job_id)]]

    status_celery = client.get(
        f"/api/v1/lectures/{lecture_id}/status", headers=auth_headers
    ).json()
    assert status_celery["status"] == "pending"
    assert status_celery["queue_backend"] == "celery"

    jobs = client.get(f"/api/v1/lectures/{lecture_id}/jobs", headers=auth_headers).json()
    assert jobs[0]["celeryTaskId"] == "celery-task-abc-123"

    # When CELERY_ENABLED=True but Redis is unreachable, upload falls back gracefully.
    monkeypatch.setattr(settings, "CELERY_ENABLED", True)
    monkeypatch.setattr("app.worker.is_redis_broker_available", lambda: False)

    res_fallback = client.post(
        "/api/v1/lectures/upload",
        headers=auth_headers,
        files={"file": ("redis_down.txt", b"Fallback execution preserves availability.", "text/plain")},
        data={"title": "Fallback Test", "targets": '["summary"]'},
    )
    assert res_fallback.status_code == 201
    fb_lecture_id = res_fallback.json()["lecture_id"]
    fb_jobs = client.get(
        f"/api/v1/lectures/{fb_lecture_id}/jobs", headers=auth_headers
    ).json()
    assert fb_jobs[0]["queueBackend"] == "background"
    assert fb_jobs[0]["status"] == "ready"
    assert "fallback_reason" in fb_jobs[0]["details"]


def test_pymupdf_scanned_pdf_raster_ocr_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_path = tmp_path / "scanned.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page(width=300, height=144)
        # Draw shapes instead of a text layer so extract_text is empty (<20 chars).
        page.draw_rect(pymupdf.Rect(20, 20, 280, 120))
        doc.save(str(pdf_path))

    monkeypatch.setattr(extraction_service.shutil, "which", lambda _cmd: "tesseract")
    monkeypatch.setattr(
        extraction_service.pytesseract,
        "image_to_data",
        lambda _img, **kwargs: {
            "text": ["Scanned OCR Calculus Notes"], "conf": [96],
            "block_num": [1], "par_num": [1], "line_num": [1],
        },
    )

    full_text, segments, duration = extraction_service.extract_lecture_content(
        file_path=pdf_path,
        source_type="pdf",
        lecture_id=42,
    )
    assert duration == "1 page"
    assert "Scanned OCR Calculus Notes" in full_text
    assert len(segments) == 1
    assert segments[0]["reference"] == "Page 1"


def test_video_ffmpeg_whisper_and_keyframe_ocr_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    video_path = tmp_path / "lecture_recording.mp4"
    video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64)

    def fake_resolve(configured: str, fallback_names: tuple[str, ...]):
        return fallback_names[0]

    def fake_subprocess_run(cmd, **_kwargs):
        exe = cmd[0]
        if exe == "ffprobe":
            return SimpleNamespace(returncode=0, stdout="180.0\n", stderr="")
        if exe == "ffmpeg":
            out_arg = Path(cmd[-1])
            if out_arg.suffix == ".wav":
                out_arg.write_bytes(b"RIFF" + b"\x00" * 44)
            elif "frame_" in out_arg.name:
                (out_arg.parent / "frame_001.png").write_bytes(b"\x89PNG\r\n\x1a\n")
                assert "showinfo" in cmd[cmd.index("-vf") + 1]
                return SimpleNamespace(returncode=0, stdout="", stderr="[Parsed_showinfo_2] n:0 pts_time:36.125")
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        if exe == "whisper":
            audio_arg = Path(cmd[1])
            out_dir = Path(cmd[cmd.index("--output_dir") + 1])
            (out_dir / f"{audio_arg.stem}.json").write_text(
                json.dumps(
                    {
                        "language": "en",
                        "segments": [
                            {"start": 0.0, "end": 12.0, "text": "Welcome to neural networks."}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return SimpleNamespace(returncode=1, stdout="", stderr="")

    monkeypatch.setattr(extraction_service, "_resolve_binary", fake_resolve)
    monkeypatch.setattr(extraction_service.subprocess, "run", fake_subprocess_run)
    monkeypatch.setattr(
        extraction_service,
        "_run_ocr_on_bytes",
        lambda *_a, **_kw: "Backpropagation Formula Diagram",
    )

    full_text, segments, duration = extraction_service.extract_lecture_content(
        file_path=video_path,
        source_type="video",
        lecture_id=77,
    )
    assert duration == "3 min"
    assert "Welcome to neural networks." in full_text
    assert "Backpropagation Formula Diagram" in full_text
    assert len(segments) == 2
    assert segments[0]["reference"] == "00:00–00:12"
    assert "(en)" in segments[0]["label"]
    assert segments[1]["label"] == "Slide Frame 1"
    assert segments[1]["reference"] == "00:36.125"
