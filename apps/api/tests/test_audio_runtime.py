"""Runtime regressions exposed by real queued generation and private playback."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from app.core.celery_app import celery_app
from app.core.config import settings
from app.core.exceptions import AppException
from app.core.storage import S3StorageService


def test_standalone_audio_worker_loads_models_without_http_or_document_validation():
    script = """
import sys
sys.modules['defusedxml'] = None
from app.workers.model_registry import register_domain_models
register_domain_models()
from app.modules.admin.listening_service import run_audio_job
assert 'app.main' not in sys.modules
assert 'app.modules.admin.bank_package' not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).parents[1],
        env={**os.environ, "DATABASE_URL": "postgresql+asyncpg://test:test@localhost/test"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_audio_task_is_routed_separately_from_other_background_work():
    audio = celery_app.amqp.router.route({}, "tasks.run_listening_audio_job", args=["job-id"])
    ordinary = celery_app.amqp.router.route({}, "tasks.health_check", args=[])
    assert audio["queue"].name == "listening_audio"
    assert audio["routing_key"] == audio["queue"].routing_key == "listening_audio"
    assert ordinary["queue"].name == ordinary["queue"].routing_key == "celery"


def supabase_storage(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "test-only-service-key")
    storage = object.__new__(S3StorageService)
    storage.endpoint = "https://project.storage.supabase.co/storage/v1/s3"
    storage.bucket_name = "tef-private"
    storage.s3_client = Mock()
    return storage


def test_supabase_private_playback_uses_rest_signing_even_when_s3_signer_returns_a_url(monkeypatch):
    storage = supabase_storage(monkeypatch)
    storage.s3_client.generate_presigned_url.return_value = "https://invalid-s3-signature.test"
    requests = []

    def sign(method, url, *, content, headers, **kwargs):
        request = httpx.Request(method, url, headers=headers, content=content)
        assert not kwargs["follow_redirects"]
        requests.append(request)
        return httpx.Response(
            200,
            request=request,
            json={"signedURL": "/object/sign/tef-private/audio.wav?token=test"},
        )

    monkeypatch.setattr("httpx.request", sign)
    assert (
        storage.generate_presigned_url("audio.wav", 300)
        == "https://project.supabase.co/storage/v1/object/sign/tef-private/audio.wav?token=test"
    )
    assert json.loads(requests[0].content) == {"expiresIn": 300}
    storage.s3_client.generate_presigned_url.assert_not_called()


def test_supabase_signing_fails_closed_instead_of_returning_an_unusable_s3_url(monkeypatch):
    storage = supabase_storage(monkeypatch)
    monkeypatch.setattr("httpx.request", Mock(side_effect=OSError("Signing unavailable")))
    with pytest.raises(AppException) as error:
        storage.generate_presigned_url("audio.wav", 300)
    assert error.value.code == "STORAGE_SIGN_FAILED"
    storage.s3_client.generate_presigned_url.assert_not_called()


def test_managed_bucket_uses_private_rest_for_whole_lifecycle(monkeypatch):
    storage = supabase_storage(monkeypatch)
    clip = b"RIFF" + bytes(4) + b"WAVEfmt " + bytes(38)
    calls = []

    def rest(method, url, *, content, headers, **kwargs):
        request = httpx.Request(method, url, headers=headers, content=content)
        assert not kwargs["follow_redirects"]
        calls.append(request)
        if "/bucket/" in url:
            return httpx.Response(200, request=request, json={"id": "tef-private", "public": False})
        return httpx.Response(200, request=request, content=clip if method == "GET" else b"{}")

    monkeypatch.setattr("httpx.request", rest)
    storage.ensure_bucket_exists()
    assert storage.check_health()
    key = storage.upload_file(io.BytesIO(clip), "audio/wav", "speaking", ".wav")
    assert calls[-1].content == clip and str(calls[-1].url).endswith("/tef-private/" + key)
    assert storage.download_file(key) == clip
    assert "/object/authenticated/" in str(calls[-1].url)
    assert storage.delete_file(key)
    assert json.loads(calls[-1].content) == {"prefixes": [key]}
    assert [request.method for request in calls] == ["GET", "POST", "GET", "DELETE"]
    assert storage.s3_client.mock_calls == []


def test_storage_never_creates_bucket_on_auth_error(monkeypatch):
    from botocore.exceptions import ClientError

    storage = supabase_storage(monkeypatch)
    monkeypatch.setattr(
        "httpx.request",
        lambda method, url, **kw: httpx.Response(
            200, request=httpx.Request(method, url), json={"id": "tef-private", "public": True}
        ),
    )
    assert not storage.check_health()
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", None)
    for code in ["403", "SignatureDoesNotMatch", "404"]:
        storage.s3_client.head_bucket.side_effect = ClientError(
            {"Error": {"Code": code}}, "HeadBucket"
        )
        storage.ensure_bucket_exists()
        assert storage.s3_client.create_bucket.call_count == int(code == "404")
