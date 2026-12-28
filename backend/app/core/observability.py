"""Request ids, JSON logs, counters and security headers.

Plain ASGI, so streamed responses are not buffered.
"""

import json
import logging
import re
import time
import uuid
from collections import Counter

from fastapi import HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger("venturelens.access")

requests_total: Counter = Counter()
seconds_total: Counter = Counter()

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cache-control", b"no-store"),
]


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {"time": self.formatTime(record), "level": record.levelname, "logger": record.name,
                 "message": record.getMessage(), **getattr(record, "fields", {})}
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("venturelens")
    root.handlers, root.propagate = [handler], False
    root.setLevel(logging.INFO)


class BodyLimit:
    """Refuse oversized requests in the API itself, whatever proxy is or is not in front."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def _discard(self, receive, message: dict, seen: int = 0) -> bool:
        """True once the whole body has gone past. Gives up on anything absurdly large."""
        while message.get("more_body"):
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.max_bytes * 8:
                return False
        return True

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        too_large = HTTPException(413, "That request is too large")
        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > self.max_bytes:
            refusal = JSONResponse({"detail": too_large.detail}, status_code=413)
            # Read what is being sent and throw it away. Answering early and hanging up loses
            # the reply, and breaks the proxy's next request.
            if not await self._discard(receive, {"more_body": True}):
                refusal.headers["connection"] = "close"
            return await refusal(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > self.max_bytes:  # a chunked body that declared no length
                await self._discard(receive, message, seen)
                raise too_large
            return message

        await self.app(scope, counted, send)


class RequestContext:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        supplied = dict(scope["headers"]).get(b"x-request-id", b"").decode("latin-1")
        request_id = supplied if re.fullmatch(r"[\w-]{8,64}", supplied) else uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started, status = time.perf_counter(), 500

        async def tagged_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"] = [*message.get("headers", []), *SECURITY_HEADERS,
                                      (b"x-request-id", request_id.encode())]
            await send(message)

        try:
            await self.app(scope, receive, tagged_send)
        finally:
            elapsed = time.perf_counter() - started
            # The route template, not the raw path, keeps ids out of metric labels.
            route = getattr(scope.get("route"), "path", "unmatched")
            key = (scope["method"], route, status)
            requests_total[key] += 1
            seconds_total[key] += elapsed
            logger.info("request", extra={"fields": {
                "request_id": request_id, "method": scope["method"], "route": route,
                "status": status, "ms": round(elapsed * 1000, 1)}})


def render_metrics() -> str:
    lines = ["# TYPE http_requests_total counter", "# TYPE http_request_seconds_total counter"]
    for (method, route, status), count in sorted(requests_total.items()):
        labels = f'{{method="{method}",route="{route}",status="{status}"}}'
        lines.append(f"http_requests_total{labels} {count}")
        lines.append(f"http_request_seconds_total{labels} {seconds_total[(method, route, status)]:.4f}")
    return "\n".join(lines) + "\n"
