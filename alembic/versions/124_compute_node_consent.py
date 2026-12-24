"""Recorded owner consent required before compute-node registration.

Revision ID: 124_compute_node_consent
Revises: 123_home_chat_guest_cookie
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "124_compute_node_consent"
down_revision = "123_home_chat_guest_cookie"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "compute_node_consents",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "owner_id",
            UUID(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("terms_version", sa.String(32), nullable=False),
        sa.Column("unified_system", sa.Boolean(), nullable=False),
        sa.Column("spare_capacity", sa.Boolean(), nullable=False),
        sa.Column("acp_completed_work", sa.Boolean(), nullable=False),
        sa.Column("checked_model_classes", sa.Boolean(), nullable=False),
        sa.Column("pause_and_ceiling", sa.Boolean(), nullable=False),
        sa.Column("reassembly_opted_in", sa.Boolean(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "unified_system AND spare_capacity AND acp_completed_work "
            "AND checked_model_classes AND pause_and_ceiling AND reassembly_opted_in",
            name="ck_compute_node_consents_all_clauses",
        ),
    )
    op.create_index(
        "ix_compute_node_consents_owner_id",
        "compute_node_consents",
        ["owner_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_compute_node_consents_owner_id", table_name="compute_node_consents")
    op.drop_table("compute_node_consents")
