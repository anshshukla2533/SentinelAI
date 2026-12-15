"""add users and user scoping

Revision ID: 0002_add_users_and_scope_by_user
Revises: 0001_base_schema
Create Date: 2026-06-30 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0002_add_users_and_scope_by_user"
down_revision = "0001_base_schema"
branch_labels = None
depends_on = None

TELEMETRY_TABLES = ["services", "metrics", "incidents", "logs", "analysis_reports"]


def _has_rows(conn, table_name: str) -> bool:
    return conn.execute(sa.text(f"SELECT 1 FROM {table_name} LIMIT 1")).first() is not None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("hashed_password", sa.String(), nullable=False),
        sa.Column("registration_token", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("registration_token", name="uq_users_registration_token"),
    )
    op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=False)
    op.create_index(op.f("ix_users_registration_token"), "users", ["registration_token"], unique=False)

    bind = op.get_bind()
    has_existing_telemetry = any(_has_rows(bind, table_name) for table_name in TELEMETRY_TABLES)
    legacy_user_id = None

    if has_existing_telemetry:
        legacy_user_id = bind.execute(sa.text("SELECT id FROM users ORDER BY id LIMIT 1")).scalar()
        if legacy_user_id is None:
            bind.execute(
                sa.text(
                    "INSERT INTO users (email, hashed_password, registration_token) "
                    "VALUES (:email, :hashed_password, :registration_token)"
                ),
                {
                    "email": "legacy@local.invalid",
                    "hashed_password": "legacy-disabled",
                    "registration_token": "legacy-disabled-registration-token",
                },
            )
            legacy_user_id = bind.execute(
                sa.text("SELECT id FROM users WHERE email = :email"),
                {"email": "legacy@local.invalid"},
            ).scalar()

    for table_name in TELEMETRY_TABLES:
        op.add_column(table_name, sa.Column("user_id", sa.Integer(), nullable=True))

        if legacy_user_id is not None:
            bind.execute(
                sa.text(f"UPDATE {table_name} SET user_id = :user_id WHERE user_id IS NULL"),
                {"user_id": legacy_user_id},
            )

        with op.batch_alter_table(table_name) as batch_op:
            batch_op.alter_column("user_id", existing_type=sa.Integer(), nullable=False)
            batch_op.create_foreign_key(
                f"fk_{table_name}_user_id_users",
                "users",
                ["user_id"],
                ["id"],
            )
            if table_name == "services":
                batch_op.drop_constraint("uq_services_name", type_="unique")
                batch_op.create_unique_constraint(
                    "uq_services_user_name_hostname",
                    ["user_id", "name", "hostname"],
                )


def downgrade():
    with op.batch_alter_table("services") as batch_op:
        batch_op.drop_constraint("uq_services_user_name_hostname", type_="unique")
        batch_op.drop_constraint("fk_services_user_id_users", type_="foreignkey")
        batch_op.drop_column("user_id")
        batch_op.create_unique_constraint("uq_services_name", ["name"])

    for table_name in reversed(TELEMETRY_TABLES):
        if table_name == "services":
            continue
        with op.batch_alter_table(table_name) as batch_op:
            batch_op.drop_constraint(f"fk_{table_name}_user_id_users", type_="foreignkey")
            batch_op.drop_column("user_id")

    op.drop_index(op.f("ix_users_registration_token"), table_name="users")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_index(op.f("ix_users_id"), table_name="users")
    op.drop_table("users")
