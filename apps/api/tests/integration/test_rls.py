"""Row-level security and tenant-context integration tests."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vericourt.db.session import create_app_sessionmaker, tenant_transaction

pytestmark = pytest.mark.integration


async def _seed_org(owner_engine: AsyncEngine, label: str) -> uuid.UUID:
    async with owner_engine.begin() as conn:
        return (
            await conn.execute(
                text("INSERT INTO organisations (name) VALUES (:name) RETURNING id"),
                {"name": f"Org {label}"},
            )
        ).scalar_one()


async def _seed_user(owner_engine: AsyncEngine, label: str) -> uuid.UUID:
    unique = uuid.uuid4().hex[:10]
    async with owner_engine.begin() as conn:
        return (
            await conn.execute(
                text(
                    "INSERT INTO users (email, display_name, password_hash) "
                    "VALUES (:email, :display_name, :password_hash) RETURNING id"
                ),
                {
                    "email": f"{label}-{unique}@example.test",
                    "display_name": f"User {label}",
                    "password_hash": "not-a-real-hash",
                },
            )
        ).scalar_one()


async def _seed_membership(
    owner_engine: AsyncEngine,
    org_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str = "owner",
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO memberships (org_id, user_id, role) VALUES (:org_id, :user_id, :role)"
            ),
            {"org_id": org_id, "user_id": user_id, "role": role},
        )


async def _seed_org_owner(
    owner_engine: AsyncEngine,
    label: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    org_id = await _seed_org(owner_engine, label)
    user_id = await _seed_user(owner_engine, f"owner-{label}")
    await _seed_membership(owner_engine, org_id, user_id, role="owner")
    return org_id, user_id


async def _seed_case(
    owner_engine: AsyncEngine,
    org_id: uuid.UUID,
    created_by: uuid.UUID,
    title: str,
) -> uuid.UUID:
    async with owner_engine.begin() as conn:
        return (
            await conn.execute(
                text(
                    "INSERT INTO cases (org_id, title, created_by) "
                    "VALUES (:org_id, :title, :created_by) RETURNING id"
                ),
                {"org_id": org_id, "title": title, "created_by": created_by},
            )
        ).scalar_one()


async def _seed_case_member(
    owner_engine: AsyncEngine,
    org_id: uuid.UUID,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    role: str = "lead",
) -> None:
    async with owner_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO case_members (org_id, case_id, user_id, role) "
                "VALUES (:org_id, :case_id, :user_id, :role)"
            ),
            {
                "org_id": org_id,
                "case_id": case_id,
                "user_id": user_id,
                "role": role,
            },
        )


async def test_no_context_returns_zero_rows(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_id, user_id = await _seed_org_owner(owner_engine, "rls-no-context")
    case_id = await _seed_case(owner_engine, org_id, user_id, "Seeded Case")
    await _seed_case_member(owner_engine, org_id, case_id, user_id, "lead")

    async with owner_engine.connect() as conn:
        owner_cases = (await conn.execute(text("SELECT count(*) FROM cases"))).scalar_one()
        owner_members = (await conn.execute(text("SELECT count(*) FROM case_members"))).scalar_one()
    assert owner_cases >= 1
    assert owner_members >= 1

    async with app_engine.connect() as conn:
        cases = (await conn.execute(text("SELECT count(*) FROM cases"))).scalar_one()
        members = (await conn.execute(text("SELECT count(*) FROM case_members"))).scalar_one()
    assert cases == 0
    assert members == 0


async def test_context_a_sees_only_org_a_rows(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rls-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rls-b")
    case_a = await _seed_case(owner_engine, org_a, user_a, "Case A")
    case_b = await _seed_case(owner_engine, org_b, user_b, "Case B")

    session_factory = create_app_sessionmaker(app_engine)
    async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
        rows = (await session.execute(text("SELECT id, org_id FROM cases"))).mappings().all()
    assert {row["id"] for row in rows} == {case_a}
    assert all(row["org_id"] == org_a for row in rows)
    assert case_b not in {row["id"] for row in rows}


async def test_context_a_sees_only_org_a_case_members(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rlscm-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rlscm-b")
    case_a = await _seed_case(owner_engine, org_a, user_a, "Case A")
    case_b = await _seed_case(owner_engine, org_b, user_b, "Case B")
    await _seed_case_member(owner_engine, org_a, case_a, user_a, "lead")
    await _seed_case_member(owner_engine, org_b, case_b, user_b, "lead")

    session_factory = create_app_sessionmaker(app_engine)
    async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
        rows = (
            (await session.execute(text("SELECT case_id, org_id FROM case_members")))
            .mappings()
            .all()
        )
    assert {row["case_id"] for row in rows} == {case_a}
    assert all(row["org_id"] == org_a for row in rows)


async def test_insert_with_other_org_under_context_fails_with_check(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rlsins-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rlsins-b")
    del user_a
    title = f"Cross tenant {uuid.uuid4().hex}"

    session_factory = create_app_sessionmaker(app_engine)
    with pytest.raises(DBAPIError) as exc_info:
        async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
            await session.execute(
                text(
                    "INSERT INTO cases (org_id, title, created_by) "
                    "VALUES (:org_id, :title, :created_by)"
                ),
                {"org_id": org_b, "title": title, "created_by": user_b},
            )
    message = str(exc_info.value).lower()
    assert "row-level security" in message or "42501" in message

    async with owner_engine.connect() as conn:
        count = (
            await conn.execute(
                text("SELECT count(*) FROM cases WHERE title = :title"),
                {"title": title},
            )
        ).scalar_one()
    assert count == 0


async def test_update_cannot_change_org_id(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rlupd-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rlupd-b")
    del user_b
    case_a = await _seed_case(owner_engine, org_a, user_a, "Case A")

    session_factory = create_app_sessionmaker(app_engine)
    with pytest.raises(DBAPIError):
        async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
            await session.execute(
                text("UPDATE cases SET org_id = :org_b WHERE id = :case_id"),
                {"org_b": org_b, "case_id": case_a},
            )

    async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
        org_id = (
            await session.execute(
                text("SELECT org_id FROM cases WHERE id = :case_id"),
                {"case_id": case_a},
            )
        ).scalar_one()
    assert org_id == org_a


async def test_composite_fk_rejects_case_member_from_another_org(
    owner_engine: AsyncEngine,
    app_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rlsfk-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rlsfk-b")
    case_a = await _seed_case(owner_engine, org_a, user_a, "Case A")

    session_factory = create_app_sessionmaker(app_engine)
    with pytest.raises(IntegrityError) as exc_info:
        async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
            await session.execute(
                text(
                    "INSERT INTO case_members (org_id, case_id, user_id, role) "
                    "VALUES (:org_id, :case_id, :user_id, 'member')"
                ),
                {"org_id": org_a, "case_id": case_a, "user_id": user_b},
            )
    assert "foreign key" in str(exc_info.value).lower()

    async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
        count = (
            await session.execute(
                text(
                    "SELECT count(*) FROM case_members "
                    "WHERE case_id = :case_id AND user_id = :user_id"
                ),
                {"case_id": case_a, "user_id": user_b},
            )
        ).scalar_one()
    assert count == 0


async def test_context_does_not_leak_between_transactions_on_pooled_connection(
    test_database,
    owner_engine: AsyncEngine,
) -> None:
    org_a, user_a = await _seed_org_owner(owner_engine, "rlspool-a")
    org_b, user_b = await _seed_org_owner(owner_engine, "rlspool-b")
    await _seed_case(owner_engine, org_a, user_a, "Pooled A")
    await _seed_case(owner_engine, org_b, user_b, "Pooled B")

    engine = create_async_engine(
        test_database.app_url,
        pool_size=1,
        max_overflow=0,
        pool_pre_ping=True,
    )
    session_factory = create_app_sessionmaker(engine)
    try:
        async with tenant_transaction(session_factory, SimpleNamespace(org_id=org_a)) as session:
            pid_first = (await session.execute(text("SELECT pg_backend_pid()"))).scalar_one()
            count_first = (await session.execute(text("SELECT count(*) FROM cases"))).scalar_one()
        assert count_first >= 1

        async with session_factory() as session, session.begin():
            pid_second = (await session.execute(text("SELECT pg_backend_pid()"))).scalar_one()
            count_second = (await session.execute(text("SELECT count(*) FROM cases"))).scalar_one()
            setting = (
                await session.execute(text("SELECT current_setting('app.org_id', true)"))
            ).scalar_one()
        assert pid_second == pid_first
        assert count_second == 0
        assert setting in (None, "")
    finally:
        await engine.dispose()


async def test_tenant_tables_have_rls_enabled_and_forced(app_engine: AsyncEngine) -> None:
    async with app_engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity "
                    "FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' "
                    "AND c.relname IN ('cases', 'case_members')"
                )
            )
        ).mappings()
        tables = {row["relname"]: dict(row) for row in rows}
        policies = (
            await conn.execute(
                text(
                    "SELECT tablename, policyname FROM pg_catalog.pg_policies "
                    "WHERE schemaname = 'public' "
                    "AND tablename IN ('cases', 'case_members')"
                )
            )
        ).mappings()
        policy_rows = {row["tablename"]: row["policyname"] for row in policies}
    assert set(tables) == {"cases", "case_members"}
    for table in tables.values():
        assert table["relrowsecurity"] is True
        assert table["relforcerowsecurity"] is True
    assert policy_rows == {
        "cases": "tenant_isolation",
        "case_members": "tenant_isolation",
    }


async def test_tenant_context_helper_accepts_only_principal_like(
    app_sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    with pytest.raises(TypeError):
        async with tenant_transaction(app_sessionmaker, "not-a-principal"):
            pass
    with pytest.raises(TypeError):
        async with tenant_transaction(app_sessionmaker, SimpleNamespace(org_id="not-a-uuid")):
            pass

    org_id = uuid.uuid4()
    async with tenant_transaction(app_sessionmaker, SimpleNamespace(org_id=org_id)) as session:
        setting = (
            await session.execute(text("SELECT current_setting('app.org_id', true)"))
        ).scalar_one()
    assert setting == str(org_id)
