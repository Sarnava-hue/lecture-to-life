import hashlib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import aiofiles
from fastapi import HTTPException, UploadFile, status
from PIL import Image

from app.core.config import settings

CHUNK_SIZE = 64 * 1024  # 64 KB chunks to cap memory usage during upload.


@dataclass(frozen=True)
class FileFormatSpec:
    extension: str
    source_type: str
    content_types: frozenset[str]


ALLOWED_FORMATS: dict[str, FileFormatSpec] = {
    ".pdf": FileFormatSpec(
        extension=".pdf",
        source_type="pdf",
        content_types=frozenset({"application/pdf"}),
    ),
    ".docx": FileFormatSpec(
        extension=".docx",
        source_type="docx",
        content_types=frozenset(
            {
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            }
        ),
    ),
    ".pptx": FileFormatSpec(
        extension=".pptx",
        source_type="pptx",
        content_types=frozenset(
            {
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            }
        ),
    ),
    ".ppt": FileFormatSpec(
        extension=".ppt",
        source_type="ppt",
        content_types=frozenset({"application/vnd.ms-powerpoint"}),
    ),
    ".txt": FileFormatSpec(
        extension=".txt",
        source_type="txt",
        content_types=frozenset({"text/plain"}),
    ),
    ".png": FileFormatSpec(
        extension=".png",
        source_type="image",
        content_types=frozenset({"image/png"}),
    ),
    ".jpg": FileFormatSpec(
        extension=".jpg",
        source_type="image",
        content_types=frozenset({"image/jpeg", "image/jpg"}),
    ),
    ".jpeg": FileFormatSpec(
        extension=".jpeg",
        source_type="image",
        content_types=frozenset({"image/jpeg", "image/jpg"}),
    ),
    ".mp3": FileFormatSpec(
        extension=".mp3",
        source_type="audio",
        content_types=frozenset({"audio/mpeg", "audio/mp3"}),
    ),
    ".wav": FileFormatSpec(
        extension=".wav",
        source_type="audio",
        content_types=frozenset({"audio/wav", "audio/x-wav", "audio/wave"}),
    ),
    ".m4a": FileFormatSpec(
        extension=".m4a",
        source_type="audio",
        content_types=frozenset({"audio/mp4", "audio/x-m4a", "audio/m4a"}),
    ),
    ".mp4": FileFormatSpec(
        extension=".mp4",
        source_type="video",
        content_types=frozenset({"video/mp4", "audio/mp4"}),
    ),
    ".mov": FileFormatSpec(
        extension=".mov",
        source_type="video",
        content_types=frozenset({"video/quicktime"}),
    ),
    ".webm": FileFormatSpec(
        extension=".webm",
        source_type="video",
        content_types=frozenset({"video/webm", "audio/webm"}),
    ),
}


def validate_upload_metadata(file: UploadFile) -> FileFormatSpec:
    """Validate file extension and declared Content-Type against supported formats."""
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )

    extension = Path(file.filename).suffix.lower()
    spec = ALLOWED_FORMATS.get(extension)
    if spec is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Unsupported file type. Allowed formats: "
                "PDF, DOCX, TXT, PPTX, PPT, PNG, JPG, JPEG, MP3, WAV, M4A, MP4, MOV, WEBM."
            ),
        )

    declared_type = (file.content_type or "").split(";")[0].strip().lower()
    if (
        declared_type
        and declared_type != "application/octet-stream"
        and declared_type not in spec.content_types
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Content-Type '{declared_type}' does not match '{extension}' files.",
        )

    return spec


