"""Health check endpoints.

- GET /health -> {"status":"ok"}; no dependencies.
- GET /health/ready checks Postgres (SELECT 1) and Redis (PING) concurrently,
  each bounded by settings.health_check_timeout_seconds.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Annotated, cast

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from vericourt.api.schemas import CheckStatus, HealthResponse, NotReadyResponse, ReadyResponse
from vericourt.core.config import Settings, get_settings

logger = structlog.get_logger()

CheckFn = Callable[[], Awaitable[None]]

router = APIRouter(tags=["health"])


async def _run_check(
    name: str,
    awaitable: Awaitable[None],
    timeout: float,  # noqa: ASYNC109  # wait_for is the explicit bounded-timeout design
) -> CheckStatus:
    """Run one readiness probe with a bounded timeout.

    Logs only the check name and exception class name — never hosts, URLs or
    connection strings.
    """
    try:
        await asyncio.wait_for(awaitable, timeout=timeout)
        return "ok"
    except TimeoutError:
        logger.warning("health_check_timeout", check=name)
        return "timeout"
    except Exception as exc:  # noqa: BLE001  # any probe failure maps to a status
        logger.warning("health_check_failed", check=name, exc_type=type(exc).__name__)
        return "failed"


def check_postgres(request: Request) -> CheckFn:
    """Dependency returning a Postgres probe callable (overridable in tests)."""
    engine = cast(AsyncEngine, request.app.state.engine)

    async def probe() -> None:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))

    return probe


def check_redis(request: Request) -> CheckFn:
    """Dependency returning a Redis probe callable (overridable in tests)."""
    client = cast(Redis, request.app.state.redis)

    async def probe() -> None:
        pong = await client.ping()
        if not pong:
            msg = "Redis PING did not return a truthy reply"
            raise RuntimeError(msg)

    return probe


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health() -> HealthResponse:
    """Liveness check with no dependencies. Always returns 200."""
    return HealthResponse()


@router.get(
    "/health/ready",
    response_model=ReadyResponse,
    summary="Readiness check",
    responses={503: {"model": NotReadyResponse}},
)
async def ready(
    postgres_probe: Annotated[CheckFn, Depends(check_postgres)],
    redis_probe: Annotated[CheckFn, Depends(check_redis)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> JSONResponse:
    """Readiness check: Postgres and Redis concurrently, each bounded by timeout."""
    timeout = settings.health_check_timeout_seconds
    results = await asyncio.gather(
        _run_check("postgres", postgres_probe(), timeout),
        _run_check("redis", redis_probe(), timeout),
    )
    checks: dict[str, CheckStatus] = {
        "postgres": results[0],
        "redis": results[1],
    }
    if all(status == "ok" for status in checks.values()):
        ready_payload = ReadyResponse(checks=checks)
        return JSONResponse(status_code=200, content=ready_payload.model_dump())
    not_ready_payload = NotReadyResponse(checks=checks)
    return JSONResponse(status_code=503, content=not_ready_payload.model_dump())
