"""add incident timeline, maintenance windows, and notification outbox

Revision ID: 0006_incident_workflow
Revises: 0005_service_identity_indexes
Create Date: 2026-12-22 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0006_incident_workflow"
down_revision = "0005_service_identity_indexes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("incidents", sa.Column("source", sa.String(20), nullable=False, server_default="health"))
    op.add_column("analysis_reports", sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("machines", sa.Column("offline_since", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "incident_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("incident_id", sa.Integer(), sa.ForeignKey("incidents.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("message", sa.String(2000), nullable=False),
        sa.Column("actor", sa.String(320), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_incident_events_incident_id", "incident_events", ["incident_id"])

    op.create_table(
        "maintenance_windows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("machine_id", sa.Uuid(), sa.ForeignKey("machines.id"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("service_name", sa.String(120), nullable=True),
        sa.Column("reason", sa.String(255), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_maintenance_windows_org_id", "maintenance_windows", ["org_id"])
    op.create_index("ix_maintenance_windows_machine_id", "maintenance_windows", ["machine_id"])

    op.create_table(
        "notification_channels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("destination", sa.String(2048), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("min_severity", sa.String(20), nullable=False),
        sa.Column("events", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_notification_channels_org_id", "notification_channels", ["org_id"])

    op.create_table(
        "notification_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("channel_id", sa.Integer(), nullable=True),
        sa.Column("incident_id", sa.Integer(), nullable=True),
        sa.Column("report_id", sa.Integer(), nullable=True),
        sa.Column("email_target", sa.String(320), nullable=True),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False, unique=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notification_events_org_id", "notification_events", ["org_id"])
    op.create_index("ix_notification_events_channel_id", "notification_events", ["channel_id"])
    op.create_index("ix_notification_events_incident_id", "notification_events", ["incident_id"])
    op.create_index("ix_notification_events_created_at", "notification_events", ["created_at"])
    op.create_index("ix_notification_events_state_next", "notification_events", ["state", "next_attempt_at"])


def downgrade():
    op.drop_table("notification_events")
    op.drop_table("notification_channels")
    op.drop_table("maintenance_windows")
    op.drop_table("incident_events")
    with op.batch_alter_table("machines") as batch_op:
        batch_op.drop_column("offline_since")
    with op.batch_alter_table("analysis_reports") as batch_op:
        batch_op.drop_column("last_evaluated_at")
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("source")
