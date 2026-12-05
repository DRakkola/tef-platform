"""Pure upload validation shared by storage and offline bank preparation."""

from typing import BinaryIO

from app.core.exceptions import AppException

# Security constants for file storage
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_PRESIGNED_URL_EXPIRY_SECONDS = 3600  # 1 hour
ALLOWED_MIME_TYPES = {
    "text/plain",
    "application/pdf",
    "audio/webm",
    "audio/ogg",
    "audio/wav",
    "audio/mpeg",
    "audio/mp4",
    "application/json",
    "image/png",
    "image/jpeg",
    "image/svg+xml",
}

# Binary magic signatures for content-type verification
MAGIC_SIGNATURES: dict[str, list[bytes]] = {
    "application/pdf": [b"%PDF"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "image/jpeg": [b"\xff\xd8\xff"],
    "audio/wav": [b"RIFF"],
    "audio/ogg": [b"OggS"],
    "audio/webm": [b"\x1a\x45\xdf\xa3"],
    "audio/mpeg": [b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"],
}


def validate_magic_bytes(file_obj: BinaryIO, content_type: str) -> None:
    """Sniffs file header bytes to confirm format matches declared MIME type."""
    normalized = content_type.lower().split(";")[0].strip()
    if normalized == "audio/mp4":
        sample = file_obj.read(32)
        file_obj.seek(0)
        if len(sample) < 12 or sample[4:8] != b"ftyp":
            raise AppException("File is not an MP4 container", "MIME_SPOOFING_DETECTED", 415)
        return
    if normalized == "image/webp":
        sample = file_obj.read(12)
        file_obj.seek(0)
        if not sample.startswith(b"RIFF") or sample[8:] != b"WEBP":
            raise AppException("File is not a WebP image", "MIME_SPOOFING_DETECTED", 415)
        return
    if normalized == "image/svg+xml":
        from app.core.svg import validate_svg

        try:
            content = file_obj.read(MAX_FILE_SIZE_BYTES + 1)
            if len(content) > MAX_FILE_SIZE_BYTES:
                raise ValueError("SVG exceeds upload limit")
            validate_svg(content)
        except ValueError as exc:
            raise AppException("Invalid or unsafe SVG", "CORRUPTED_FILE_CONTENT", 415) from exc
        finally:
            file_obj.seek(0)
        return
    expected_signatures = MAGIC_SIGNATURES.get(normalized)
    if not expected_signatures:
        # text/plain and application/json: verify utf-8 decode
        if normalized in ("text/plain", "application/json"):
            sample = file_obj.read(1024)
            file_obj.seek(0)
            try:
                sample.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise AppException(
                    message="File content contains invalid characters for declared text type",
                    code="CORRUPTED_FILE_CONTENT",
                    status_code=415,
                ) from exc
        return

    sample = file_obj.read(32)
    file_obj.seek(0)
    if not any(sample.startswith(sig) for sig in expected_signatures):
        # Fallback for MP4 / WebM containers with variable offsets
        if normalized in ("audio/mp4", "video/mp4") and b"ftyp" in sample:
            return
        raise AppException(
            message=f"File binary signature does not match declared type '{content_type}'",
            code="MIME_SPOOFING_DETECTED",
            status_code=415,
        )
