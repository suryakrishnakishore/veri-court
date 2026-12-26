"""Exact grant matrix and append-only security_events integration tests."""

from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = pytest.mark.integration

ALL_TABLES = (
    "organisations",
    "users",
    "memberships",
    "sessions",
    "invitations",
    "security_events",
    "cases",
    "case_members",
)
PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE")


async def _table_privileges(engine: AsyncEngine, role: str) -> dict[str, set[str]]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, p.priv, "
                    "CASE WHEN has_table_privilege(CAST(:role AS name), c.oid, "
                    "CAST(p.priv AS text)) THEN true ELSE false END AS allowed "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "CROSS JOIN unnest(CAST(:privs AS text[])) AS p(priv) "
                    "WHERE n.nspname = 'public' "
                    "AND c.relname = ANY(CAST(:tables AS text[]))"
                ),
                {"role": role, "privs": list(PRIVILEGES), "tables": list(ALL_TABLES)},
            )
        ).mappings()
        result: dict[str, set[str]] = {table: set() for table in ALL_TABLES}
        for row in rows:
            if row["allowed"]:
                result[row["relname"]].add(row["priv"])
        return result


async def _column_privileges(
    engine: AsyncEngine,
    role: str,
    privilege: str,
) -> dict[str, set[str]]:
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, a.attname, "
                    "has_column_privilege(CAST(:role AS name), c.oid, a.attnum, "
                    "CAST(:privilege AS text)) AS allowed "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid "
                    "WHERE n.nspname = 'public' "
                    "AND c.relname = ANY(CAST(:tables AS text[])) "
                    "AND a.attnum > 0 AND NOT a.attisdropped"
                ),
                {
                    "role": role,
                    "privilege": privilege,
                    "tables": list(ALL_TABLES),
                },
            )
        ).mappings()
        result: dict[str, set[str]] = {table: set() for table in ALL_TABLES}
        for row in rows:
            if row["allowed"]:
                result[row["relname"]].add(row["attname"])
        return result


async def test_privilege_matrix_app_role(app_engine: AsyncEngine) -> None:
    table_privileges = await _table_privileges(app_engine, "vericourt_app")
    assert table_privileges == {
        "organisations": {"SELECT", "INSERT"},
        "users": {"SELECT", "INSERT"},
        "memberships": {"SELECT", "INSERT"},
        "sessions": {"SELECT", "INSERT", "DELETE"},
        "invitations": {"SELECT", "INSERT"},
        "security_events": {"SELECT", "INSERT"},
        "cases": {"SELECT", "INSERT"},
        "case_members": {"SELECT", "INSERT", "DELETE"},
    }
    for allowed in table_privileges.values():
        assert "TRUNCATE" not in allowed
        assert "UPDATE" not in allowed

    update_columns = await _column_privileges(app_engine, "vericourt_app", "UPDATE")
    assert update_columns == {
        "organisations": set(),
        "users": {"password_hash", "password_changed_at", "display_name"},
        "memberships": {"role", "is_active"},
        "sessions": {"last_seen_at", "revoked_at", "revoked_reason"},
        "invitations": {"accepted_at", "accepted_user_id", "revoked_at"},
        "security_events": set(),
        "cases": {
            "title",
            "reference",
            "court",
            "description",
            "status",
            "updated_at",
        },
        "case_members": set(),
    }

    delete_tables = {
        "sessions",
        "case_members",
    }
    for table, allowed in table_privileges.items():
        assert ("DELETE" in allowed) is (table in delete_tables)


async def test_privilege_matrix_readonly_role(app_engine: AsyncEngine) -> None:
    table_privileges = await _table_privileges(app_engine, "vericourt_readonly")
    assert table_privileges == {
        "organisations": {"SELECT"},
        "users": set(),
        "memberships": {"SELECT"},
        "sessions": set(),
        "invitations": set(),
        "security_events": {"SELECT"},
        "cases": set(),
        "case_members": set(),
    }
    for allowed in table_privileges.values():
        assert allowed <= {"SELECT"}

    select_columns = await _column_privileges(app_engine, "vericourt_readonly", "SELECT")
    assert select_columns["users"] == {"id", "email", "display_name", "created_at"}
    assert "password_hash" not in select_columns["users"]
    assert "password_changed_at" not in select_columns["users"]
    assert select_columns["sessions"] == set()
    assert select_columns["invitations"] == set()
    assert select_columns["cases"] == set()
    assert select_columns["case_members"] == set()

    # Column-level privileges exist only for SELECT/INSERT/UPDATE/REFERENCES;
    # DELETE and TRUNCATE are table-level only and were checked above.
    for privilege in ("INSERT", "UPDATE"):
        cols = await _column_privileges(app_engine, "vericourt_readonly", privilege)
        for table in ALL_TABLES:
            assert cols[table] == set()


async def test_security_events_append_only_grants_and_triggers_reject_mutations(
    app_engine: AsyncEngine,
    owner_engine: AsyncEngine,
) -> None:
    async with app_engine.begin() as conn:
        event_id = (
            await conn.execute(
                text(
                    "INSERT INTO security_events (event_type, details) "
                    "VALUES (:event_type, CAST(:details AS jsonb)) RETURNING id"
                ),
                {"event_type": "test_append_only", "details": "{}"},
            )
        ).scalar_one()
    assert isinstance(event_id, int)

    for statement in (
        "UPDATE security_events SET event_type = 'changed' WHERE id = :id",
        "DELETE FROM security_events WHERE id = :id",
        "TRUNCATE security_events",
    ):
        params = {"id": event_id} if ":id" in statement else {}
        with pytest.raises(DBAPIError):
            async with app_engine.begin() as conn:
                await conn.execute(text(statement), params)

    for statement in (
        "UPDATE security_events SET event_type = 'changed' WHERE id = :id",
        "DELETE FROM security_events WHERE id = :id",
        "TRUNCATE security_events",
    ):
        params = {"id": event_id} if ":id" in statement else {}
        with pytest.raises(DBAPIError) as exc_info:
            async with owner_engine.begin() as conn:
                await conn.execute(text(statement), params)
        assert "append-only" in str(exc_info.value).lower()

    async with app_engine.connect() as conn:
        event_type = (
            await conn.execute(
                text("SELECT event_type FROM security_events WHERE id = :id"),
                {"id": event_id},
            )
        ).scalar_one()
    assert event_type == "test_append_only"
