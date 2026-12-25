"""Pure ASGI middleware for request ID handling and access logging."""

from __future__ import annotations

import re
import time
import uuid
from typing import cast

import structlog
from fastapi import FastAPI
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = structlog.get_logger()
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def validate_request_id(raw_id: str | None) -> str:
    """Accept an inbound X-Request-ID only if it matches ^[A-Za-z0-9-]{8,64}$,
    otherwise generate a UUID4."""
    if raw_id is not None and _REQUEST_ID_RE.fullmatch(raw_id):
        return raw_id
    return str(uuid.uuid4())


def _header_value(scope: Scope, name: bytes) -> str | None:
    raw_headers = cast(list[tuple[bytes, bytes]], scope.get("headers", []))
    for key, value in raw_headers:
        if key.lower() == name:
            return value.decode("latin-1")
    return None


def _replace_header(headers: list[tuple[bytes, bytes]], name: bytes, value: str) -> None:
    headers[:] = [(k, v) for (k, v) in headers if k.lower() != name]
    headers.append((name, value.encode("ascii")))


class RequestIDMiddleware:
    """Pure ASGI middleware that validates/echoes X-Request-ID and logs access."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        raw_id = _header_value(scope, b"x-request-id")
        request_id = validate_request_id(raw_id)

        state = cast(dict[str, object], scope.setdefault("state", {}))
        state["request_id"] = request_id

        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = cast(int, message["status"])
                headers = list(cast(list[tuple[bytes, bytes]], message.get("headers", [])))
                _replace_header(headers, b"x-request-id", request_id)
                message["headers"] = headers
            await send(message)

        method = cast(str, scope["method"])
        path = cast(str, scope["path"])
        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "request_completed",
                method=method,
                path=path,
                status_code=status_code,
                duration_ms=duration_ms,
            )
            structlog.contextvars.clear_contextvars()


def add_middleware(app: FastAPI) -> None:
    """Add the pure ASGI request-ID middleware."""
    app.add_middleware(RequestIDMiddleware)
