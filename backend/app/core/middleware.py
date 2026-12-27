from __future__ import annotations

import logging
import time
import uuid

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import settings
from app.core.exceptions import error_response
from app.core.metrics import record_http_request

logger = logging.getLogger("tomato.http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach request ID, enforce payload size cap, add security headers, and log requests."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id

        # Enforce request body size limit based on Content-Length header
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > settings.MAX_REQUEST_BODY_BYTES:
                    return error_response(
                        code="PAYLOAD_TOO_LARGE",
                        message=f"Request body exceeds maximum size of {settings.MAX_REQUEST_BODY_BYTES} bytes",
                        status_code=413,
                        request_id=request_id,
                    )
            except ValueError:
                return error_response(
                    code="BAD_REQUEST",
                    message="Invalid Content-Length header",
                    status_code=400,
                    request_id=request_id,
                )

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000.0
        record_http_request(request.method, request.url.path, response.status_code, duration_ms)

        # Security headers
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        logger.info(
            "%s %s -> %s (%.1fms) req=%s",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
