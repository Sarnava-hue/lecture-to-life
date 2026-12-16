"""Render a bounded, private practice image from a page or embedded Office figure."""

import io
import posixpath
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

import pymupdf
from fastapi import HTTPException
from PIL import Image, ImageOps

from app.core.config import settings
from app.services.pdf_runtime import pdf_operation

MAX_XML = 2 * 1024 * 1024
MAX_FIGURE = 20 * 1024 * 1024
LONG_EDGE = 1600


@dataclass(frozen=True)
class Panel:
    title: str
    member: str = ""


def _xml(archive: zipfile.ZipFile, path: str):
    info = archive.getinfo(path)
    if info.file_size > MAX_XML:
        raise HTTPException(413, "A slide index is too large. Export the presentation to PDF.")
    return ElementTree.fromstring(archive.read(info))


def ordered_slides(archive: zipfile.ZipFile) -> list[tuple[int, zipfile.ZipInfo]]:
    entries = {}
    for info in archive.infolist():
        match = re.fullmatch(r"ppt/slides/slide(\d+)\.xml", info.filename)
        if match and info.file_size <= MAX_XML:
            entries[info.filename] = (int(match[1]), info)
    if {"ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"}.issubset(archive.namelist()):
        rels = _xml(archive, "ppt/_rels/presentation.xml.rels")
        paths = {
            r.get("Id"): posixpath.normpath(posixpath.join("ppt", r.get("Target", ""))).lstrip("/")
            for r in rels
            if r.get("TargetMode") != "External"
        }
        presentation = _xml(archive, "ppt/presentation.xml")
        ordered = [
            paths.get(key)
            for node in presentation.iter()
            if node.tag.endswith("}sldId")
            for name, key in node.attrib.items()
            if name.endswith("}id")
        ]
        if ordered:
            return [
                (i, entries[path][1]) for i, path in enumerate(ordered, start=1) if path in entries
            ]
    return sorted(entries.values(), key=lambda item: item[0])


def _office_panels(archive: zipfile.ZipFile, source_type: str):
    if source_type == "pptx":
        sources = [(f"Slide {num}", info.filename) for num, info in ordered_slides(archive)]
    else:
        sources = [("Document", "word/document.xml")]
    seen = set()
    for label, part in sources:
        folder, name = posixpath.split(part)
        rels = posixpath.join(folder, "_rels", name + ".rels")
        if rels not in archive.NameToInfo:
            continue
        count = 0
        for rel in _xml(archive, rels):
            if rel.get("TargetMode") == "External" or not rel.get("Type", "").endswith("/image"):
                continue
            member = posixpath.normpath(posixpath.join(folder, rel.get("Target", ""))).lstrip("/")
            if not re.fullmatch(r"(?:word|ppt)/media/[^/\\]+\.(?:png|jpe?g)", member, re.I):
                continue
            info = archive.NameToInfo.get(member)
            if not info or member in seen or info.file_size > MAX_FIGURE:
                continue
            seen.add(member)
            count += 1
            yield Panel(f"{label} · Figure {count}", member)
            if len(seen) == 500:
                return


def panels(path: Path, kind: str) -> list[Panel]:
    try:
        if kind == "pdf":
            with pdf_operation(), pymupdf.open(path) as pdf:
                if pdf.needs_pass:
                    raise HTTPException(422, "Upload an unlocked PDF to use diagram practice.")
                return [
                    Panel(f"Page {i + 1}")
                    for i in range(min(pdf.page_count, settings.MAX_PDF_PAGES))
                ]
        if kind in {"pptx", "docx"}:
            with zipfile.ZipFile(path) as archive:
                return list(_office_panels(archive, kind))
    except (
        ValueError,
        RuntimeError,
        OSError,
        KeyError,
        ElementTree.ParseError,
        zipfile.BadZipFile,
    ) as exc:
        raise HTTPException(
            422, "Cannot read this document. Try uploading a page as an image."
        ) from exc
    raise HTTPException(400, "Select a PDF, DOCX or PPTX document.")


def selected_panel(path: Path, kind: str, number: int) -> Panel:
    items = panels(path, kind)
    if not 1 <= number <= len(items):
        raise HTTPException(404, "Practice image unavailable.")
    return items[number - 1]


def render_panel(path: Path, kind: str, number: int) -> bytes:
    item = selected_panel(path, kind, number)
    try:
        if kind == "pdf":
            with pdf_operation(), pymupdf.open(path) as pdf:
                page = pdf[number - 1]
                scale = LONG_EDGE / max(page.rect.width, page.rect.height, 1)
                return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes(
                    "png"
                )
        with zipfile.ZipFile(path) as archive:
            raw = archive.read(item.member)
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG"]) as img:
            if img.width * img.height > 40_000_000:
                raise HTTPException(413, "Figure exceeds 40 megapixels. Upload a smaller image.")
            img.thumbnail((LONG_EDGE, LONG_EDGE))
            output = io.BytesIO()
            ImageOps.exif_transpose(img).convert("RGB").save(output, format="PNG")
            return output.getvalue()
    except (
        ValueError,
        RuntimeError,
        OSError,
        KeyError,
        Image.DecompressionBombError,
        zipfile.BadZipFile,
    ) as exc:
        raise HTTPException(422, "Cannot show this figure. Try uploading it separately.") from exc


def masks_for(masks: list[dict], panel: int) -> list[dict]:
    return [
        {k: v for k, v in mask.items() if k != "panel"}
        for mask in masks
        if mask.get("panel", 0) == panel
    ]
