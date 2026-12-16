import os
import shutil
import subprocess

import pytest
from PIL import Image

from app.services import extraction_service as media
from app.services.captions import start_time


@pytest.mark.parametrize("header,separator", [("WEBVTT\n\n", "."), ("", ",")])
def test_subtitle_import_orders_cues_and_preserves_offsets(header, separator):
    text = header + (
        "1\n01:00:00.100 --> 01:00:01.000\nWater reaches the lake.\n\n"
        "2\n00:00:04.125 --> 00:00:06.500\nRain falls\non land."
    ).replace(".", separator)
    full, segments, duration = media.segment_transcript(text, 11)
    assert duration == "60 min"
    assert full.index("Rain") < full.index("Water")
    assert segments[0]["text"] == "Rain falls\non land" + separator
    assert start_time(segments[0]["reference"]) == 4.125
    assert start_time(segments[1]["reference"]) == 3600.1


def test_broken_captions_do_not_overwrite_lecture(client, auth_headers):
    root = "/api/v1/lectures"
    upload = client.post(
        root + "/upload",
        headers=auth_headers,
        files={"file": ("test.txt", b"Precipitation returns water to the surface.", "text/plain")},
    )
    path = root + "/" + upload.json()["lecture_id"]
    bad = {"transcript": "WEBVTT\n\n00:10.000 --> 00:05.000\nRain"}
    assert client.post(path + "/reprocess", headers=auth_headers, json=bad).status_code == 422
    doc = client.get(path, headers=auth_headers).json()
    assert not doc["hasTranscriptOverride"] and doc["status"] == "ready"


def test_attached_captions_bypass_automatic_transcription(client, auth_headers, monkeypatch):
    import wave
    from io import BytesIO
    from pathlib import Path

    recording = BytesIO()
    with wave.open(recording, "wb") as out:
        out.setparams((1, 2, 8000, 0, "NONE", "none"))
        out.writeframes(b"\0" * 96000)
    text = (Path(__file__).parents[2] / "examples/water-cycle/rain.vtt").read_bytes()
    monkeypatch.setattr(
        media, "_transcribe_with_whisper_cli", lambda *a, **kw: pytest.fail("speech called")
    )
    root = "/api/v1/lectures"

    def send(captions):
        return client.post(
            root + "/upload",
            headers=auth_headers,
            files={
                "file": ("audio.wav", recording.getvalue(), "audio/wav"),
                "captions": ("rain.vtt", captions, "text/vtt"),
            },
            data={"upload_key": "audio-with-captions"},
        )

    assert send(b"WEBVTT\n\nbroken").status_code == 422
    response = send(text)
    assert response.status_code == 201, response.text
    path = root + "/" + response.json()["lecture_id"]
    doc = client.get(path, headers=auth_headers).json()
    assert doc["hasTranscriptOverride"] and doc["duration"] == "6 sec"
    assert doc["segments"][1]["reference"].startswith("00:02.250")
    assert send(text).json()["lecture_id"] == doc["id"]
    assert send(text.replace(b"Rain", b"Hail")).status_code == 409


def test_slide_text_interleaves_with_speech(monkeypatch, tmp_path):
    image = tmp_path / "test.png"
    image.write_bytes(b"frame")
    monkeypatch.setattr(media, "_probe_media_duration", lambda *_: 80)
    monkeypatch.setattr(media, "_resolve_binary", lambda *_: "ffmpeg")
    monkeypatch.setattr(media, "_extract_audio_track_with_ffmpeg", lambda *_: False)
    monkeypatch.setattr(media, "_extract_keyframes_with_ffmpeg", lambda *_: [(image, 37)])
    monkeypatch.setattr(media, "_run_ocr_on_bytes", lambda *a, **kw: "Slide")
    speech = [
        {"id": "1-w1", "reference": "00:01", "text": "Intro"},
        {"id": "1-w2", "reference": "01:10", "text": "End"},
    ]
    monkeypatch.setattr(
        media, "_transcribe_with_whisper_cli", lambda *a, **kw: ("Intro End", speech, "Video")
    )
    text, segments, _ = media._extract_audio_or_video_segments(
        image, "video", 1, gemini_client=False
    )
    assert [s["reference"] for s in segments] == ["00:01", "00:37", "01:10"]
    assert text.index("Intro") < text.index("Slide") < text.index("End")


def test_hour_video_includes_final_slide_with_actual_time(tmp_path):
    binary = os.environ.get("TEST_FFMPEG") or shutil.which("ffmpeg")
    if not binary:
        pytest.skip("FFmpeg unavailable")
    video = tmp_path / "hour.mp4"
    subprocess.run(
        [
            binary,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=black:s=96x64:r=1:d=3600",
            "-vf",
            "drawbox=color=white:t=fill:enable='gte(t,3596)'",
            "-c:v",
            "mpeg4",
            str(video),
        ],
        check=True,
        timeout=30,
    )
    frames = media._extract_keyframes_with_ffmpeg(video, tmp_path, binary, 3600)
    assert 19 <= len(frames) <= 24
    assert frames[0][1] == 0
    assert frames[-1][1] == 3599
    with Image.open(frames[-1][0]) as last:
        assert last.convert("L").getpixel((30, 30)) > 240
