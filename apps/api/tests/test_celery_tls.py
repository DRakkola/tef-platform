"""Production Redis TLS must initialize before any task can be dispatched."""

import ssl

import pytest
from celery import Celery
from redis.connection import SSLConnection

from app.core.celery_app import redis_tls_options


@pytest.mark.parametrize("url", ["redis://localhost:6379/1", "memory://"])
def test_local_transports_do_not_receive_redis_tls_options(url):
    assert redis_tls_options(url) is None


@pytest.mark.parametrize(
    "url",
    [
        "rediss://default:placeholder@redis.example.test:6379/0",
        "rediss://default:placeholder@redis.example.test:6379/0?ssl_cert_reqs=required",
    ],
)
def test_tls_broker_and_result_backend_initialize_with_certificate_verification(url):
    app = Celery("tls-regression", broker=url, backend=url, set_as_current=False)
    app.conf.update(
        broker_use_ssl=redis_tls_options(url),
        redis_backend_use_ssl=redis_tls_options(url),
    )
    # Construct both clients without connecting. The unconfigured backend raises
    # the exact ValueError observed in the Render worker before dispatch.
    assert app.backend.connparams["connection_class"] is SSLConnection
    assert app.backend.connparams["ssl_cert_reqs"] == ssl.CERT_REQUIRED
    assert app.backend.connparams["ssl_check_hostname"] is True
    with app.connection_for_write() as connection:
        assert connection.ssl["ssl_cert_reqs"] == ssl.CERT_REQUIRED
    app.close()
