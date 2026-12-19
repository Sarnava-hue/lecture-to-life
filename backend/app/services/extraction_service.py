import io
import json
import logging
import math
import re
import shutil
import subprocess
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import docx
import pymupdf
import pytesseract
from PIL import Image
from pypdf import PdfReader

from app.core.config import settings
from app.services.captions import caption_segments, start_time
from app.services.diagram_sources import ordered_slides
from app.services.pdf_reading import digest_text, grounded, read_scan, unreliable
from app.services.pdf_runtime import pdf_operation

logger = logging.getLogger(__name__)



def _resolve_binary(configured: str, fallback_names: tuple[str, ...]) -> str | None:
    """Resolve an executable binary from explicit setting or PATH."""
    if configured and configured.strip():
        candidate = configured.strip()
        if Path(candidate).exists():
            return candidate
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    for name in fallback_names:
        resolved = shutil.which(name)
        if resolved:
            return resolved
    return None


def _format_timestamp(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def _format_duration_seconds(total_seconds: float | None) -> str | None:
    if total_seconds is None or total_seconds <= 0:
        return None
    if total_seconds < 60:
        return f"{max(1, round(total_seconds))} sec"
    minutes = max(1, round(total_seconds / 60))
    return f"{minutes} min"


def _run_ocr_on_bytes(
    data: bytes,
    mime_type: str = "image/png",
    gemini_client: Any = None,
) -> str:
    """Extract text from raw image bytes using Tesseract OCR with Gemini Vision fallback."""
    if not data:
        return ""

    has_tesseract = shutil.which("tesseract") is not None
    has_gemini = gemini_client is not False and (gemini_client is not None or bool(settings.GEMINI_API_KEY.strip()))
    if not has_tesseract and not has_gemini:
        return ""

    text = ""
    if has_tesseract:
        try:
            with Image.open(io.BytesIO(data)) as pil_image:
                words = pytesseract.image_to_data(
                    pil_image, output_type=pytesseract.Output.DICT, timeout=30
                )
                lines = {}
                confidence = []
                for i, word in enumerate(words["text"]):
                    if not word.strip():
                        continue
                    key = tuple(words[k][i] for k in ("block_num", "par_num", "line_num"))
                    lines.setdefault(key, []).append(word.strip())
                    confidence.append(float(words["conf"][i]))
                candidate = "\n".join(" ".join(line) for line in lines.values())
                if (confidence and sum(confidence) / len(confidence) >= 75
                        and sum(c < 50 for c in confidence) <= len(confidence) * 0.18
                        and not unreliable(candidate)):
                    text = candidate
        except Exception as exc:
            logger.warning("Tesseract OCR failed on image: %s", exc)

    if not text and has_gemini:
        from app.services.gemini_service import ocr_image_bytes_with_gemini

        try:
            text = ocr_image_bytes_with_gemini(
                data, mime_type=mime_type, client=gemini_client
            )
        except Exception as exc:
            logger.warning("Gemini OCR failed on image: %s", exc)

    return "" if unreliable(text) else text.strip()


def _extract_pdf_page_tables(page: Any) -> list[str]:
    """Extract readable Markdown-style rows for tables detected on a PyMuPDF page."""
    if not hasattr(page, "find_tables"):
        return []
    try:
        table_finder = page.find_tables()
        tables = list(getattr(table_finder, "tables", []) or [])
    except Exception as exc:
        logger.debug("PDF table detection skipped on page: %s", exc)
        return []

    formatted: list[str] = []
    for table in tables:
        try:
            rows = table.extract() or []
        except Exception:
            continue
        cleaned_rows: list[str] = []
        for row in rows:
            if not row:
                continue
            cells = [
                re.sub(r"\s+", " ", str(cell or "")).strip() for cell in row
            ]
            if any(cells):
                cleaned_rows.append(" | ".join(cells))
        if cleaned_rows:
            formatted.append("\n".join(cleaned_rows))
    return formatted


def _render_page(page: Any) -> bytes:
    area = page.rect.width * page.rect.height
    dpi = min(180, int(72 * (12000000 / max(1, area)) ** 0.5))
    if dpi < 20:
        return b""
    raster = page.get_pixmap(dpi=dpi, alpha=False)
    # Do not ask a generative reader to infer content from a blank sheet.
    if raster.is_unicolor:
        return b""
    return raster.tobytes("png")


def _pdf_page(page: Any) -> tuple[str, bytes]:
    """Copy native data while holding the PDF lock. Run OCR after releasing it."""
    text = (page.get_text("text", sort=True) or "").strip()
    if unreliable(text):
        text = ""
    tables = [t for t in _extract_pdf_page_tables(page) if t not in text and not unreliable(t)]
    if tables:
        text = "\n\n".join([text, *(f"[Table]\n{t}" for t in tables)]).strip()
    if len(text) < 20:
        return text, _render_page(page)
    # A header or watermark can be the only text layer over a scanned page.
    if any(
        pymupdf.Rect(info["bbox"]).get_area() >= page.rect.get_area() * 0.6
        for info in page.get_image_info()
    ):
        # Scanners often save their own invisible OCR behind the photograph.
        spans = page.get_texttrace()
        if spans and all(span.get("type") == 3 for span in spans):
            return "", _render_page(page)
        if len(text) < 200:
            return text, _render_page(page)
    return text, b""


def _ocr_pdf_page_images(page: Any, gemini_client: Any = None) -> str:
    """Attempt OCR on embedded page images when a PDF page lacks a text layer."""
    try:
        images = list(getattr(page, "images", []) or [])
    except Exception:
        return ""

    if not images:
        return ""

    extracted_parts: list[str] = []
    for image_file in images:
        data = getattr(image_file, "data", b"")
        if not data:
            continue
        name = str(getattr(image_file, "name", "")).lower()
        mime_type = "image/jpeg" if name.endswith((".jpg", ".jpeg")) else "image/png"
        text = _run_ocr_on_bytes(
            data, mime_type=mime_type, gemini_client=gemini_client
        )
        if text:
            extracted_parts.append(text)

    return "\n".join(extracted_parts).strip()


class ExtractionLimit(ValueError):
    """The source exceeds the configured processing budget."""


def _check_pages(count: int) -> None:
    if count > settings.MAX_PDF_PAGES:
        raise ExtractionLimit(f"Split the PDF into files with at most {settings.MAX_PDF_PAGES} pages.")


def _pdf_sources(file_path: Path, gemini_client: Any):
    try:
        with pdf_operation():
            doc = pymupdf.open(str(file_path))
    except Exception as exc:
        logger.warning("Using secondary PDF reader (%s)", type(exc).__name__)
        reader = PdfReader(str(file_path))
        _check_pages(len(reader.pages))
        for page in reader.pages:
            text = (page.extract_text() or "").strip()
            if unreliable(text) or len(text) < 20:
                text = _ocr_pdf_page_images(page, gemini_client=gemini_client) or text
            yield len(reader.pages), text, b""
        return
    try:
        with pdf_operation():
            count = len(doc)
            _check_pages(count)
        for index in range(count):
            with pdf_operation():
                try:
                    text, image = _pdf_page(doc[index])
                except Exception as exc:
                    logger.warning("Cannot read PDF page %d (%s)", index + 1, type(exc).__name__)
                    text, image = "", b""
            yield count, text, image
    finally:
        with pdf_operation():
            doc.close()


def _extract_pdf_segments(
    file_path: Path, lecture_id: int, gemini_client: Any = None, *,
    summarize: bool = True, progress: Callable[[int, int], None] | None = None,
) -> tuple[str, list[dict[str, Any]], str]:
    pages_text: list[str] = []
    segments: list[dict[str, Any]] = []
    total_chars = 0
    count = 0
    for index, (count, text, image) in enumerate(_pdf_sources(file_path, gemini_client), 1):
        if progress:
            progress(index, count)
        digest = None
        if image:
            # Prefer the local reader for handwriting. A nonempty OCR string alone
            # is insufficient evidence that the page was recognized.
            digest = read_scan(image, summarize=summarize)
            if digest:
                text = digest.text.strip()
            else:
                text = _run_ocr_on_bytes(image, gemini_client=gemini_client) or text
        if unreliable(text) or (image and len(text) < 4):
            text = ""
        if text:
            total_chars += len(text) + (2 if pages_text else 0)
            if total_chars > settings.MAX_EXTRACTED_CHARS:
                raise ExtractionLimit("Split this lecture into smaller files before processing.")
            pages_text.append(text)
            if summarize and (not digest or not grounded(digest.summary, text)):
                digest = digest_text(text)
        ref = f"Page {index}"
        segment = {"id": f"{lecture_id}-p{index}", "label": ref, "reference": ref, "text": text}
        if text and summarize and digest and grounded(digest.summary, text):
            segment["pageSummary"] = " ".join(digest.summary.split())[:900]
            segment["pageHeading"] = " ".join(digest.heading.split())[:100]
        segments.append(segment)
    duration = "1 page" if count == 1 else f"{count} pages"
    return "\n\n".join(pages_text), segments, duration


def _extract_docx_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    document = docx.Document(str(file_path))
    sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for paragraph in document.iter_inner_content():
        if isinstance(paragraph, docx.table.Table):
            for row in paragraph.rows:
                cells = [re.sub(r"\s+", " ", cell.text).strip() for cell in row.cells]
                if any(cells):
                    current_lines.append(" | ".join(cells))
            continue
        text = paragraph.text.strip()
        if not text:
            continue
        style_name = (paragraph.style.name or "").lower() if paragraph.style else ""
        if style_name.startswith("heading"):
            if current_lines:
                sections.append((current_heading, current_lines))
                current_lines = []
            current_heading = text[:120]
        else:
            current_lines.append(text)

    if current_lines:
        sections.append((current_heading, current_lines))

    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    for index, (heading, lines) in enumerate(sections, start=1):
        body = "\n".join(lines).strip()
        if not body:
            continue
        full_parts.append(f"{heading}\n{body}")
        segments.append(
            {
                "id": f"{lecture_id}-d{index}",
                "label": heading,
                "reference": f"Section {index}",
                "text": body,
            }
        )

    full_text = "\n\n".join(full_parts)
    word_count = len(full_text.split())
    est_minutes = max(1, round(word_count / 180)) if word_count else 1
    return full_text, segments, f"{est_minutes} min read"


def _extract_pptx_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    slides: list[tuple[int, str]] = []
    with zipfile.ZipFile(file_path, "r") as archive:
        slide_entries = ordered_slides(archive)
        for slide_num, info in slide_entries:
            raw_xml = archive.read(info.filename)
            root = ElementTree.fromstring(raw_xml)
            text_runs = [
                node.text.strip()
                for node in root.iter()
                if node.tag.endswith("}t") and node.text and node.text.strip()
            ]
            slide_text = "\n".join(text_runs).strip()
            if slide_text:
                slides.append((slide_num, slide_text))

    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    for slide_num, text in slides:
        first_line = text.splitlines()[0][:80]
        label = first_line if len(first_line) > 3 else f"Slide {slide_num}"
        full_parts.append(f"Slide {slide_num}: {text}")
        segments.append(
            {
                "id": f"{lecture_id}-sl{slide_num}",
                "label": label,
                "reference": f"Slide {slide_num}",
                "text": text,
            }
        )

    slide_count = len(slide_entries)
    duration = f"{slide_count} slide" if slide_count == 1 else f"{slide_count} slides"
    return "\n\n".join(full_parts), segments, duration


def _extract_ppt_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    soffice = _resolve_binary("", ("soffice", "libreoffice"))
    if soffice:
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                proc = subprocess.run(
                    [
                        soffice,
                        "--headless",
                        "--convert-to",
                        "pptx",
                        "--outdir",
                        tmp_dir,
                        str(file_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=90,
                    check=False,
                )
                converted = Path(tmp_dir) / f"{file_path.stem}.pptx"
                if proc.returncode == 0 and converted.exists():
                    return _extract_pptx_segments(converted, lecture_id)
        except Exception as exc:
            logger.warning("LibreOffice .ppt conversion failed: %s", exc)

    raw_bytes = file_path.read_bytes()
    ascii_runs = re.findall(rb"[A-Za-z0-9][A-Za-z0-9 ,.;:()'\-/]{12,}", raw_bytes)
    utf16_runs = re.findall(
        rb"(?:[A-Za-z0-9 ,.;:()'\-/]\x00){10,}", raw_bytes
    )

    lines: list[str] = [
        run.decode("utf-16-le", errors="ignore").strip() for run in utf16_runs[:200]
    ] + [run.decode("latin-1", errors="ignore").strip() for run in ascii_runs[:200]]

    cleaned = "\n".join(
        dict.fromkeys(line for line in lines if len(line) > 15)
    )

    if not cleaned:
        return "", [], "Presentation"

    return (
        cleaned,
        [
            {
                "id": f"{lecture_id}-ppt1",
                "label": "Presentation Text",
                "reference": "Slides",
                "text": cleaned[:8000],
            }
        ],
        "Presentation",
    )


def _extract_image_segments(
    file_path: Path,
    lecture_id: int,
    content_type: str = "",
    gemini_client: Any = None,
) -> tuple[str, list[dict[str, Any]], str]:
    data = file_path.read_bytes()
    mime = content_type or (
        "image/jpeg"
        if file_path.suffix.lower() in {".jpg", ".jpeg"}
        else "image/png"
    )
    text = _run_ocr_on_bytes(data, mime_type=mime, gemini_client=gemini_client)
    if not text:
        return "", [], "Image"
    return (
        text,
        [
            {
                "id": f"{lecture_id}-img1",
                "label": "Image OCR",
                "reference": "Image 1",
                "text": text,
            }
        ],
        "Image",
    )


def _extract_txt_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    return segment_transcript(file_path.read_text(encoding="utf-8", errors="replace"), lecture_id)


def segment_transcript(text: str, lecture_id: int) -> tuple[str, list[dict[str, Any]], str]:
    captions = caption_segments(text, lecture_id)
    if captions:
        duration = max(start_time(item["reference"].split("–")[1]) for item in captions)
        return _timed_text(captions), captions, _format_duration_seconds(duration) or "Recording"
    raw_text = text.replace("\r\n", "\n").strip()
    paragraphs = [p.strip() for p in raw_text.split("\n\n") if p.strip()]
    if not paragraphs and raw_text:
        paragraphs = [raw_text]

    segments = [
        {
            "id": f"{lecture_id}-s{index}",
            "label": f"Section {index}",
            "reference": f"Section {index}",
            "text": paragraph,
        }
        for index, paragraph in enumerate(paragraphs, start=1)
    ]
    word_count = len(raw_text.split())
    est_minutes = max(1, round(word_count / 180)) if word_count else 1
    return raw_text, segments, f"{est_minutes} min read"


def _timed_text(segments: list[dict[str, Any]]) -> str:
    return "\n\n".join(f"[{s['reference']}] {s['text']}" for s in segments)


def _probe_media_duration(file_path: Path) -> float | None:
    ffprobe_bin = _resolve_binary("", ("ffprobe",))
    if not ffprobe_bin:
        return None
    try:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            duration = float(proc.stdout.strip())
            if math.isfinite(duration) and duration > 0:
                return duration
    except Exception as exc:
        logger.debug("ffprobe duration lookup skipped: %s", exc)
    return None


def recording_duration(file_path: Path) -> str | None:
    return _format_duration_seconds(_probe_media_duration(file_path))


def _extract_audio_track_with_ffmpeg(
    video_path: Path, out_wav: Path, ffmpeg_bin: str
) -> bool:
    """Demux mono 16kHz WAV audio from a video lecture for Whisper/Gemini transcription."""
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(out_wav),
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
        return proc.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 0
    except Exception as exc:
        logger.warning("ffmpeg audio extraction failed for %s: %s", video_path.name, exc)
        return False


def _extract_keyframes_with_ffmpeg(
    video_path: Path,
    out_dir: Path,
    ffmpeg_bin: str,
    duration: float | None,
) -> list[tuple[Path, float]]:
    """Reserve regular samples across the video, plus scene changes and the closing slide."""
    pattern = out_dir / "frame_%03d.png"
    spacing = max(30.0, duration / 19) if duration else 30.0
    bucket = f"floor(t/{spacing})"
    selection = (
        f"isnan(prev_selected_t)+gt({bucket},floor(prev_selected_t/{spacing}))"
        f"+gt(scene,0.35)*gt(t-prev_selected_t,2)*lt(selected_n,{bucket}+4)"
    )
    if duration:
        end = max(0.0, duration - 1)
        selection += f"+gte(t,{end})*lt(prev_selected_t,{end})"
    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(video_path),
                "-vf",
                f"select='{selection}',scale='min(iw,1600)':'min(ih,1600)':force_original_aspect_ratio=decrease,showinfo",
                "-fps_mode",
                "vfr",
                "-frames:v",
                "24",
                str(pattern),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if proc.returncode != 0:
            return []
        times = [
            float(value) for value in re.findall(
                r"Parsed_showinfo[^\n]*?\bpts_time:\s*([-+0-9.eE]+)", proc.stderr
            )
        ]
        frames = sorted(out_dir.glob("frame_*.png"))
        if len(times) != len(frames):
            logger.warning("Frame timestamps unavailable for %s", video_path.name)
            return []
        return list(zip(frames, times, strict=True))
    except Exception as exc:
        logger.warning("ffmpeg keyframe sampling failed for %s: %s", video_path.name, exc)
        return []


def _transcribe_with_whisper_cli(
    audio_path: Path,
    lecture_id: int,
    out_dir: Path,
) -> tuple[str, list[dict[str, Any]], str] | None:
    """Run local Whisper CLI if configured/installed and return timestamped segments."""
    whisper_bin = _resolve_binary(settings.WHISPER_CLI_PATH, ("whisper",))
    if not whisper_bin:
        return None

    try:
        proc = subprocess.run(
            [
                whisper_bin,
                str(audio_path),
                "--model",
                settings.WHISPER_MODEL or "base",
                "--output_format",
                "json",
                "--output_dir",
                str(out_dir),
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        json_path = out_dir / f"{audio_path.stem}.json"
        if proc.returncode != 0 or not json_path.exists():
            return None

        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("Whisper CLI transcription failed: %s", exc)
        return None

    raw_segments = list(payload.get("segments") or [])
    language = str(payload.get("language") or "").strip()
    segments: list[dict[str, Any]] = []
    full_parts: list[str] = []
    max_end = 0.0

    for idx, seg in enumerate(raw_segments, start=1):
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        start_s = float(seg.get("start") or 0.0)
        end_s = float(seg.get("end") or start_s)
        max_end = max(max_end, end_s)
        ref = f"{_format_timestamp(start_s)}–{_format_timestamp(end_s)}"
        label = (
            f"Segment {idx} ({language})" if language else f"Segment {idx}"
        )
        full_parts.append(f"[{ref}] {text}")
        segments.append(
            {
                "id": f"{lecture_id}-w{idx}",
                "label": label,
                "reference": ref,
                "text": text,
            }
        )

    if not segments:
        plain = str(payload.get("text") or "").strip()
        if plain:
            segments.append(
                {
                    "id": f"{lecture_id}-w1",
                    "label": f"Transcript ({language})" if language else "Transcript",
                    "reference": "00:00",
                    "text": plain,
                }
            )
            full_parts.append(plain)

    duration = _format_duration_seconds(max_end) or "Audio"
    return "\n\n".join(full_parts), segments, duration


def _extract_audio_or_video_segments(
    file_path: Path,
    source_type: str,
    lecture_id: int,
    content_type: str = "",
    gemini_client: Any = None,
) -> tuple[str, list[dict[str, Any]], str]:
    media_seconds = _probe_media_duration(file_path)
    probed_duration = _format_duration_seconds(media_seconds)
    ffmpeg_bin = _resolve_binary(settings.FFMPEG_PATH, ("ffmpeg",))
    has_gemini = gemini_client is not False and (gemini_client is not None or bool(settings.GEMINI_API_KEY.strip()))

    transcript_text = ""
    segments: list[dict[str, Any]] = []
    duration = probed_duration or ""

    with tempfile.TemporaryDirectory() as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        audio_input_path = file_path
        audio_mime = content_type

        if source_type == "video" and ffmpeg_bin:
            extracted_wav = tmp_dir / f"{file_path.stem}.wav"
            if _extract_audio_track_with_ffmpeg(file_path, extracted_wav, ffmpeg_bin):
                audio_input_path = extracted_wav
                audio_mime = "audio/wav"

        whisper_dir = tmp_dir / "whisper"
        whisper_dir.mkdir(exist_ok=True)
        whisper_result = _transcribe_with_whisper_cli(
            audio_input_path, lecture_id=lecture_id, out_dir=whisper_dir
        )
        if whisper_result is not None:
            transcript_text, segments, w_duration = whisper_result
            duration = probed_duration or w_duration
        elif has_gemini:
            from app.services.gemini_service import transcribe_audio_with_gemini

            g_text, g_segments, g_duration = transcribe_audio_with_gemini(
                file_path=audio_input_path,
                lecture_id=lecture_id,
                content_type=audio_mime,
                client=gemini_client,
            )
            transcript_text = g_text
            segments = g_segments
            duration = probed_duration or g_duration

        if source_type == "video" and ffmpeg_bin:
            frames_dir = tmp_dir / "frames"
            frames_dir.mkdir(exist_ok=True)
            keyframes = _extract_keyframes_with_ffmpeg(file_path, frames_dir, ffmpeg_bin, media_seconds)
            for idx, (frame_path, timestamp) in enumerate(keyframes, start=1):
                frame_text = _run_ocr_on_bytes(
                    frame_path.read_bytes(),
                    mime_type="image/png",
                    gemini_client=gemini_client,
                )
                if frame_text and frame_text not in transcript_text:
                    seconds, millis = divmod(max(0, round(timestamp * 1000)), 1000)
                    timestamp_ref = _format_timestamp(seconds)
                    if millis:
                        timestamp_ref += f".{millis:03d}"
                    segments.append(
                        {
                            "id": f"{lecture_id}-vf{idx}",
                            "label": f"Slide Frame {idx}",
                            "reference": timestamp_ref,
                            "text": frame_text,
                        }
                    )
                    transcript_text = (
                        f"{transcript_text}\n\n[Slide Frame {timestamp_ref}]\n{frame_text}".strip()
                        if transcript_text
                        else frame_text
                    )

    if segments:
        if any("-vf" in seg["id"] for seg in segments):
            segments.sort(key=lambda seg: start_time(seg["reference"]) or 0)
            transcript_text = _timed_text(segments)
        final_duration = duration or (
            "Video" if source_type == "video" else "Audio"
        )
        return transcript_text, segments, final_duration

    return "", [], duration or "Recording"


def extract_lecture_content(
    file_path: Path,
    source_type: str,
    lecture_id: int,
    content_type: str = "",
    gemini_client: Any = None,
    summarize: bool = True,
    progress: Callable[[int, int], None] | None = None,
) -> tuple[str, list[dict[str, Any]], str]:
    """Extract raw text, structured segments, and duration label from a lecture file."""
    if not file_path.exists():
        return "", [], "—"

    if source_type == "pdf":
        return _extract_pdf_segments(
            file_path, lecture_id, gemini_client=gemini_client, summarize=summarize, progress=progress
        )

    if source_type == "docx":
        return _extract_docx_segments(file_path, lecture_id)

    if source_type == "pptx":
        return _extract_pptx_segments(file_path, lecture_id)

    if source_type == "ppt":
        return _extract_ppt_segments(file_path, lecture_id)

    if source_type == "image":
        return _extract_image_segments(
            file_path,
            lecture_id,
            content_type=content_type,
            gemini_client=gemini_client,
        )

    if source_type == "txt":
        return _extract_txt_segments(file_path, lecture_id)

    if source_type in {"audio", "video"}:
        return _extract_audio_or_video_segments(
            file_path=file_path,
            source_type=source_type,
            lecture_id=lecture_id,
            content_type=content_type,
            gemini_client=gemini_client,
        )

    return "", [], "—"
