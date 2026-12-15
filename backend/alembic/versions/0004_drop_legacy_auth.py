"""drop legacy password auth columns

Revision ID: 0004_drop_legacy_auth
Revises: 0003_orgs_machines
Create Date: 2026-12-16 00:00:00
"""

import secrets

from alembic import op
import sqlalchemy as sa


revision = "0004_drop_legacy_auth"
down_revision = "0003_orgs_machines"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    index_names = {index["name"] for index in inspector.get_indexes("users")}
    if "ix_users_registration_token" in index_names:
        op.drop_index("ix_users_registration_token", table_name="users")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_constraint("uq_users_registration_token", type_="unique")
        batch_op.drop_column("registration_token")
        batch_op.drop_column("hashed_password")


def downgrade():
    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(sa.Column("hashed_password", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("registration_token", sa.String(), nullable=True))

    bind = op.get_bind()
    user_ids = [row[0] for row in bind.execute(sa.text("SELECT id FROM users")).fetchall()]
    for user_id in user_ids:
        bind.execute(
            sa.text(
                "UPDATE users SET hashed_password = :hashed_password, registration_token = :registration_token "
                "WHERE id = :user_id"
            ),
            {
                "hashed_password": "legacy-disabled",
                "registration_token": f"legacy-{user_id}-{secrets.token_urlsafe(24)}",
                "user_id": user_id,
            },
        )

    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column("hashed_password", existing_type=sa.String(), nullable=False)
        batch_op.alter_column("registration_token", existing_type=sa.String(), nullable=False)
        batch_op.create_unique_constraint("uq_users_registration_token", ["registration_token"])

    op.create_index(op.f("ix_users_registration_token"), "users", ["registration_token"], unique=False)
