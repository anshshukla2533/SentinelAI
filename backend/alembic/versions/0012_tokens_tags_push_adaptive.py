"""add read-only API tokens, tags, dependencies, adaptive limits, and push subscriptions

Revision ID: 0012_tokens_tags_push_adaptive
Revises: 0011_shared_views
Create Date: 2026-12-24 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0012_tokens_tags_push_adaptive"
down_revision = "0011_shared_views"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "api_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("prefix", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_api_tokens_org_id", "api_tokens", ["org_id"])
    op.create_table(
        "service_dependencies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id"), nullable=False),
        sa.Column("depends_on_id", sa.Integer(), sa.ForeignKey("services.id"), nullable=False),
        sa.UniqueConstraint("service_id", "depends_on_id", name="uq_service_dependencies_pair"),
    )
    op.create_index("ix_service_dependencies_org_id", "service_dependencies", ["org_id"])
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("endpoint", sa.String(2048), nullable=False),
        sa.Column("endpoint_hash", sa.String(64), nullable=False),
        sa.Column("p256dh", sa.String(120), nullable=False),
        sa.Column("auth", sa.String(60), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("min_severity", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "endpoint_hash", name="uq_push_subscriptions_org_endpoint"),
    )
    op.add_column("notification_events", sa.Column("push_subscription_id", sa.Integer(), nullable=True))
    op.add_column("services", sa.Column("tags", sa.JSON(), nullable=True))
    op.add_column("services", sa.Column("adaptive", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    with op.batch_alter_table("services") as batch_op:
        batch_op.drop_column("adaptive")
        batch_op.drop_column("tags")
    # Without the column, waiting messages to devices would have no destination.
    op.execute("DELETE FROM notification_events WHERE push_subscription_id IS NOT NULL")
    with op.batch_alter_table("notification_events") as batch_op:
        batch_op.drop_column("push_subscription_id")
    op.drop_table("push_subscriptions")
    op.drop_table("service_dependencies")
    op.drop_table("api_tokens")
