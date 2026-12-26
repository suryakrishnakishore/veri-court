"""Async engine/sessionmaker helpers and the single tenant-context transaction helper."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class TenantPrincipal(Protocol):
    """The only shape allowed to supply tenant context to a database transaction."""

    org_id: uuid.UUID


def create_app_engine(database_url: str) -> AsyncEngine:
    """Create the async engine for the application role."""
    return create_async_engine(database_url, pool_pre_ping=True, echo=False)


def create_app_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Create a session factory with no post-commit attribute expiry."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


def _org_id_from_principal(principal: object) -> uuid.UUID:
    org_id = getattr(principal, "org_id", None)
    if not isinstance(org_id, uuid.UUID):
        msg = "tenant transaction requires a principal-like object with a UUID org_id"
        raise TypeError(msg)
    return org_id


@asynccontextmanager
async def tenant_transaction(
    session_factory: async_sessionmaker[AsyncSession],
    principal: TenantPrincipal,
) -> AsyncIterator[AsyncSession]:
    """Begin one transaction and set transaction-local ``app.org_id`` from the principal.

    The org id comes only from the Principal-like argument, never from request
    data. ``set_config(..., true)`` makes the setting transaction-local, so it
    reverts when the transaction commits or rolls back and cannot leak through a
    pooled connection. Commits on clean exit and rolls back on exception.
    """
    org_id = _org_id_from_principal(principal)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("SELECT set_config('app.org_id', :org_id, true)"),
            {"org_id": str(org_id)},
        )
        yield session
