"""fix service identity and add query indexes

Revision ID: 0005_service_identity_indexes
Revises: 0004_drop_legacy_auth
Create Date: 2026-12-16 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0005_service_identity_indexes"
down_revision = "0004_drop_legacy_auth"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_metrics_machine_service_created_at", "metrics", ["machine_id", "service_name", "created_at"]),
    ("ix_logs_machine_service_created_at", "logs", ["machine_id", "service_name", "created_at"]),
    ("ix_logs_machine_level_created_at", "logs", ["machine_id", "level", "created_at"]),
    ("ix_incidents_machine_status_created_at", "incidents", ["machine_id", "status", "created_at"]),
    ("ix_incidents_service_status", "incidents", ["service_id", "status"]),
    (
        "ix_analysis_reports_machine_service_created_at",
        "analysis_reports",
        ["machine_id", "service_name", "created_at"],
    ),
]


def _dedupe_services():
    bind = op.get_bind()
    services_t = sa.table(
        "services",
        sa.column("id", sa.Integer()),
        sa.column("machine_id", sa.Uuid()),
        sa.column("name", sa.String()),
    )
    incidents_t = sa.table(
        "incidents",
        sa.column("id", sa.Integer()),
        sa.column("service_id", sa.Integer()),
    )

    rows = bind.execute(
        sa.select(services_t.c.id, services_t.c.machine_id, services_t.c.name).order_by(services_t.c.id)
    ).all()

    keep_by_key = {}
    for service_id, machine_id, name in rows:
        key = (str(machine_id), name)
        keep_id = keep_by_key.get(key)
        if keep_id is None:
            keep_by_key[key] = service_id
            continue

        bind.execute(
            incidents_t.update().where(incidents_t.c.service_id == service_id).values(service_id=keep_id)
        )
        bind.execute(services_t.delete().where(services_t.c.id == service_id))


def upgrade():
    _dedupe_services()

    with op.batch_alter_table("services") as batch_op:
        batch_op.drop_constraint("uq_services_user_name_hostname", type_="unique")
        batch_op.create_unique_constraint("uq_services_machine_name", ["machine_id", "name"])

    for index_name, table_name, columns in INDEXES:
        op.create_index(index_name, table_name, columns)


def downgrade():
    for index_name, table_name, _ in reversed(INDEXES):
        op.drop_index(index_name, table_name=table_name)

    with op.batch_alter_table("services") as batch_op:
        batch_op.drop_constraint("uq_services_machine_name", type_="unique")
        batch_op.create_unique_constraint(
            "uq_services_user_name_hostname",
            ["user_id", "name", "hostname"],
        )
