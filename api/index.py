"""Vercel catch-all and local ASGI entrypoint for the GymCoachAI API."""

from __future__ import annotations

import asyncio
import logging
import math
import os
import secrets
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from api.schemas import CoachRequest, CoachResponse, HealthResponse
from api.security import (
    RequestBodyLimitMiddleware,
    SlidingWindowRateLimiter,
    client_rate_key,
    max_concurrent_coach_requests,
    proxy_is_configured,
    proxy_request_authorized,
    public_demo_enabled,
    rate_limit_requests,
    rate_limit_window_seconds,
    request_body_limit_bytes,
    valid_http_origin,
)
from api.service import coach_response, health_response
from config.settings import APP_NAME, APP_VERSION


_logger = logging.getLogger(__name__)
_DEFAULT_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def _allowed_origins() -> list[str]:
    configured = os.getenv("GYMCOACH_CORS_ORIGINS", "")
    values = [value.strip() for value in configured.split(",") if value.strip()]
    if not values and not public_demo_enabled():
        return list(_DEFAULT_ORIGINS)
    if not values:
        raise RuntimeError(
            "GYMCOACH_CORS_ORIGINS is required in public demo mode."
        )
    allow_local = not public_demo_enabled()
    if not all(valid_http_origin(value, allow_local=allow_local) for value in values):
        raise RuntimeError(
            "GYMCOACH_CORS_ORIGINS contains an unsafe or invalid origin."
        )
    return values


def _request_timeout_seconds() -> float:
    try:
        value = float(os.getenv("GYMCOACH_API_TIMEOUT_SECONDS", "50"))
    except ValueError:
        return 50.0
    if not math.isfinite(value):
        return 50.0
    return min(max(value, 10.0), 180.0)


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if public_demo_enabled() and not proxy_is_configured():
        raise RuntimeError(
            "Public demo mode requires a server-only proxy shared secret."
        )
    _logger.info("Starting %s API %s.", APP_NAME, APP_VERSION)
    yield


app = FastAPI(
    title=f"{APP_NAME} API",
    version=APP_VERSION,
    docs_url=None if public_demo_enabled() else "/docs",
    redoc_url=None,
    lifespan=_lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)
app.add_middleware(
    RequestBodyLimitMiddleware,
    max_bytes=request_body_limit_bytes(),
)

_coach_semaphore = asyncio.BoundedSemaphore(max_concurrent_coach_requests())
_rate_limiter = SlidingWindowRateLimiter(
    requests=rate_limit_requests(),
    window_seconds=rate_limit_window_seconds(),
)


@app.middleware("http")
async def _response_security_headers(
    request: Request,
    call_next,
):
    try:
        response = await call_next(request)
    except Exception as error:
        request_id = secrets.token_hex(6)
        _logger.error(
            "Unhandled API request failure (request_id=%s category=%s).",
            request_id,
            type(error).__name__,
        )
        response = JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "The coaching service failed safely. Please try again.",
                "request_id": request_id,
            },
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@app.get("/api/v1/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse.model_validate(health_response())


@app.get(
    "/api/v1/readiness",
    response_model=HealthResponse,
    include_in_schema=False,
)
async def readiness(request: Request) -> HealthResponse | JSONResponse:
    """Health used by the trusted Next.js proxy.

    The public health route remains non-secret. This route additionally proves
    that the server-to-server proxy credential is configured consistently.
    """

    if public_demo_enabled() and not proxy_request_authorized(
        request.headers.get("x-gymcoach-proxy-token")
    ):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "The readiness request was not authorized."},
            headers={"Cache-Control": "no-store"},
        )
    return HealthResponse.model_validate(health_response())


def _release_background_worker(task: asyncio.Task[object]) -> None:
    try:
        task.exception()
    except (asyncio.CancelledError, Exception):
        pass
    _coach_semaphore.release()


@app.post("/api/v1/coach", response_model=CoachResponse)
async def coach(
    payload: CoachRequest,
    request: Request,
) -> CoachResponse | JSONResponse:
    supplied_proxy_secret = request.headers.get("x-gymcoach-proxy-token")
    proxy_authorized = proxy_request_authorized(supplied_proxy_secret)
    if public_demo_enabled() and not proxy_authorized:
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "The coaching request was not authorized."},
            headers={"Cache-Control": "no-store"},
        )

    if public_demo_enabled():
        direct_client = request.client.host if request.client else "unknown"
        key = client_rate_key(
            direct_client=direct_client,
            forwarded_client=request.headers.get("x-gymcoach-client-id"),
            trust_forwarded=proxy_authorized,
        )
        allowed, retry_after = _rate_limiter.check(key)
        if not allowed:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "detail": (
                        "Too many coaching requests. Please wait before trying again."
                    )
                },
                headers={
                    "Cache-Control": "no-store",
                    "Retry-After": str(retry_after),
                },
            )

    try:
        await asyncio.wait_for(_coach_semaphore.acquire(), timeout=0.1)
    except TimeoutError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": (
                    "The coach is handling its safe request limit. "
                    "Please try again shortly."
                )
            },
            headers={"Cache-Control": "no-store", "Retry-After": "2"},
        )

    profile = payload.profile.model_dump() if payload.profile is not None else None
    recent_messages = [message.model_dump() for message in payload.recent_messages]
    worker = asyncio.create_task(
        run_in_threadpool(
            coach_response,
            question=payload.question,
            profile=profile,
            workout_plan_summary=payload.workout_plan_summary,
            recent_messages=recent_messages,
        )
    )
    release_immediately = True
    try:
        result = await asyncio.wait_for(
            asyncio.shield(worker),
            timeout=_request_timeout_seconds(),
        )
    except TimeoutError:
        release_immediately = False
        worker.add_done_callback(_release_background_worker)
        return CoachResponse(
            answer=(
                "The coach took too long to respond. No profile or workout data "
                "was changed. Please try a shorter question in a moment."
            ),
            route="error",
            safety_level="standard",
            safety_categories=[],
            sources=[],
            error="Coach request timed out safely.",
        )
    except asyncio.CancelledError:
        release_immediately = False
        worker.add_done_callback(_release_background_worker)
        raise
    finally:
        if release_immediately:
            _coach_semaphore.release()
    return CoachResponse.model_validate(result)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {
        "service": f"{APP_NAME} API",
        "version": APP_VERSION,
        "health": "/api/v1/health",
    }
