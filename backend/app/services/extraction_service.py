import io
import logging
import re
import shutil
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import docx
import pytesseract
from PIL import Image
from pypdf import PdfReader

from app.core.config import settings

logger = logging.getLogger(__name__)
_MAX_PPTX_SLIDE_XML_BYTES = 2 * 1024 * 1024


def _run_ocr_on_bytes(
    data: bytes,
    mime_type: str = "image/png",
    gemini_client: Any = None,
) -> str:
    """Extract text from raw image bytes using Tesseract OCR with Gemini Vision fallback."""
    if not data:
        return ""

    has_tesseract = shutil.which("tesseract") is not None
    has_gemini = gemini_client is not None or bool(settings.GEMINI_API_KEY.strip())
    if not has_tesseract and not has_gemini:
        return ""

    text = ""
    if has_tesseract:
        try:
            with Image.open(io.BytesIO(data)) as pil_image:
                text = pytesseract.image_to_string(pil_image).strip()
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

    return text.strip()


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
        text = _run_ocr_on_bytes(data, mime_type=mime_type, gemini_client=gemini_client)
        if text:
            extracted_parts.append(text)

    return "\n".join(extracted_parts).strip()


def _extract_pdf_segments(
    file_path: Path, lecture_id: int, gemini_client: Any = None
) -> tuple[str, list[dict[str, Any]], str]:
    reader = PdfReader(str(file_path))
    pages_text: list[str] = []
    segments: list[dict[str, Any]] = []

    for index, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if len(text) < 20:
            ocr_text = _ocr_pdf_page_images(page, gemini_client=gemini_client)
            if ocr_text:
                text = f"{text}\n{ocr_text}".strip() if text else ocr_text

        if text:
            pages_text.append(text)
            segments.append(
                {
                    "id": f"{lecture_id}-p{index}",
                    "label": f"Page {index}",
                    "reference": f"Page {index}",
                    "text": text,
                }
            )

    page_count = len(reader.pages)
    duration = f"{page_count} page" if page_count == 1 else f"{page_count} pages"
    return "\n\n".join(pages_text), segments, duration


def _extract_docx_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    document = docx.Document(str(file_path))
    sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for paragraph in document.paragraphs:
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
    slide_pattern = re.compile(r"^ppt/slides/slide(\d+)\.xml$")
    slides: list[tuple[int, str]] = []

    with zipfile.ZipFile(file_path, "r") as archive:
        slide_entries: list[tuple[int, zipfile.ZipInfo]] = []
        for info in archive.infolist():
            match = slide_pattern.match(info.filename)
            if match and info.file_size <= _MAX_PPTX_SLIDE_XML_BYTES:
                slide_entries.append((int(match.group(1)), info))

        slide_entries.sort(key=lambda item: item[0])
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

    slide_count = len(slides)
    duration = f"{slide_count} slide" if slide_count == 1 else f"{slide_count} slides"
    return "\n\n".join(full_parts), segments, duration


def _extract_ppt_segments(
    file_path: Path, lecture_id: int
) -> tuple[str, list[dict[str, Any]], str]:
    raw_bytes = file_path.read_bytes()
    ascii_runs = re.findall(rb"[A-Za-z0-9][A-Za-z0-9 ,.;:()'\-/]{12,}", raw_bytes)
    lines = [run.decode("latin-1", errors="ignore").strip() for run in ascii_runs[:200]]
    cleaned = "\n".join(dict.fromkeys(line for line in lines if len(line) > 15))

    if not cleaned:
        fallback = (
            "Legacy .ppt binary uploaded. Convert to .pptx or .pdf for full slide layout extraction."
        )
        return (
            fallback,
            [
                {
                    "id": f"{lecture_id}-ppt1",
                    "label": "Presentation Uploaded",
                    "reference": "Slide 1",
                    "text": fallback,
                }
            ],
            "Presentation",
        )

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
        text = "Image material uploaded. Run OCR with Tesseract or configure GEMINI_API_KEY to extract text."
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
    raw_text = file_path.read_text(encoding="utf-8", errors="replace").strip()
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
        for index, paragraph in enumerate(paragraphs[:100], start=1)
    ]
    word_count = len(raw_text.split())
    est_minutes = max(1, round(word_count / 180)) if word_count else 1
    return raw_text, segments, f"{est_minutes} min read"


def extract_lecture_content(
    file_path: Path,
    source_type: str,
    lecture_id: int,
    content_type: str = "",
    gemini_client: Any = None,
) -> tuple[str, list[dict[str, Any]], str]:
    """Extract raw text, structured segments, and duration label from a lecture file."""
    if not file_path.exists():
        return "", [], "—"

    if source_type == "pdf":
        return _extract_pdf_segments(
            file_path, lecture_id, gemini_client=gemini_client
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
        if gemini_client is not None or settings.GEMINI_API_KEY.strip():
            from app.services.gemini_service import transcribe_audio_with_gemini

            return transcribe_audio_with_gemini(
                file_path=file_path,
                lecture_id=lecture_id,
                content_type=content_type,
                client=gemini_client,
            )
        label = (
            "Video Recording Uploaded"
            if source_type == "video"
            else "Audio Recording Uploaded"
        )
        duration_label = "Video uploaded" if source_type == "video" else "Audio uploaded"
        return (
            "",
            [
                {
                    "id": f"{lecture_id}-a1",
                    "label": label,
                    "reference": "00:00",
                    "text": (
                        "Recording stored. Configure GEMINI_API_KEY to transcribe speech "
                        "into timestamped lecture segments."
                    ),
                }
            ],
            duration_label,
        )

    return "", [], "—"
