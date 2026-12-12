"""
Root conftest — shared fixtures for all test modules.

Provides:
  app         — the FastAPI application (session-scoped)
  client      — a synchronous TestClient (session-scoped)
  *_token     — pre-minted JWT for each demo role (function-scoped, cheap)
"""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app


@pytest.fixture(scope="session")
def app():
    return create_app()


@pytest.fixture(scope="session")
def client(app):
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


@pytest.fixture
def viewer_token(client) -> str:
    resp = client.get("/api/v1/auth/demo-token/viewer")
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.fixture
def analyst_token(client) -> str:
    resp = client.get("/api/v1/auth/demo-token/analyst")
    assert resp.status_code == 200
    return resp.json()["access_token"]


@pytest.fixture
def admin_token(client) -> str:
    resp = client.get("/api/v1/auth/demo-token/admin")
    assert resp.status_code == 200
    return resp.json()["access_token"]
