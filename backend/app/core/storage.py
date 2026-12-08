"""Storage abstraction for local private development files and future S3 backends."""

from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

from fastapi import HTTPException, Request, Response, status

from app.core.config import Settings

import re

RANGE_HEADER_RE = re.compile(r"^bytes=(\d+)-(\d*)$")


def build_audio_range_response(
    *,
    content: bytes,
    media_type: str,
    filename: str,
    request: Request,
) -> Response:
    """Serve private audio bytes with HTTP 206 byte-range seeking support."""
    total_len = len(content)
    safe_name = "".join(ch for ch in filename if ch.isalnum() or ch in ("_", "-", ".")) or "audio.bin"
    base_headers = {
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'inline; filename="{safe_name}"',
    }

    range_header = request.headers.get("range", "").strip().lower()
    if range_header:
        match = RANGE_HEADER_RE.match(range_header)
        if not match:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail="Malformed Range header.",
                headers={"Content-Range": f"bytes */{total_len}"},
            )
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) else total_len - 1
        end = min(end, total_len - 1)
        if start >= total_len or start > end:
            raise HTTPException(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                detail="Requested audio byte range not satisfiable.",
                headers={"Content-Range": f"bytes */{total_len}"},
            )
        chunk = content[start : end + 1]
        return Response(
            content=chunk,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=media_type,
            headers={
                **base_headers,
                "Content-Range": f"bytes {start}-{end}/{total_len}",
                "Content-Length": str(len(chunk)),
            },
        )

    return Response(
        content=content,
        media_type=media_type,
        headers={**base_headers, "Content-Length": str(total_len)},
    )

MIME_EXTENSIONS: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

AUDIO_MIME_EXTENSIONS: dict[str, str] = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
}


def validate_and_sniff_audio(
    *,
    content: bytes,
    declared_mime: str | None,
    max_size_bytes: int,
) -> tuple[str, str, int, str]:
    """Validate audio size, signature, and MIME for call recording ingestion."""
    size_bytes = len(content)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Downloaded call recording payload is empty.",
        )
    if size_bytes > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Call recording exceeds maximum allowed size of {max_size_bytes} bytes.",
        )

    detected_mime: str | None = None
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        detected_mime = "audio/wav"
    elif content.startswith(b"ID3") or (
        len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
    ):
        detected_mime = "audio/mpeg"
    elif content.startswith(b"OggS"):
        detected_mime = "audio/ogg"
    elif len(content) >= 12 and content[4:8] == b"ftyp":
        detected_mime = "audio/mp4"

    if detected_mime is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid call recording audio signature. Expected WAV, MP3, OGG, or M4A audio.",
        )

    if declared_mime:
        normalized = declared_mime.split(";")[0].strip().lower()
        if normalized == "audio/x-wav":
            normalized = "audio/wav"
        if normalized == "audio/mp3":
            normalized = "audio/mpeg"
        if (
            normalized in AUDIO_MIME_EXTENSIONS
            and normalized != detected_mime
            and not (normalized == "audio/wav" and detected_mime == "audio/wav")
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Recording Content-Type header mismatches actual audio payload.",
            )

    ext = AUDIO_MIME_EXTENSIONS[detected_mime]
    checksum = hashlib.sha256(content).hexdigest()
    return detected_mime, ext, size_bytes, checksum


def validate_and_sniff_image(
    *,
    content: bytes,
    declared_mime: str | None,
    settings: Settings,
) -> tuple[str, str, int, str]:
    """Validate file size, magic-byte signature, and MIME allowlist for image uploads."""
    size_bytes = len(content)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded image file is empty.",
        )
    if size_bytes > settings.max_upload_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=(
                f"File exceeds maximum allowed size of "
                f"{settings.max_upload_size_bytes} bytes."
            ),
        )

    detected_mime: str | None = None
    if content.startswith(b"\xff\xd8\xff"):
        detected_mime = "image/jpeg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        detected_mime = "image/png"
    elif len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        detected_mime = "image/webp"

    if detected_mime is None or detected_mime not in settings.allowed_image_mime_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid image file signature. Only JPEG, PNG, and WebP images are permitted.",
        )

    if declared_mime:
        normalized_declared = declared_mime.split(";")[0].strip().lower()
        if normalized_declared == "image/jpg":
            normalized_declared = "image/jpeg"
        if normalized_declared != detected_mime:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Declared Content-Type does not match actual image file signature.",
            )

    ext = MIME_EXTENSIONS[detected_mime]
    checksum = hashlib.sha256(content).hexdigest()
    return detected_mime, ext, size_bytes, checksum


class StorageBackend(ABC):
    """Abstract binary object storage backend."""

    backend_name: str

    @abstractmethod
    def save_bytes(
        self,
        *,
        company_id: uuid.UUID,
        category: str,
        extension: str,
        content: bytes,
    ) -> str:
        """Persist bytes under a generated object key and return the object key."""

    @abstractmethod
    def read_bytes(self, object_key: str) -> bytes:
        """Read bytes for an existing object key."""

    @abstractmethod
    def delete_object(self, object_key: str) -> None:
        """Remove an existing object if present."""


class LocalStorageBackend(StorageBackend):
    """Private filesystem storage scoped inside backend/storage/uploads."""

    backend_name = "local"

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, object_key: str) -> Path:
        candidate = (self.root / object_key).resolve()
        if not candidate.is_relative_to(self.root):
            raise ValueError("Invalid object key path traversal attempt.")
        return candidate

    def save_bytes(
        self,
        *,
        company_id: uuid.UUID,
        category: str,
        extension: str,
        content: bytes,
    ) -> str:
        safe_category = "".join(ch for ch in category if ch.isalnum() or ch in ("_", "-"))
        generated_name = f"{uuid.uuid4()}.{extension}"
        object_key = f"{company_id}/{safe_category}/{generated_name}"
        target = self._resolve_safe(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return object_key

    def read_bytes(self, object_key: str) -> bytes:
        target = self._resolve_safe(object_key)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file missing: {object_key}")
        return target.read_bytes()

    def delete_object(self, object_key: str) -> None:
        target = self._resolve_safe(object_key)
        if target.is_file():
            target.unlink()


class S3StorageBackend(StorageBackend):
    """Placeholder S3-compatible storage backend for future cloud integration."""

    backend_name = "s3"

    def save_bytes(
        self,
        *,
        company_id: uuid.UUID,
        category: str,
        extension: str,
        content: bytes,
    ) -> str:
        raise NotImplementedError(
            "S3 cloud storage adapter is not enabled in Phase 4 Step 1."
        )

    def read_bytes(self, object_key: str) -> bytes:
        raise NotImplementedError(
            "S3 cloud storage adapter is not enabled in Phase 4 Step 1."
        )

    def delete_object(self, object_key: str) -> None:
        raise NotImplementedError(
            "S3 cloud storage adapter is not enabled in Phase 4 Step 1."
        )


def get_storage_backend(settings: Settings) -> StorageBackend:
    """Factory returning the configured storage backend."""
    if settings.storage_backend.lower() == "local":
        return LocalStorageBackend(settings.local_storage_dir)
    if settings.storage_backend.lower() == "s3":
        return S3StorageBackend()
    raise ValueError(f"Unsupported storage_backend: {settings.storage_backend}")
