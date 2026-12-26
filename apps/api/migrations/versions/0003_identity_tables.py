"""Create identity tables, grants and append-only security_events triggers.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26 00:00:00 +00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "organisations",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_organisations"),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 200",
            name="ck_organisations_name_len",
        ),
    )

    op.create_table(
        "users",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "password_changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint(
            "email = lower(email) AND char_length(email) <= 254",
            name="ck_users_email_lower",
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 100",
            name="ck_users_display_name_len",
        ),
    )

    op.create_table(
        "memberships",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_memberships"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name="fk_memberships_org_id_organisations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_memberships_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("user_id", name="uq_memberships_user_id"),
        sa.UniqueConstraint(
            "org_id",
            "user_id",
            name="uq_memberships_org_id_user_id",
        ),
        sa.CheckConstraint(
            "role IN ('owner', 'advocate', 'junior', 'viewer')",
            name="ck_memberships_role",
        ),
    )

    op.create_table(
        "sessions",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("csrf_token", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.Text(), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_sessions_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name="fk_sessions_org_id_organisations",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32",
            name="ck_sessions_token_hash_len",
        ),
        sa.CheckConstraint(
            "char_length(user_agent) <= 256",
            name="ck_sessions_user_agent_len",
        ),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])
    op.create_index("ix_sessions_org_id", "sessions", ["org_id"])

    op.create_table(
        "invitations",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("invited_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name="pk_invitations"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name="fk_invitations_org_id_organisations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name="fk_invitations_invited_by_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["accepted_user_id"],
            ["users.id"],
            name="fk_invitations_accepted_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("token_hash", name="uq_invitations_token_hash"),
        sa.CheckConstraint(
            "email = lower(email) AND char_length(email) <= 254",
            name="ck_invitations_email_lower",
        ),
        sa.CheckConstraint(
            "role IN ('advocate', 'junior', 'viewer')",
            name="ck_invitations_role",
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32",
            name="ck_invitations_token_hash_len",
        ),
    )
    op.create_index("ix_invitations_org_id", "invitations", ["org_id"])
    op.create_index("ix_invitations_invited_by", "invitations", ["invited_by"])
    op.create_index(
        "ix_invitations_accepted_user_id",
        "invitations",
        ["accepted_user_id"],
    )
    op.create_index(
        "uq_invitations_pending_org_email",
        "invitations",
        ["org_id", "email"],
        unique=True,
        postgresql_where=sa.text("accepted_at IS NULL AND revoked_at IS NULL"),
    )

    op.create_table(
        "security_events",
        sa.Column(
            "id",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
        sa.Column(
            "at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column(
            "details",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_security_events"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name="fk_security_events_org_id_organisations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name="fk_security_events_actor_user_id_users",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "char_length(user_agent) <= 256",
            name="ck_security_events_user_agent_len",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(details) = 'object'",
            name="ck_security_events_details_object",
        ),
    )
    op.create_index("ix_security_events_org_id", "security_events", ["org_id"])
    op.create_index("ix_security_events_at", "security_events", ["at"])

    op.execute("GRANT SELECT, INSERT ON organisations TO vericourt_app")
    op.execute("GRANT SELECT, INSERT ON users TO vericourt_app")
    op.execute(
        "GRANT UPDATE (password_hash, password_changed_at, display_name) ON users TO vericourt_app"
    )
    op.execute("GRANT SELECT, INSERT ON memberships TO vericourt_app")
    op.execute("GRANT UPDATE (role, is_active) ON memberships TO vericourt_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON sessions TO vericourt_app")
    op.execute(
        "GRANT UPDATE (last_seen_at, revoked_at, revoked_reason) ON sessions TO vericourt_app"
    )
    op.execute("GRANT SELECT, INSERT ON invitations TO vericourt_app")
    op.execute(
        "GRANT UPDATE (accepted_at, accepted_user_id, revoked_at) ON invitations TO vericourt_app"
    )
    op.execute("GRANT SELECT, INSERT ON security_events TO vericourt_app")

    op.execute("GRANT SELECT ON organisations TO vericourt_readonly")
    op.execute("GRANT SELECT ON memberships TO vericourt_readonly")
    op.execute("GRANT SELECT ON security_events TO vericourt_readonly")
    op.execute("GRANT SELECT (id, email, display_name, created_at) ON users TO vericourt_readonly")

    op.execute(
        """
CREATE FUNCTION security_events_append_only() RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'security_events is append-only; % is not permitted', TG_OP;
END;
$$;
"""
    )
    op.execute(
        """
CREATE TRIGGER trg_security_events_append_only
BEFORE UPDATE OR DELETE ON security_events
FOR EACH STATEMENT EXECUTE FUNCTION security_events_append_only();
"""
    )
    op.execute(
        """
CREATE TRIGGER trg_security_events_no_truncate
BEFORE TRUNCATE ON security_events
FOR EACH STATEMENT EXECUTE FUNCTION security_events_append_only();
"""
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_security_events_no_truncate ON security_events")
    op.execute("DROP TRIGGER IF EXISTS trg_security_events_append_only ON security_events")
    op.execute("DROP FUNCTION IF EXISTS security_events_append_only()")
    op.drop_table("security_events")
    op.drop_table("invitations")
    op.drop_table("sessions")
    op.drop_table("memberships")
    op.drop_table("users")
    op.drop_table("organisations")
