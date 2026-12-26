"""Migration, role-flag and schema-level integration tests."""

from __future__ import annotations

import subprocess

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration


def _assert_alembic_ok(result: subprocess.CompletedProcess[str]) -> None:
    assert result.returncode == 0, (
        f"alembic failed ({result.returncode})\nstdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )


async def _scalar(engine: AsyncEngine, sql: str) -> object:
    async with engine.connect() as conn:
        return (await conn.execute(text(sql))).scalar_one()


async def test_migration_round_trip_upgrade_downgrade_upgrade(
    run_alembic,
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    downgrade = run_alembic("downgrade", "base")
    _assert_alembic_ok(downgrade)

    async with owner_engine.connect() as conn:
        roles = (
            await conn.execute(
                text(
                    "SELECT rolname FROM pg_catalog.pg_roles "
                    "WHERE rolname IN ('vericourt_app', 'vericourt_readonly') "
                    "ORDER BY rolname"
                )
            )
        ).scalars()
        assert list(roles) == ["vericourt_app", "vericourt_readonly"]
        cases_table = (await conn.execute(text("SELECT to_regclass('public.cases')"))).scalar_one()
        assert cases_table is None

    upgrade = run_alembic("upgrade", "head")
    _assert_alembic_ok(upgrade)

    cases_table = await _scalar(
        app_engine,
        "SELECT to_regclass('public.cases')::text",
    )
    assert cases_table == "cases"
    case_members_table = await _scalar(
        app_engine,
        "SELECT to_regclass('public.case_members')::text",
    )
    assert case_members_table == "case_members"


def test_alembic_check_reports_no_drift(run_alembic) -> None:
    result = run_alembic("check")
    _assert_alembic_ok(result)
    combined = result.stdout + result.stderr
    assert "No new upgrade operations detected" in combined


async def test_vector_extension_exists_after_upgrade(app_engine: AsyncEngine) -> None:
    extension = await _scalar(
        app_engine,
        "SELECT extname FROM pg_extension WHERE extname = 'vector'",
    )
    assert extension == "vector"


async def test_db_roles_have_expected_flags(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT rolname, rolsuper, rolbypassrls, rolcreatedb, "
                    "rolcreaterole, rolcanlogin "
                    "FROM pg_catalog.pg_roles "
                    "WHERE rolname IN ('vericourt_app', 'vericourt_readonly')"
                )
            )
        ).mappings()
        roles = {row["rolname"]: dict(row) for row in rows}
    assert set(roles) == {"vericourt_app", "vericourt_readonly"}
    for role in roles.values():
        assert role["rolsuper"] is False
        assert role["rolbypassrls"] is False
        assert role["rolcreatedb"] is False
        assert role["rolcreaterole"] is False
        assert role["rolcanlogin"] is True


async def test_identity_tables_have_no_rls(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relname IN ("
                    "'organisations', 'users', 'memberships', 'sessions', "
                    "'invitations', 'security_events')"
                )
            )
        ).mappings()
        tables = {row["relname"]: dict(row) for row in rows}
    assert set(tables) == {
        "organisations",
        "users",
        "memberships",
        "sessions",
        "invitations",
        "security_events",
    }
    for table in tables.values():
        assert table["relrowsecurity"] is False
        assert table["relforcerowsecurity"] is False
