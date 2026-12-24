"""add per-service alert limits

Revision ID: 0008_service_limits
Revises: 0007_teams
Create Date: 2026-12-22 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0008_service_limits"
down_revision = "0007_teams"
branch_labels = None
depends_on = None

COLUMNS = ("cpu_limit", "memory_limit", "disk_limit", "ignored_errors", "forecast_hours")


def upgrade():
    # Null means the default, so existing services behave as before.
    for column in COLUMNS:
        op.add_column("services", sa.Column(column, sa.Integer(), nullable=True))


def downgrade():
    with op.batch_alter_table("services") as batch_op:
        for column in reversed(COLUMNS):
            batch_op.drop_column(column)