def _matches_magic_bytes(header: bytes, extension: str) -> bool:
    """Verify file header magic bytes match the expected format."""
    if extension == ".pdf":
        return header.lstrip().startswith(b"%PDF-")
    if extension in {".docx", ".pptx"}:
        return header.startswith(b"PK\x03\x04")
    if extension == ".ppt":
        return header.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if extension == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if extension in {".jpg", ".jpeg"}:
        return header.startswith(b"\xff\xd8\xff")
    if extension == ".txt":
        if b"\x00" in header:
            return False
        try:
            header.decode("utf-8")
            return True
        except UnicodeDecodeError:
            try:
                header[:-4].decode("utf-8")
                return True
            except UnicodeDecodeError:
                return False
    if extension == ".mp3":
        return header.startswith(b"ID3") or (
            len(header) >= 2 and header[0] == 0xFF and (header[1] & 0xE0) == 0xE0
        )
    if extension == ".wav":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WAVE"
    if extension in {".m4a", ".mp4"}:
        return len(header) >= 12 and header[4:8] == b"ftyp"
    if extension == ".mov":
        return len(header) >= 12 and header[4:8] in {
            b"ftyp",
            b"moov",
            b"mdat",
            b"wide",
            b"free",
            b"skip",
            b"pnot",
        }
    if extension == ".webm":
        return header.startswith(b"\x1a\x45\xdf\xa3")
    return False


async def save_validated_upload(
    file: UploadFile,
    spec: FileFormatSpec,
    upload_dir: Path | None = None,
    max_size_bytes: int | None = None,
) -> tuple[Path, str, int, str]:
    """Stream an uploaded file to disk while validating magic bytes, size, and SHA-256.

    Returns (absolute_path, relative_storage_path, byte_size, sha256_hex).
    """
    target_dir = (upload_dir or settings.upload_dir_path).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    size_limit = (
        max_size_bytes
        if max_size_bytes is not None
        else settings.max_upload_size_bytes
    )

    unique_filename = f"{uuid4().hex}{spec.extension}"
    destination = (target_dir / unique_filename).resolve()

    total_bytes = 0
    first_chunk_checked = False
    hasher = hashlib.sha256()

    try:
        async with aiofiles.open(destination, "wb") as output:
            while True:
                chunk = await file.read(CHUNK_SIZE)
                if not chunk:
                    break

                if not first_chunk_checked:
                    first_chunk_checked = True
                    if not _matches_magic_bytes(chunk[:64], spec.extension):
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"File content does not match '{spec.extension}' format.",
                        )

                total_bytes += len(chunk)
                if total_bytes > size_limit:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail=f"File size must not exceed {settings.MAX_UPLOAD_SIZE_MB} MB.",
                    )

                hasher.update(chunk)
                await output.write(chunk)

        if spec.extension in {".docx", ".pptx"}:
            try:
                with zipfile.ZipFile(destination) as archive:
                    entries = archive.infolist()
                    if len(entries) > 5000 or sum(item.file_size for item in entries) > settings.MAX_EXPANDED_MB * 1024**2:
                        raise HTTPException(413, "Expanded document is too large. Split it into smaller files.")
            except zipfile.BadZipFile as exc:
                raise HTTPException(400, "Could not read this Office file.") from exc
        if spec.extension in {".jpg", ".jpeg", ".png"}:
            try:
                with Image.open(destination) as image:
                    if image.width * image.height > 40_000_000:
                        raise HTTPException(413, "Image dimensions are too large. Resize to under 40 megapixels.")
            except (OSError, Image.DecompressionBombError) as exc:
                raise HTTPException(400, "Could not read this image. Try resizing it.") from exc
        if total_bytes == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
    except Exception:
        if destination.exists():
            destination.unlink()
        raise

    return destination, unique_filename, total_bytes, hasher.hexdigest()


def resolve_safe_stored_path(
    storage_path: str, upload_dir: Path | None = None
) -> Path | None:
    """Resolve a stored file path only if it stays strictly inside upload_dir."""
    if not storage_path or storage_path == "legacy/unknown":
        return None

    base_dir = (upload_dir or settings.upload_dir_path).resolve()
    candidate = Path(storage_path)
    target = (
        candidate.resolve()
        if candidate.is_absolute()
        else (base_dir / candidate).resolve()
    )

    if base_dir not in target.parents and target != base_dir:
        return None
    return target


def delete_stored_file(storage_path: str, upload_dir: Path | None = None) -> None:
    """Safely delete an uploaded file inside the configured upload directory."""
    target = resolve_safe_stored_path(storage_path, upload_dir=upload_dir)
    if target is not None and target.exists() and target.is_file():
        target.unlink()
