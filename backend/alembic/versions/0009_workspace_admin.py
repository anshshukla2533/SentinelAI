"""add the audit log, agent versions, and daily summaries

Revision ID: 0009_workspace_admin
Revises: 0008_service_limits
Create Date: 2026-12-23 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0009_workspace_admin"
down_revision = "0008_service_limits"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("actor", sa.String(320), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_audit_events_org_id", "audit_events", ["org_id"])
    op.add_column("machines", sa.Column("agent_version", sa.String(40), nullable=True))
    op.add_column(
        "notification_channels", sa.Column("daily_digest", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.add_column("notification_channels", sa.Column("last_digest_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table("notification_channels") as batch_op:
        batch_op.drop_column("last_digest_at")
        batch_op.drop_column("daily_digest")
    with op.batch_alter_table("machines") as batch_op:
        batch_op.drop_column("agent_version")
    op.drop_table("audit_events")
