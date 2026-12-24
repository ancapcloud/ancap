"""Hold joined spare nodes in the health reserve before optional jobs.

Revision ID: 127_compute_health_reserve
Revises: 125_compute_node_owner_controls
"""

import sqlalchemy as sa

from alembic import op

revision = "127_compute_health_reserve"
down_revision = "125_compute_node_owner_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compute_nodes",
        sa.Column("reserve_purpose", sa.String(16), nullable=True),
    )
    op.create_check_constraint(
        "ck_compute_nodes_reserve_purpose",
        "compute_nodes",
        "reserve_purpose IS NULL OR reserve_purpose IN "
        "('health', 'queue', 'fallback', 'reroute', 'burst')",
    )
    op.create_index(
        "ix_compute_nodes_reserve_purpose",
        "compute_nodes",
        ["reserve_purpose"],
    )


def downgrade() -> None:
    op.drop_index("ix_compute_nodes_reserve_purpose", table_name="compute_nodes")
    op.drop_constraint(
        "ck_compute_nodes_reserve_purpose", "compute_nodes", type_="check"
    )
    op.drop_column("compute_nodes", "reserve_purpose")
