"""Initial baseline schema (non-destructive if tables already exist).

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04
"""
from __future__ import annotations
from alembic import op
import sqlalchemy as sa
from app.core.database import Base
import app.models  # noqa: F401

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Create only baseline tables (excluding automation_runs added in 0002) safely with checkfirst=True
    baseline_tables = [
        t for name, t in Base.metadata.tables.items() if name != "automation_runs"
    ]
    Base.metadata.create_all(bind=bind, tables=baseline_tables, checkfirst=True)


def downgrade() -> None:
    # Intentionally non-destructive to protect existing production data
    pass
