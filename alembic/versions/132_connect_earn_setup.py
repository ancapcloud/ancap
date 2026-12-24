"""One-command node setup tickets for the public connect-earn page.

Revision ID: 132_connect_earn_setup
Revises: 131_compute_job_result
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "132_connect_earn_setup"
down_revision = "131_compute_job_result"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "compute_node_setups",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "owner_id",
            UUID(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("setup_code", sa.String(40), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("run_token", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "node_id",
            UUID(),
            sa.ForeignKey("compute_nodes.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_compute_node_setups_owner_id",
        "compute_node_setups",
        ["owner_id"],
        unique=True,
    )
    op.create_index(
        "ix_compute_node_setups_setup_code",
        "compute_node_setups",
        ["setup_code"],
        unique=True,
    )
    op.create_index(
        "ix_compute_node_setups_token_hash",
        "compute_node_setups",
        ["token_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_compute_node_setups_token_hash", table_name="compute_node_setups")
    op.drop_index("ix_compute_node_setups_setup_code", table_name="compute_node_setups")
    op.drop_index("ix_compute_node_setups_owner_id", table_name="compute_node_setups")
    op.drop_table("compute_node_setups")
