"""Exercise the deployed storage adapter with a single disposable, silent WAV."""

import io
import wave

import httpx

from app.core.exceptions import AppException
from app.core.storage import StorageService, get_storage


def verify(storage: StorageService) -> None:
    if not storage.check_health():
        raise RuntimeError("Private bucket is unavailable")
    audio = io.BytesIO()
    with wave.open(audio, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(16000)
        clip.writeframes(bytes(3200))
    original = audio.getvalue()
    key = storage.upload_file(audio, "audio/wav", "checks/ephemeral", ".wav")
    try:
        if storage.download_file(key) != original:
            raise RuntimeError("Private download failed")
        signed = storage.generate_presigned_url(key, 60)
        with httpx.Client(timeout=12, follow_redirects=False) as client:
            result = client.get(signed)
            if result.status_code != 200 or result.content != original:
                raise RuntimeError("Signed replay failed")
            if client.get(signed.split("?", 1)[0]).status_code not in {400, 401, 403, 404}:
                raise RuntimeError("Unexpected unsigned response")
    finally:
        if not storage.delete_file(key):
            raise RuntimeError("Temporary file cleanup failed")
    # Signed replay can be cached. A fresh private download must fail after deletion.

    try:
        storage.download_file(key)
    except AppException as exc:
        cause = exc.__cause__
        response = getattr(cause, "response", {})
        if getattr(response, "status_code", None) in (400, 404) or (
            isinstance(response, dict)
            and response.get("Error", {}).get("Code") in ("404", "NoSuchKey")
        ):
            return
        raise
    raise RuntimeError("Temporary file still readable")


if __name__ == "__main__":
    try:
        verify(get_storage())
    except (AppException, RuntimeError, httpx.HTTPError, ValueError) as exc:
        # Never print the signed URL, credential headers or provider exception body.
        raise SystemExit(f"Storage verification failed ({type(exc).__name__})") from None
    print("Private storage verified: upload, download, signed access, unsigned denial, deletion")
