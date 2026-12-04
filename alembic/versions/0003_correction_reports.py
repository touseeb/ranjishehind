"""Add correction_reports table for reader-submitted factual review requests.

Revision ID: 0003_correction_reports
Revises: 0002_automation_and_storage
Create Date: 2026-12-04
"""
from __future__ import annotations
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_correction_reports"
down_revision = "0002_automation_and_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if "correction_reports" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "correction_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("article_ref", sa.String(length=500), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("reporter_name", sa.String(length=200), nullable=True),
        sa.Column("reporter_email", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_correction_reports_created_at", "correction_reports", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_correction_reports_created_at", table_name="correction_reports")
    op.drop_table("correction_reports")
