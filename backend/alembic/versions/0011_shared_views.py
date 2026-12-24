"""add shared views, machine runbooks, and an end date for the status page

Revision ID: 0011_shared_views
Revises: 0010_uptime_runbooks_status
Create Date: 2026-12-23 12:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0011_shared_views"
down_revision = "0010_uptime_runbooks_status"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "saved_views",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("path", sa.String(64), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("search", sa.String(500), nullable=False),
        sa.UniqueConstraint("org_id", "path", "name", name="uq_saved_views_org_path_name"),
    )
    op.add_column("machines", sa.Column("runbook", sa.Text(), nullable=True))
    op.add_column("status_pages", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    with op.batch_alter_table("status_pages") as batch_op:
        batch_op.drop_column("expires_at")
    with op.batch_alter_table("machines") as batch_op:
        batch_op.drop_column("runbook")
    op.drop_table("saved_views")
