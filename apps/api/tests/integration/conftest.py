"""Fixtures for real-Postgres integration tests.

A throwaway database is created per test session, migrations are applied in a
subprocess as the owner role, tests seed through the owner connection and
assert through the application-role connection, then the database is dropped.
"""

from __future__ import annotations

import asyncio
import dataclasses
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vericourt.core.config import Settings
from vericourt.db.session import create_app_sessionmaker

API_DIR = Path(__file__).resolve().parents[2]
TEST_DB_PREFIX = "vericourt_test_"
DEV_PASSWORD = "vericourt_dev_only"
READONLY_PASSWORD = "vericourt_dev_only"


@dataclasses.dataclass(frozen=True)
class TestDatabase:
    db_name: str
    owner_url: str
    app_url: str


async def _run_admin_ddl(admin_url: URL, format_query: str, db_name: str) -> None:
    """Run CREATE/DROP DATABASE using server-side %I identifier quoting."""
    engine = create_async_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text(format_query), {"name": db_name})
            ddl = result.scalar_one()
            await conn.exec_driver_sql(ddl)
    finally:
        await engine.dispose()


def _run_alembic_subprocess(
    owner_url: str,
    app_url: str,
    *args: str,
) -> subprocess.CompletedProcess[str]:
    env = {
        "APP_ENV": "test",
        "DATABASE_URL": app_url,
        "MIGRATION_DATABASE_URL": owner_url,
        "REDIS_URL": "redis://localhost:6379/0",
        "APP_DB_PASSWORD": make_url(app_url).password or DEV_PASSWORD,
        "READONLY_DB_PASSWORD": READONLY_PASSWORD,
    }
    return subprocess.run(  # noqa: S603  # fixed interpreter and constant alembic args
        [sys.executable, "-m", "alembic", *args],
        cwd=API_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session")
def test_database() -> Iterator[TestDatabase]:
    settings = Settings(app_env="test", _env_file=None)
    if settings.migration_database_url is None:
        msg = "MIGRATION_DATABASE_URL is required for integration tests"
        raise RuntimeError(msg)

    owner_base = make_url(settings.migration_database_url.get_secret_value())
    app_base = make_url(settings.database_url.get_secret_value())
    db_name = f"{TEST_DB_PREFIX}{uuid.uuid4().hex[:12]}"
    owner_url = str(owner_base.set(database=db_name).render_as_string(hide_password=False))
    app_url = str(app_base.set(database=db_name).render_as_string(hide_password=False))
    admin_url = owner_base.set(database="postgres")

    asyncio.run(
        _run_admin_ddl(
            admin_url,
            "SELECT format('CREATE DATABASE %I', CAST(:name AS text))",
            db_name,
        )
    )
    try:
        result = _run_alembic_subprocess(owner_url, app_url, "upgrade", "head")
        if result.returncode != 0:
            msg = (
                "alembic upgrade head failed for throwaway test database:\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
            raise RuntimeError(msg)
        yield TestDatabase(db_name=db_name, owner_url=owner_url, app_url=app_url)
    finally:
        asyncio.run(
            _run_admin_ddl(
                admin_url,
                "SELECT format('DROP DATABASE IF EXISTS %I WITH (FORCE)', CAST(:name AS text))",
                db_name,
            )
        )


@pytest.fixture
def run_alembic(
    test_database: TestDatabase,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    def _run(*args: str) -> subprocess.CompletedProcess[str]:
        return _run_alembic_subprocess(
            test_database.owner_url,
            test_database.app_url,
            *args,
        )

    return _run


@pytest.fixture
async def owner_engine(test_database: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(test_database.owner_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def app_engine(test_database: TestDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(test_database.app_url, pool_pre_ping=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def app_sessionmaker(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_app_sessionmaker(app_engine)
