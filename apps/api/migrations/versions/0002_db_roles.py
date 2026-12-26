"""Create the application and readonly database roles and grant CONNECT/USAGE.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-26 00:00:00 +00:00

Roles are cluster-wide, so downgrade NEVER drops them: test databases share the
cluster with the dev database. Downgrade only revokes privileges in the current
database (REVOKE + DROP OWNED BY).
"""

from __future__ import annotations

import os

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_DEV_PASSWORD = "vericourt_dev_only"  # noqa: S105  # allowlisted throwaway local-dev password

_APP_ROLE_DO = """
DO $$
DECLARE
    pw text := current_setting('vericourt.app_db_password', true);
BEGIN
    IF pw IS NULL OR pw = '' THEN
        RAISE EXCEPTION 'APP_DB_PASSWORD is required to create role vericourt_app';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'vericourt_app') THEN
        EXECUTE format(
            'CREATE ROLE vericourt_app LOGIN NOSUPERUSER NOBYPASSRLS '
            'NOCREATEDB NOCREATEROLE PASSWORD %L',
            pw
        );
    END IF;
END
$$;
"""

_READONLY_ROLE_DO = """
DO $$
DECLARE
    pw text := current_setting('vericourt.readonly_db_password', true);
BEGIN
    IF pw IS NULL OR pw = '' THEN
        RAISE EXCEPTION 'READONLY_DB_PASSWORD is required to create role vericourt_readonly';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = 'vericourt_readonly') THEN
        EXECUTE format(
            'CREATE ROLE vericourt_readonly LOGIN NOSUPERUSER NOBYPASSRLS '
            'NOCREATEDB NOCREATEROLE PASSWORD %L',
            pw
        );
    END IF;
END
$$;
"""

_DOWNGRADE_SQL = {
    "vericourt_app": (
        "DO $$ BEGIN "
        "EXECUTE format('REVOKE ALL ON DATABASE %I FROM vericourt_app', current_database()); "
        "END $$",
        "REVOKE ALL ON SCHEMA public FROM vericourt_app",
        "DROP OWNED BY vericourt_app",
    ),
    "vericourt_readonly": (
        "DO $$ BEGIN "
        "EXECUTE format('REVOKE ALL ON DATABASE %I FROM vericourt_readonly', "
        "current_database()); END $$",
        "REVOKE ALL ON SCHEMA public FROM vericourt_readonly",
        "DROP OWNED BY vericourt_readonly",
    ),
}


def _role_exists(role_name: str) -> bool:
    bind = op.get_bind()
    return bool(
        bind.execute(
            sa.text("SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname = :role_name)"),
            {"role_name": role_name},
        ).scalar_one()
    )


def _create_role_if_missing(role_name: str, env_var: str, setting_name: str, do_sql: str) -> None:
    if _role_exists(role_name):
        return
    password = os.environ.get(env_var) or None
    if password is None:
        app_env = os.environ.get("APP_ENV", "dev")
        if app_env == "dev":
            password = _DEV_PASSWORD
        else:
            msg = f"{env_var} must be set to create role {role_name!r} when APP_ENV is {app_env!r}"
            raise RuntimeError(msg)
    bind = op.get_bind()
    bind.execute(
        sa.text("SELECT set_config(:setting_name, :password, true)"),
        {"setting_name": setting_name, "password": password},
    )
    op.execute(do_sql)


def upgrade() -> None:
    _create_role_if_missing(
        "vericourt_app",
        "APP_DB_PASSWORD",
        "vericourt.app_db_password",
        _APP_ROLE_DO,
    )
    _create_role_if_missing(
        "vericourt_readonly",
        "READONLY_DB_PASSWORD",
        "vericourt.readonly_db_password",
        _READONLY_ROLE_DO,
    )
    op.execute(
        """
DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO vericourt_app', current_database());
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO vericourt_readonly', current_database());
END
$$;
"""
    )
    op.execute("GRANT USAGE ON SCHEMA public TO vericourt_app")
    op.execute("GRANT USAGE ON SCHEMA public TO vericourt_readonly")


def downgrade() -> None:
    """Revoke privileges in this database only; roles stay (cluster-wide)."""
    for role_name in ("vericourt_app", "vericourt_readonly"):
        if not _role_exists(role_name):
            continue
        for statement in _DOWNGRADE_SQL[role_name]:
            op.execute(statement)
