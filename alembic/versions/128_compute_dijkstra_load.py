"""Persist Dijkstra assignment load so one free node does not take the queue.

Revision ID: 128_compute_dijkstra_load
Revises: 127_compute_health_reserve
"""

import sqlalchemy as sa

from alembic import op

revision = "128_compute_dijkstra_load"
down_revision = "127_compute_health_reserve"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compute_nodes",
        sa.Column(
            "routing_load",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.create_check_constraint(
        "ck_compute_nodes_routing_load",
        "compute_nodes",
        "routing_load >= 0",
    )
    op.alter_column("compute_nodes", "routing_load", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_compute_nodes_routing_load", "compute_nodes", type_="check"
    )
    op.drop_column("compute_nodes", "routing_load")
