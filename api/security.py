from __future__ import annotations

import hashlib
import math
import os
import re
import secrets
import threading
import time
from collections import deque
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from config.settings import environment_flag, secret_is_configured


DEFAULT_REQUEST_BODY_BYTES = 32 * 1024
DEFAULT_RATE_LIMIT_REQUESTS = 12
DEFAULT_RATE_LIMIT_WINDOW_SECONDS = 60
DEFAULT_MAX_CONCURRENT_COACH_REQUESTS = 4
_CLIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9:.,_-]{1,120}$")


def bounded_environment_int(
    name: str,
    *,
    default: int,
    minimum: int,
    maximum: int,
) -> int:
    try:
        value = int(str(os.getenv(name, default)).strip())
    except (TypeError, ValueError):
        return default
    return min(max(value, minimum), maximum)


def public_demo_enabled() -> bool:
    return environment_flag("GYMCOACH_PUBLIC_DEMO", default=False)


def proxy_secret() -> str:
    return str(os.getenv("GYMCOACH_PROXY_SHARED_SECRET", "")).strip()


def proxy_is_configured() -> bool:
    return secret_is_configured(proxy_secret())


def proxy_request_authorized(supplied: str | None) -> bool:
    expected = proxy_secret()
    return bool(
        secret_is_configured(expected)
        and supplied
        and secrets.compare_digest(expected, str(supplied))
    )


def request_body_limit_bytes() -> int:
    return bounded_environment_int(
        "GYMCOACH_MAX_REQUEST_BODY_BYTES",
        default=DEFAULT_REQUEST_BODY_BYTES,
        minimum=4 * 1024,
        maximum=1024 * 1024,
    )


def rate_limit_requests() -> int:
    return bounded_environment_int(
        "GYMCOACH_RATE_LIMIT_REQUESTS",
        default=DEFAULT_RATE_LIMIT_REQUESTS,
        minimum=1,
        maximum=1_000,
    )


def rate_limit_window_seconds() -> int:
    return bounded_environment_int(
        "GYMCOACH_RATE_LIMIT_WINDOW_SECONDS",
        default=DEFAULT_RATE_LIMIT_WINDOW_SECONDS,
        minimum=10,
        maximum=3_600,
    )


def max_concurrent_coach_requests() -> int:
    return bounded_environment_int(
        "GYMCOACH_MAX_CONCURRENT_REQUESTS",
        default=DEFAULT_MAX_CONCURRENT_COACH_REQUESTS,
        minimum=1,
        maximum=32,
    )


def valid_http_origin(value: str, *, allow_local: bool) -> bool:
    cleaned = str(value or "").strip()
    if not cleaned or cleaned == "*":
        return False
    try:
        parsed = urlsplit(cleaned)
        _ = parsed.port
    except (TypeError, ValueError):
        return False
    if (
        parsed.scheme.casefold() not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        return False
    is_local = parsed.hostname.casefold() in {"localhost", "127.0.0.1", "::1"}
    if is_local:
        return allow_local and parsed.scheme.casefold() == "http"
    return parsed.scheme.casefold() == "https"


def client_rate_key(
    *,
    direct_client: str,
    forwarded_client: str | None,
    trust_forwarded: bool,
) -> str:
    candidate = str(direct_client or "unknown").strip()
    if trust_forwarded and forwarded_client:
        first = str(forwarded_client).split(",", 1)[0].strip()
        if _CLIENT_ID_PATTERN.fullmatch(first):
            candidate = first
    if not _CLIENT_ID_PATTERN.fullmatch(candidate):
        candidate = "unknown"
    return hashlib.sha256(candidate.encode("utf-8")).hexdigest()


class SlidingWindowRateLimiter:
    """Small single-process limiter suitable for a scholarship demo.

    Production deployments should still enable platform-edge abuse controls.
    Client identifiers are hashed before they are stored in memory.
    """

    def __init__(self, *, requests: int, window_seconds: int) -> None:
        self.requests = requests
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, *, now: float | None = None) -> tuple[bool, int]:
        timestamp = time.monotonic() if now is None else float(now)
        cutoff = timestamp - self.window_seconds
        with self._lock:
            events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= self.requests:
                retry_after = max(1, math.ceil(events[0] + self.window_seconds - timestamp))
                return False, retry_after
            events.append(timestamp)
            if len(self._events) > 10_000:
                self._events = {
                    item_key: item_events
                    for item_key, item_events in self._events.items()
                    if item_events and item_events[-1] > cutoff
                }
            return True, 0


class RequestBodyLimitMiddleware:
    """Reject oversized HTTP bodies, including chunked bodies, before parsing."""

    def __init__(self, app: ASGIApp, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={"detail": "The request body is too large."},
            headers={"Cache-Control": "no-store"},
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").casefold(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        content_length = headers.get("content-length")
        if content_length:
            try:
                declared_length = int(content_length)
                if declared_length < 0:
                    raise ValueError
                if declared_length > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
            except ValueError:
                response = JSONResponse(
                    status_code=400,
                    content={"detail": "The Content-Length header is invalid."},
                    headers={"Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
                return

        body = bytearray()
        while True:
            message = await receive()
            if message["type"] != "http.request":
                pending: Message | None = message

                async def replay_pending() -> Message:
                    nonlocal pending
                    if pending is not None:
                        current = pending
                        pending = None
                        return current
                    return await receive()

                await self.app(scope, replay_pending, send)
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                await self._reject(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay_receive() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {
                    "type": "http.request",
                    "body": bytes(body),
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay_receive, send)


__all__ = [
    "RequestBodyLimitMiddleware",
    "SlidingWindowRateLimiter",
    "client_rate_key",
    "max_concurrent_coach_requests",
    "proxy_is_configured",
    "proxy_request_authorized",
    "public_demo_enabled",
    "rate_limit_requests",
    "rate_limit_window_seconds",
    "request_body_limit_bytes",
    "valid_http_origin",
]
