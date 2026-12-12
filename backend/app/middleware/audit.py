"""
AuditMiddleware — structured log entry for every mutating request.

Only POST / PUT / PATCH / DELETE requests are audited (read-only GET / HEAD / OPTIONS
are excluded to keep audit logs focused on state changes).

Each entry records:
  - request_id (from RequestContextMiddleware, which runs before this)
  - HTTP method and path
  - HTTP response status code
  - wall-clock duration in milliseconds

In later phases this middleware will also extract the authenticated user from the JWT
and write the entry to the `audit_events` database table (via AuditRepository).
For Phase 3 it logs to stdout so the full record is visible in development.
"""
import time

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from ..core.logging import get_logger

_logger = get_logger("audit")

_AUDITED_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method not in _AUDITED_METHODS:
            return await call_next(request)

        start = time.monotonic()
        response = await call_next(request)
        duration_ms = int((time.monotonic() - start) * 1000)

        _logger.info(
            "request audited",
            extra={
                "request_id": getattr(request.state, "request_id", "unknown"),
                "method": request.method,
                "path": str(request.url.path),
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response
