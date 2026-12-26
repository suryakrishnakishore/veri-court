---
name: postgres-sqlalchemy
description: Use for ANY database work in VeriCourt - Alembic migrations, SQLAlchemy 2 async models and sessions, Postgres roles and grants, row-level security (tenant isolation), constraints, append-only tables, and database tests against real Postgres. Load before creating or changing a table, migration, session dependency, or DB test.
---

# Postgres + SQLAlchemy rules for VeriCourt

This skill holds our RULES and DECISIONS. For API syntax (SQLAlchemy 2.x async, Alembic async,
asyncpg) use Context7; do not rely on memory.

## 1. Three database roles

| Role | Used by | Capabilities |
|---|---|---|
| owner (`vericourt` in dev) | Alembic ONLY (`MIGRATION_DATABASE_URL`) | DDL. A superuser in the dev container, so it BYPASSES RLS. |
| `vericourt_app` | API, workers, CLI (`DATABASE_URL`) | DML via explicit GRANTs only. NOSUPERUSER, NOBYPASSRLS, no DDL, no DELETE unless listed. |
| `vericourt_readonly` | Humans / read-only MCP | SELECT on non-sensitive tables and columns only. |

- Superusers and BYPASSRLS roles skip RLS. Table owners skip it unless the table is FORCEd.
  Therefore: FORCE RLS on tenant tables, and run every isolation test as `vericourt_app`.
- Roles are created by migration only if missing (passwords from env, dev default only when
  APP_ENV=dev). In production the roles are provisioned by infrastructure; the migration only grants.
- Each migration that creates a table also writes that table's GRANTs. Nothing relies on
  default privileges. Never GRANT ALL.

## 2. Two kinds of tables

- IDENTITY tables (global, no RLS): organisations, users, memberships, sessions, invitations,
  security_events. They must be reachable before an organisation context exists (login, invite
  acceptance). They are accessed only through `vericourt/identity/` repository functions, every query
  filters by the correct key, and cross-tenant tests cover each function.
- TENANT tables (everything else): carry `org_id uuid NOT NULL REFERENCES organisations(id)`,
  have RLS ENABLED and FORCED, and a policy. When unsure, a table is a tenant table.
  Adding a table to the identity list needs an ADR.

## 3. RLS template (fail closed)

```sql
ALTER TABLE cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE cases FORCE  ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON cases
  USING      (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
  WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid);
```

- `current_setting(..., true)` returns NULL when unset, and a custom setting that was once set
  locally reverts to '' (empty string) afterwards. NULLIF handles both, so "no context" matches
  ZERO rows. Never write a policy that allows rows when the setting is missing.
- Set context with `SELECT set_config('app.org_id', :org_id, true)`. The third argument (true) makes it
  transaction-local, which is mandatory with connection pooling. Never use session-level SET.
  Never format SQL with f-strings.
- The org id comes ONLY from the authenticated Principal, set in one helper. Handlers never pass an
  org id into that helper from request data.
- Cross-tenant references are impossible by construction: parent has `UNIQUE (id, org_id)`; child has a
  composite FK `(parent_id, org_id) -> parent(id, org_id)`. A child's org always equals its parent's.

## 4. Migrations

- One concern per migration. Never edit a migration that has been applied or pushed; add a new one.
- Autogenerate, then hand-review every line. Autogenerate does not see RLS, policies, grants,
  triggers or some CHECK changes: write those by hand with `op.execute`.
- Set a metadata `naming_convention` so constraint names are deterministic and autogenerate is stable.
- Every migration has a working `downgrade()`, or an explicit comment saying why not. CI proves
  upgrade -> downgrade base -> upgrade works on a throwaway database. `alembic check` must show no drift.
- No data backfills mixed with schema changes. No `DROP` of anything holding legal data without an ADR.

## 5. Schema conventions

- Primary keys: `uuid DEFAULT gen_random_uuid()` (no sequential ids exposed in URLs).
- Timestamps: `timestamptz`, UTC, `created_at NOT NULL DEFAULT now()`.
- Enumerations: `text` + CHECK constraint (easier to migrate than native ENUM).
- NOT NULL by default; every nullable column needs a reason.
- Foreign keys are `ON DELETE RESTRICT`. Legal records are archived, never cascaded away.
- Index every foreign key and every column used in a WHERE of a list query. Composite indexes start with
  `org_id` on tenant tables. Check list queries with EXPLAIN.
- Normalise emails (strip, lowercase) in the app AND enforce `CHECK (email = lower(email))`.
- Never store secrets in plaintext: tokens are stored as SHA-256 hashes (bytea).

## 6. Sessions and transactions (SQLAlchemy async)

- One `AsyncSession` per request, never shared across tasks/threads. `expire_on_commit=False`.
- No implicit lazy loading in async code: use explicit loading options or explicit queries.
- Transaction boundary is explicit. The tenant context is set inside the same transaction as the
  queries it protects. If a commit happens, the next transaction starts WITHOUT context and therefore
  sees no tenant rows. That failure mode is intended.
- The response must never be sent before the commit succeeded. Check how the installed FastAPI
  versions order yield-dependency teardown relative to sending the response (Context7), and design so a
  failing commit produces a 5xx, not a 200.
- Map `IntegrityError` to a 409/422 domain error. Never expose constraint names or SQL to clients.
- Blocking work (password hashing, large hashing) never runs on the event loop.

## 7. Append-only and write-once tables (used from M1b, started with security_events)

- Grant the app role INSERT and SELECT only. Add a BEFORE UPDATE OR DELETE trigger and a BEFORE TRUNCATE
  trigger that RAISE EXCEPTION as defence in depth. Tests prove UPDATE/DELETE/TRUNCATE fail as
  `vericourt_app`.

## 8. Tests

- Real Postgres only (the compose/CI pgvector image). Never SQLite, never mocks for DB behaviour.
- Integration tests create a throwaway database per test session, apply migrations by running
  `alembic upgrade head` in a SUBPROCESS (async env.py uses asyncio.run), then drop the database.
  Roles are cluster-wide, so role creation must be idempotent.
- Isolation tests connect as `vericourt_app`. Fixtures that seed data use the owner connection.
- Required tests: no-context = zero rows; context A sees only A; INSERT with org B under context A fails
  WITH CHECK; UPDATE cannot move a row to another org; composite FK rejects cross-org references;
  privilege test (app role is not superuser/bypassrls, has exactly the intended grants, no DELETE or
  TRUNCATE where not intended); migration round trip; `alembic check`.
- Tests set or clear every env var they depend on.

## 9. Do not

- Run the API, workers or isolation tests as a superuser/owner.
- Use `SET` instead of `set_config(..., true)`; build SQL with string formatting; skip FORCE.
- Edit applied migrations; use `DELETE`/`TRUNCATE` on legal data; commit a dev password outside the
  allowlisted literal `vericourt_dev_only`.
