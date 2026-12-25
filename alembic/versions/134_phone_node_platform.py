"""Mark compute nodes that joined from a phone.

Revision ID: 134_phone_node_platform
Revises: 133_compute_learning_models
"""

import sqlalchemy as sa

from alembic import op

revision = "134_phone_node_platform"
down_revision = "133_compute_learning_models"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compute_nodes",
        sa.Column(
            "platform",
            sa.String(16),
            nullable=False,
            server_default="computer",
        ),
    )


def downgrade() -> None:
    op.drop_column("compute_nodes", "platform")
