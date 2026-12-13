"""Aggregates all versioned routers under /api/v1."""

from fastapi import APIRouter

from app.api import auth, dashboard, documents, domain, graph, misc, research

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(research.router)
api_router.include_router(documents.router)
api_router.include_router(graph.router)
api_router.include_router(domain.router)
api_router.include_router(misc.router)
