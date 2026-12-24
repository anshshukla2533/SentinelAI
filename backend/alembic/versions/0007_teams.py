"""add workspace members, invitations, and incident assignees

Revision ID: 0007_teams
Revises: 0006_incident_workflow
Create Date: 2026-12-22 00:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "0007_teams"
down_revision = "0006_incident_workflow"
branch_labels = None
depends_on = None


def upgrade():
    members = op.create_table(
        "organization_members",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("org_id", "user_id", name="uq_organization_members_org_user"),
    )
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])

    op.create_table(
        "organization_invitations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(255), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("invited_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organization_invitations_org_id", "organization_invitations", ["org_id"])

    # SQLite cannot add a foreign key to an existing table, so this is a plain column.
    op.add_column("incidents", sa.Column("assignee_user_id", sa.Integer(), nullable=True))

    # Access used to follow the user who created a machine. Keep exactly that access.
    bind = op.get_bind()
    user_ids = [row[0] for row in bind.execute(sa.text("SELECT id FROM users ORDER BY id"))]
    organization_ids = {row[0] for row in bind.execute(sa.text("SELECT id FROM organizations"))}
    roles = {(f"user_{user_id}", user_id): "owner" for user_id in user_ids if f"user_{user_id}" in organization_ids}
    owned = {organization_id for organization_id, _ in roles}
    creators = bind.execute(
        sa.text("SELECT DISTINCT org_id, created_by_user_id FROM machines ORDER BY org_id, created_by_user_id")
    )
    for organization_id, user_id in creators.fetchall():
        if (organization_id, user_id) in roles:
            continue
        roles[(organization_id, user_id)] = "admin" if organization_id in owned else "owner"
        owned.add(organization_id)
    if roles:
        op.bulk_insert(
            members,
            [
                {"org_id": organization_id, "user_id": user_id, "role": role}
                for (organization_id, user_id), role in roles.items()
            ],
        )


def downgrade():
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("assignee_user_id")
    op.drop_table("organization_invitations")
    op.drop_table("organization_members")
