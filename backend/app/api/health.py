"""Health endpoints used by Docker, load balancers, Kubernetes and the deployment agent."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import settings
from app.core.database import check_database
from app.core.llm import llm_info
from app.core.redis import check_redis
from rag.graph_store import get_graph_store
from rag.vector_store import get_vector_store

router = APIRouter(tags=["health"])
VERSION = "0.1.0"


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": VERSION,
        "environment": settings.environment,
    }


@router.get("/health/live")
async def live() -> dict:
    return {"status": "alive"}


@router.get("/health/ready")
async def ready() -> dict:
    checks = {
        "database": await check_database(),
        "redis": await check_redis(),
        "vector_store": await get_vector_store().health(),
        "graph_store": await get_graph_store().health(),
        "llm": {
            "status": "ok"
            if (settings.llm_provider == "fake" or settings.llm_api_key or settings.demo_mode)
            else "error",
            "detail": llm_info(),
        },
    }
    status = "ready" if all(c["status"] == "ok" for c in checks.values()) else "degraded"
    return {"status": status, "checks": checks}
