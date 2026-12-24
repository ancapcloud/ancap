"""Add foreign keys already declared on models but missing from earlier migrations.

Revision ID: 126_missing_model_foreign_keys
Revises: 123_home_chat_guest_cookie
"""

from alembic import op

revision = "126_missing_model_foreign_keys"
down_revision = "123_home_chat_guest_cookie"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_organization_members_org_id_organizations",
        "organization_members",
        "organizations",
        ["org_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_organization_members_user_id_users",
        "organization_members",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_webhook_endpoints_owner_user_id_users",
        "webhook_endpoints",
        "users",
        ["owner_user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_webhook_endpoints_org_id_organizations",
        "webhook_endpoints",
        "organizations",
        ["org_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_webhook_deliveries_webhook_endpoint_id_webhook_endpoints",
        "webhook_deliveries",
        "webhook_endpoints",
        ["webhook_endpoint_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_mobile_devices_user_id_users",
        "mobile_devices",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_source_quotas_project_id_workflow_projects",
        "source_quotas",
        "workflow_projects",
        ["project_id"],
        ["id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_source_quotas_project_id_workflow_projects",
        "source_quotas",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_mobile_devices_user_id_users",
        "mobile_devices",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_webhook_deliveries_webhook_endpoint_id_webhook_endpoints",
        "webhook_deliveries",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_webhook_endpoints_org_id_organizations",
        "webhook_endpoints",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_webhook_endpoints_owner_user_id_users",
        "webhook_endpoints",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_organization_members_user_id_users",
        "organization_members",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_organization_members_org_id_organizations",
        "organization_members",
        type_="foreignkey",
    )
