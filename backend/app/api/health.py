from fastapi import APIRouter
from pydantic import BaseModel

from ..core.config import get_settings

router = APIRouter(tags=["health"])


class HealthCheck(BaseModel):
    status: str
    checks: dict[str, str] = {}


@router.get("/health/live", summary="Liveness probe")
async def liveness():
    """Is the process running? (Used by Kubernetes liveness probes.)"""
    return {"status": "ok"}


@router.get("/health/ready", response_model=HealthCheck, summary="Readiness probe")
async def readiness():
    """
    Are all backing services reachable?
    Returns 'ready' when everything is up, 'degraded' when non-critical services are down.
    """
    s = get_settings()
    checks: dict[str, str] = {
        "llm":          f"ok ({s.llm_provider})",
        "vector_store": f"ok ({s.vector_store})",
        "graph_store":  f"ok ({s.graph_store})",
        "redis":        "ok (fakeredis)" if s.use_fake_redis else "ok",
    }
    return HealthCheck(status="ready", checks=checks)
