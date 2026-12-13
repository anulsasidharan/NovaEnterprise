"""FastAPI application factory for the NovaEnterprise intelligence platform.

Run locally:  uvicorn app.main:app --reload --port 8001 --app-dir backend  (with PYTHONPATH=.;backend)
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.router import api_router
from app.core.config import settings
from app.core.logging import setup_logging
from app.core.observability import configure_langsmith, tracing_destination
from app.middleware.request_context import AuditMiddleware, RateLimitMiddleware, RequestIdMiddleware

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    setup_logging()
    if configure_langsmith():
        logger.info(
            "LangSmith tracing enabled (%s, endpoint=%s)", tracing_destination(), settings.langsmith_endpoint
        )
    from app.services.seed_service import bootstrap_demo_data

    await bootstrap_demo_data()
    logger.info(
        "%s ready (demo_mode=%s, llm=%s, graph=%s)",
        settings.app_name,
        settings.demo_mode,
        settings.llm_provider,
        settings.graph_store,
    )
    yield
    from agents.checkpointer import close_checkpointer

    await close_checkpointer()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Enterprise knowledge & decision intelligence platform (Vector RAG + Graph RAG + SQL + agents).",
        lifespan=lifespan,
    )
    app.add_middleware(AuditMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    )
    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_prefix)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error on %s", request.url.path)
        return JSONResponse({"detail": "internal server error"}, status_code=500)

    return app


app = create_app()
