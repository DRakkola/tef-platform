"""Regression checks for the private release on a self-hosted Supabase network."""

import os
from unittest.mock import Mock

import httpx
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, text

from app.cli import private_release
from app.core.config import Settings, settings
from app.core.storage import S3StorageService


def private_settings(**overrides):
    values = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://db/private",
        "REDIS_URL": "redis://cache:6379",
        "SECRET_KEY": "a" * 40,
        "SUPABASE_URL": "http://tef-gateway:8000",
        "SUPABASE_PUBLIC_URL": "https://tef.example.com",
        "SUPABASE_ANON_KEY": "test-public",
        "SUPABASE_SERVICE_ROLE_KEY": "test-role",
        "STORAGE_PROVIDER": "supabase",
        "CORS_ORIGINS": ["https://tef.example.com"],
    }
    return Settings(_env_file=None, **(values | overrides))


def test_private_urls_and_origins():
    cfg = private_settings()
    assert cfg.CORS_ORIGIN_REGEX is None
    assert cfg.cookie_secure
    assert cfg.supabase_jwks_endpoint == "http://tef-gateway:8000/auth/v1/.well-known/jwks.json"
    for invalid in (
        {"SUPABASE_URL": "http://untrusted.example"},
        {"SUPABASE_PUBLIC_URL": "http://tef.example.com"},
        {"SUPABASE_PUBLIC_URL": None},
        {"SUPABASE_SERVICE_ROLE_KEY": ""},
        {"SUPABASE_ANON_KEY": ""},
    ):
        with pytest.raises(ValidationError):
            private_settings(**invalid)


def test_signed_url_uses_browser_origin_without_leaking_internal_keys(monkeypatch):
    cfg = private_settings()
    monkeypatch.setattr("app.core.storage.settings", cfg)
    storage = object.__new__(S3StorageService)
    storage.endpoint = "http://tef-gateway:8000/storage/v1/s3"
    storage.bucket_name = "private"
    signed = "/object/sign/private/a.mp3?token=ephemeral"
    request = Mock(
        return_value=httpx.Response(
            200, request=httpx.Request("POST", "https://example.com"), json={"signedURL": signed}
        )
    )
    monkeypatch.setattr(httpx, "request", request)
    assert storage.generate_presigned_url("a.mp3") == "https://tef.example.com/storage/v1" + signed
    assert (
        request.call_args.args[1] == "http://tef-gateway:8000/storage/v1/object/sign/private/a.mp3"
    )
    assert request.call_args.kwargs["follow_redirects"] is False
    assert request.call_args.kwargs["headers"]["apikey"] == cfg.SUPABASE_SERVICE_ROLE_KEY


def test_provider_selection_ignores_misleading_hostnames(monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_URL", "https://example.com")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "test-role")
    storage = object.__new__(S3StorageService)
    storage.endpoint = "https://supabase.co.example.com/storage/v1/s3"
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "auto")
    assert not storage._is_supabase
    storage.endpoint = "https://project.storage.supabase.co/storage/v1/s3"
    assert storage._is_supabase
    monkeypatch.setattr(settings, "STORAGE_PROVIDER", "s3")
    assert not storage._is_supabase


def test_private_runtime_refuses_missing_or_privileged_configuration(monkeypatch, tmp_path):
    monkeypatch.setattr(private_release, "RUNTIME", tmp_path)
    with pytest.raises(SystemExit, match="credential file"):
        private_release.main("api")
    env = tmp_path / "runtime.env"
    env.write_text(
        "SECRET_KEY=example\nDATABASE_URL=db\nREDIS_URL=cache\nDIRECT_DATABASE_URL=admin\n"
    )
    os.chmod(env, 0o600)
    with pytest.raises(SystemExit, match="Migration credentials"):
        private_release.main("worker")


def test_private_release_requires_database_at_image_heads():
    scripts = ScriptDirectory.from_config(Config("alembic.ini"))
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        with pytest.raises(SystemExit, match="Database revision"):
            private_release.check_schema(connection)
        connection.exec_driver_sql("CREATE TABLE alembic_version (version_num TEXT PRIMARY KEY)")
        connection.exec_driver_sql("INSERT INTO alembic_version VALUES ('0072_diagnostic_format')")
        with pytest.raises(SystemExit, match="0072_diagnostic_format"):
            private_release.check_schema(connection)
        connection.exec_driver_sql("DELETE FROM alembic_version")
        connection.execute(
            text("INSERT INTO alembic_version VALUES (:revision)"),
            [{"revision": head} for head in scripts.get_heads()],
        )
        private_release.check_schema(connection)


def test_release_without_fcntl_fails_closed_for_beat(monkeypatch):
    import runpy
    import sys

    monkeypatch.setitem(sys.modules, "fcntl", None)
    release = runpy.run_path(private_release.__file__)
    for role in ("beat", "check-beat"):
        with pytest.raises(SystemExit, match="fcntl"):
            release["main"](role)
