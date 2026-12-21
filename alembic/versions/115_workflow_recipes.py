"""Immutable workflow recipes shared by ID."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "115_workflow_recipes"
down_revision = "114_compute_trials"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workflow_recipes",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("author_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("steps", JSONB(), nullable=False),
        sa.Column("price_eur", sa.Numeric(8, 2), nullable=False),
    )


def downgrade():
    op.drop_table("workflow_recipes")
