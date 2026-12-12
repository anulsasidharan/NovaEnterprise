"""
Rate-limit tests — covers P3-3.

We inject limit=3 and a fresh fakeredis per test so the test does not need to
send 120 real requests.  The RateLimitMiddleware.limit_override parameter exists
precisely for this purpose — it bypasses the @lru_cache settings without monkeypatching.
"""
import fakeredis
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.auth import router as auth_router
from backend.app.api.health import router as health_router
from backend.app.middleware.audit import AuditMiddleware
from backend.app.middleware.rate_limit import RateLimitMiddleware
from backend.app.middleware.request_context import RequestContextMiddleware


def _make_tight_app(limit: int = 3) -> FastAPI:
    """Build a fresh app with a low rate limit and isolated fakeredis."""
    fake_redis = fakeredis.FakeRedis(decode_responses=True)
    app = FastAPI(title="rate-limit-test")
    app.include_router(health_router)
    app.include_router(auth_router)
    app.add_middleware(RateLimitMiddleware, redis_client=fake_redis, limit=limit)
    app.add_middleware(AuditMiddleware)
    app.add_middleware(RequestContextMiddleware)
    return app


@pytest.fixture
def tight_client():
    with TestClient(_make_tight_app(limit=3), raise_server_exceptions=True) as c:
        yield c


def test_requests_within_limit_succeed(tight_client):
    for _ in range(3):
        resp = tight_client.get("/health/live")
        assert resp.status_code == 200


def test_request_over_limit_returns_429(tight_client):
    for _ in range(3):
        tight_client.get("/health/live")  # exhaust 3-request quota
    resp = tight_client.get("/health/live")
    assert resp.status_code == 429
    assert "detail" in resp.json()


def test_rate_limit_headers_present(tight_client):
    resp = tight_client.get("/health/live")
    assert "x-ratelimit-limit" in resp.headers
    assert "x-ratelimit-remaining" in resp.headers


def test_retry_after_header_on_429(tight_client):
    for _ in range(3):
        tight_client.get("/health/live")
    resp = tight_client.get("/health/live")
    assert resp.status_code == 429
    assert "retry-after" in resp.headers


def test_remaining_decrements(tight_client):
    r1 = tight_client.get("/health/live")
    r2 = tight_client.get("/health/live")
    rem1 = int(r1.headers["x-ratelimit-remaining"])
    rem2 = int(r2.headers["x-ratelimit-remaining"])
    assert rem2 < rem1


def test_rate_limit_does_not_affect_different_clients():
    """Two independent apps share no Redis state — each has its own limit."""
    c1 = TestClient(_make_tight_app(limit=1))
    c2 = TestClient(_make_tight_app(limit=1))
    c1.get("/health/live")  # exhaust c1
    resp = c2.get("/health/live")  # c2 is fresh
    assert resp.status_code == 200
