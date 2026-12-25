"""FastAPI app factory and lifespan."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

import redis.asyncio as redis
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import create_async_engine

from vericourt.api.health import router as health_router
from vericourt.api.middleware import add_middleware
from vericourt.core.config import Settings, get_settings
from vericourt.core.errors import setup_error_handlers
from vericourt.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create lazy DB/Redis clients on startup and dispose them on shutdown.

    Client construction does not open connections, so the app starts even when
    Postgres and Redis are down (readiness then reports 503).
    """
    settings = cast(Settings, app.state.settings)
    setup_logging(settings.log_level)

    engine = create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        echo=False,
    )
    redis_client = redis.from_url(
        settings.redis_url.get_secret_value(),
        decode_responses=True,
    )
    app.state.engine = engine
    app.state.redis = redis_client
    try:
        yield
    finally:
        await engine.dispose()
        await redis_client.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory."""
    resolved = settings if settings is not None else get_settings()
    setup_logging(resolved.log_level)

    app = FastAPI(
        title="VeriCourt",
        version=resolved.api_version,
        lifespan=lifespan,
    )
    app.state.settings = resolved

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID", "Authorization"],
        expose_headers=["X-Request-ID"],
        allow_credentials=False,
    )
    add_middleware(app)

    app.include_router(health_router)
    setup_error_handlers(app)
    return app


app = create_app()
