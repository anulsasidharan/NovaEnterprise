"""
FastAPI application factory.

Middleware ordering (Starlette applies middleware in reverse add order, so last-added
is outermost — first to touch an incoming request):

  Incoming request path:
    RequestContextMiddleware  → stamps X-Request-ID on the request
    AuditMiddleware           → records mutating requests (after Request-ID is set)
    RateLimitMiddleware       → rejects over-quota requests before any route runs
    → route handler

  Outgoing response path (reverse):
    route handler
    → RateLimitMiddleware     → adds X-RateLimit-* headers
    → AuditMiddleware         → logs response status + duration
    → RequestContextMiddleware → copies X-Request-ID to response header

Result: every response (including 429s from rate limiter) carries X-Request-ID.
"""
from fastapi import FastAPI

from .api.auth import router as auth_router
from .api.browse import router as browse_router
from .api.documents import router as documents_router
from .api.health import router as health_router
from .api.research import router as research_router
from .middleware.audit import AuditMiddleware
from .middleware.rate_limit import RateLimitMiddleware
from .middleware.request_context import RequestContextMiddleware


def create_app() -> FastAPI:
    app = FastAPI(
        title="NovaEnterprise Research Platform",
        version="0.1.0",
        description=(
            "Enterprise Knowledge & Decision Intelligence — "
            "cited, verified answers from documents, databases and a knowledge graph."
        ),
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(browse_router)
    app.include_router(research_router)
    app.include_router(documents_router)

    # Middleware stack — last added = outermost (hits requests first).
    app.add_middleware(RateLimitMiddleware)       # innermost: enforce rate limits
    app.add_middleware(AuditMiddleware)           # middle: log mutating requests
    app.add_middleware(RequestContextMiddleware)  # outermost: stamp X-Request-ID

    return app


app = create_app()
