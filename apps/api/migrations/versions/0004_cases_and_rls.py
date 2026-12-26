"""Create tenant tables cases and case_members with grants and forced RLS.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26 00:00:00 +00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cases",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("court", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'open'"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cases"),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organisations.id"],
            name="fk_cases_org_id_organisations",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "created_by"],
            ["memberships.org_id", "memberships.user_id"],
            name="fk_cases_org_id_memberships",
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("id", "org_id", name="uq_cases_id_org_id"),
        sa.CheckConstraint(
            "char_length(title) BETWEEN 1 AND 300",
            name="ck_cases_title_len",
        ),
        sa.CheckConstraint(
            "reference IS NULL OR char_length(reference) <= 100",
            name="ck_cases_reference_len",
        ),
        sa.CheckConstraint(
            "court IS NULL OR char_length(court) <= 200",
            name="ck_cases_court_len",
        ),
        sa.CheckConstraint(
            "description IS NULL OR char_length(description) <= 10000",
            name="ck_cases_description_len",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'archived')",
            name="ck_cases_status",
        ),
    )
    op.create_index(
        "ix_cases_org_id_created_at",
        "cases",
        ["org_id", "created_at"],
    )

    op.create_table(
        "case_members",
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("case_id", "user_id", name="pk_case_members"),
        sa.ForeignKeyConstraint(
            ["case_id", "org_id"],
            ["cases.id", "cases.org_id"],
            name="fk_case_members_case_id_cases",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["memberships.org_id", "memberships.user_id"],
            name="fk_case_members_org_id_memberships",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "role IN ('lead', 'member')",
            name="ck_case_members_role",
        ),
    )
    op.create_index(
        "ix_case_members_org_id_user_id",
        "case_members",
        ["org_id", "user_id"],
    )

    op.execute("ALTER TABLE cases ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE cases FORCE ROW LEVEL SECURITY")
    op.execute(
        """
CREATE POLICY tenant_isolation ON cases
FOR ALL
USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
"""
    )
    op.execute("ALTER TABLE case_members ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE case_members FORCE ROW LEVEL SECURITY")
    op.execute(
        """
CREATE POLICY tenant_isolation ON case_members
FOR ALL
USING (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
WITH CHECK (org_id = NULLIF(current_setting('app.org_id', true), '')::uuid)
"""
    )

    op.execute("GRANT SELECT, INSERT ON cases TO vericourt_app")
    op.execute(
        "GRANT UPDATE (title, reference, court, description, status, updated_at) "
        "ON cases TO vericourt_app"
    )
    op.execute("GRANT SELECT, INSERT, DELETE ON case_members TO vericourt_app")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON case_members")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON cases")
    op.drop_table("case_members")
    op.drop_table("cases")
