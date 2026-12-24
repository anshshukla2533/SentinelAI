"""add uptime checks, runbooks, and the public status page

Revision ID: 0010_uptime_runbooks_status
Revises: 0009_workspace_admin
Create Date: 2026-12-23 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0010_uptime_runbooks_status"
down_revision = "0009_workspace_admin"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "uptime_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id"), nullable=False, unique=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tls_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_uptime_checks_org_id", "uptime_checks", ["org_id"])
    op.create_table(
        "uptime_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("check_id", sa.Integer(), sa.ForeignKey("uptime_checks.id"), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("error", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_uptime_results_org_id", "uptime_results", ["org_id"])
    op.create_index("ix_uptime_results_check_created", "uptime_results", ["check_id", "created_at"])
    op.create_index("ix_uptime_results_created_at", "uptime_results", ["created_at"])
    op.create_table(
        "status_pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False, unique=True),
        sa.Column("slug", sa.String(64), nullable=False, unique=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("services", sa.Column("runbook", sa.Text(), nullable=True))
    op.add_column("services", sa.Column("public_name", sa.String(120), nullable=True))
    op.add_column("incidents", sa.Column("done_steps", sa.JSON(), nullable=True))
    op.add_column("incident_events", sa.Column("public", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table("incident_events") as batch_op:
        batch_op.drop_column("public")
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("done_steps")
    with op.batch_alter_table("services") as batch_op:
        batch_op.drop_column("public_name")
        batch_op.drop_column("runbook")
    op.drop_table("status_pages")
    op.drop_table("uptime_results")
    op.drop_table("uptime_checks")
