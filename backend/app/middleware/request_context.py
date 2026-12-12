"""
RequestContextMiddleware — stamps every request with a unique X-Request-ID.

If the caller supplies X-Request-ID in the request headers, that value is reused
(useful for distributed tracing across service boundaries). Otherwise a UUID v4
is generated here and echoed back in the response header.
"""
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response
