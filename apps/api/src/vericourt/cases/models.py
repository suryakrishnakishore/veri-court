"""Tenant tables (RLS enabled and forced): cases and case_members."""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from vericourt.db.base import Base


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        UniqueConstraint("id", "org_id", name="uq_cases_id_org_id"),
        ForeignKeyConstraint(
            ["org_id", "created_by"],
            ["memberships.org_id", "memberships.user_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "char_length(title) BETWEEN 1 AND 300",
            name="title_len",
        ),
        CheckConstraint(
            "reference IS NULL OR char_length(reference) <= 100",
            name="reference_len",
        ),
        CheckConstraint(
            "court IS NULL OR char_length(court) <= 200",
            name="court_len",
        ),
        CheckConstraint(
            "description IS NULL OR char_length(description) <= 10000",
            name="description_len",
        ),
        CheckConstraint("status IN ('open', 'archived')", name="status"),
        Index("ix_cases_org_id_created_at", "org_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("organisations.id", ondelete="RESTRICT"),
    )
    title: Mapped[str] = mapped_column(Text)
    reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    court: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, server_default=text("'open'"))
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
    )


class CaseMember(Base):
    __tablename__ = "case_members"
    __table_args__ = (
        PrimaryKeyConstraint("case_id", "user_id", name="pk_case_members"),
        ForeignKeyConstraint(
            ["case_id", "org_id"],
            ["cases.id", "cases.org_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["org_id", "user_id"],
            ["memberships.org_id", "memberships.user_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("role IN ('lead', 'member')", name="role"),
        Index("ix_case_members_org_id_user_id", "org_id", "user_id"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    role: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
    )
