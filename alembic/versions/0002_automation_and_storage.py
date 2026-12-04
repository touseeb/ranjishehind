"""Add automation_runs table and persistent storage / idempotency columns on editions.

Revision ID: 0002_automation_and_storage
Revises: 0001_initial_schema
Create Date: 2026-12-04
"""
from __future__ import annotations
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_automation_and_storage"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "editions" in existing_tables:
        existing_cols = {col["name"] for col in inspector.get_columns("editions")}
        with op.batch_alter_table("editions") as batch_op:
            if "pdf_size_bytes" not in existing_cols:
                batch_op.add_column(sa.Column("pdf_size_bytes", sa.Integer(), nullable=True))
            if "storage_provider" not in existing_cols:
                batch_op.add_column(sa.Column("storage_provider", sa.String(length=50), nullable=True))
            if "idempotency_key" not in existing_cols:
                batch_op.add_column(sa.Column("idempotency_key", sa.String(length=120), nullable=True))
                batch_op.create_index("ix_editions_idempotency_key", ["idempotency_key"], unique=True)
            if "verification_summary" not in existing_cols:
                batch_op.add_column(sa.Column("verification_summary", sa.JSON(), nullable=True))

    if "automation_runs" not in existing_tables:
        op.create_table(
            "automation_runs",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
            sa.Column("job_type", sa.String(length=50), nullable=False),
            sa.Column("idempotency_key", sa.String(length=120), nullable=False),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="RUNNING"),
            sa.Column("trigger_source", sa.String(length=30), nullable=False, server_default="VERCEL_CRON"),
            sa.Column("current_stage", sa.String(length=50), nullable=False, server_default="INIT"),
            sa.Column("stage_statuses", sa.JSON(), nullable=True),
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("edition_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("editions.id", ondelete="SET NULL"), nullable=True),
            sa.Column("error_stage", sa.String(length=50), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("logs", sa.JSON(), nullable=True),
            sa.Column("metrics", sa.JSON(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_scheduled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_automation_runs_job_type", "automation_runs", ["job_type"])
        op.create_index("ix_automation_runs_idempotency_key", "automation_runs", ["idempotency_key"], unique=True)
        op.create_index("ix_automation_runs_status", "automation_runs", ["status"])
        op.create_index("ix_automation_runs_started_at", "automation_runs", ["started_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    if "automation_runs" in existing_tables:
        op.drop_table("automation_runs")
