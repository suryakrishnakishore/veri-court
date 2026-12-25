"""alembic baseline: create the pgvector extension.

Revision ID: 0001
Revises:
Create Date: 2026-12-25 00:00:00 +00:00
"""

from __future__ import annotations

from alembic import op

# revision identifiers, used by Alembic.
revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    # No-op: dropping the vector extension would be destructive, and there are
    # no dependent objects yet at this baseline.
    pass
