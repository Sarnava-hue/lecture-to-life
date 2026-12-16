"""Tag API responses and protect private data without buffering streamed files."""

import logging
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings

log = logging.getLogger(__name__)


class RequestContext:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = False

        async def respond(message: Message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "no-referrer"
                headers.setdefault("Cache-Control", "private, no-store")
                if message["status"] >= 500:
                    log.warning(
                        "request=%s route=%s status=%s",
                        request_id,
                        getattr(scope.get("route"), "path", "unknown"),
                        message["status"],
                    )
            await send(message)

        if scope["path"] == "/api/v1/lectures/upload":
            length = Headers(scope=scope).get("content-length", "")
            if length.isdecimal() and (
                # File, optional caption attachment and multipart headers.
                len(length) > 18 or int(length) > (settings.MAX_UPLOAD_SIZE_MB + 1) * 1024**2 + 8_000_000
            ):
                return await JSONResponse(
                    {"detail": f"Choose a file under {settings.MAX_UPLOAD_SIZE_MB} MB."},
                    status_code=413,
                )(scope, receive, respond)
        try:
            await self.app(scope, receive, respond)
        except Exception as exc:
            log.error(
                "request=%s route=%s error=%s",
                request_id,
                getattr(scope.get("route"), "path", "unknown"),
                type(exc).__name__,
            )
            if started or settings.ENVIRONMENT != "production":
                raise
            await JSONResponse(
                {"detail": "Unexpected problem. Retry or contact support."}, status_code=500
            )(scope, receive, respond)
