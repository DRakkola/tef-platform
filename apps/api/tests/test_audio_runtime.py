"""Runtime regressions exposed by real queued generation and private playback."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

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

    def sign(request, timeout):
        requests.append(request)
        return io.BytesIO(
            json.dumps({"signedURL": "/object/sign/tef-private/audio.wav?token=test"}).encode()
        )

    monkeypatch.setattr("urllib.request.urlopen", sign)
    assert (
        storage.generate_presigned_url("audio.wav", 300)
        == "https://project.supabase.co/storage/v1/object/sign/tef-private/audio.wav?token=test"
    )
    assert json.loads(requests[0].data) == {"expiresIn": 300}
    storage.s3_client.generate_presigned_url.assert_not_called()


def test_supabase_signing_fails_closed_instead_of_returning_an_unusable_s3_url(monkeypatch):
    storage = supabase_storage(monkeypatch)
    monkeypatch.setattr("urllib.request.urlopen", Mock(side_effect=OSError("Signing unavailable")))
    with pytest.raises(AppException) as error:
        storage.generate_presigned_url("audio.wav", 300)
    assert error.value.code == "STORAGE_SIGN_FAILED"
    storage.s3_client.generate_presigned_url.assert_not_called()
