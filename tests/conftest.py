"""Test configuration.

TEACHING POINT: the whole suite runs offline - fake LLM, fake embeddings,
in-memory vector store, in-memory graph store, fakeredis, a temporary SQLite
database. Environment variables MUST be set before `app` is imported.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

_TMP = Path(tempfile.gettempdir()) / f"nova-tests-{uuid.uuid4().hex[:8]}"
_TMP.mkdir(parents=True, exist_ok=True)
_PROJECT_ROOT = Path(__file__).resolve().parents[1]

os.environ.update(
    {
        "DEMO_MODE": "true",
        "ENVIRONMENT": "test",
        "LLM_PROVIDER": "fake",
        "EMBEDDING_PROVIDER": "fake",
        "VECTOR_STORE": "memory",
        "GRAPH_STORE": "memory",
        "USE_FAKE_REDIS": "true",
        "REDIS_URL": "",
        "DATABASE_URL": f"sqlite+aiosqlite:///{(_TMP / 'test.db').as_posix()}",
        "CHECKPOINT_DB_PATH": ":memory:",
        "SAMPLE_DATA_DIR": str(_PROJECT_ROOT / "sample_data"),
        "LOG_LEVEL": "WARNING",
        "RATE_LIMIT_PER_MINUTE": "100000",
        "JWT_SECRET": "test-secret-not-for-production-0123456789abcdef",
    }
)

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402

from app.core.security import DEMO_USERS, create_access_token  # noqa: E402
from app.main import app  # noqa: E402
from app.services.seed_service import bootstrap_demo_data  # noqa: E402

CANONICAL_QUESTION = (
    "Which customers were impacted by the Payments API last quarter, what incidents occurred, "
    "which teams own those services, and what decisions were taken to prevent recurrence?"
)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _bootstrap():
    await bootstrap_demo_data()
    yield


@pytest_asyncio.fixture
async def client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def _headers(role: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(DEMO_USERS[role])}"}


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return _headers("admin")


@pytest.fixture
def analyst_headers() -> dict[str, str]:
    return _headers("analyst")


@pytest.fixture
def viewer_headers() -> dict[str, str]:
    return _headers("viewer")


@pytest.fixture
def canonical_question() -> str:
    return CANONICAL_QUESTION
