"""Alembic environment — owner URL comes from Settings, never alembic.ini."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from vericourt.cases import models as _cases_models  # noqa: F401
from vericourt.core.config import get_settings
from vericourt.db.base import Base
from vericourt.identity import models as _identity_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url_from_settings() -> str:
    """Return the owner/migration URL from Settings, never from alembic.ini."""
    settings = get_settings()
    if settings.migration_database_url is None:
        msg = (
            "MIGRATION_DATABASE_URL must be set to run Alembic migrations "
            "(the owner role URL; the API does not need it)"
        )
        raise RuntimeError(msg)
    return settings.migration_database_url.get_secret_value()


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without creating an Engine."""
    context.configure(
        url=get_url_from_settings(),
        target_metadata=target_metadata,
        compare_type=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        {"sqlalchemy.url": get_url_from_settings()},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using an async engine."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
