"""Explicit catalog visibility and capped workflow schedules."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "116_workflow_subscriptions"
down_revision = "115_workflow_recipes"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workflow_recipes", sa.Column("title", sa.String(100)))
    op.add_column("workflow_recipes", sa.Column("publication", UUID()))
    op.create_table(
        "workflow_subscriptions",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("buyer_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "recipe_id", UUID(), sa.ForeignKey("workflow_recipes.id"), nullable=False
        ),
        sa.Column("publication", UUID(), nullable=False),
        sa.Column("pause_reason", sa.String(24)),
        sa.Column("requested_runs", sa.Integer(), nullable=False),
        sa.Column("interval_hours", sa.Integer(), nullable=False),
        sa.Column("remaining", sa.Integer(), nullable=False),
        sa.Column("cap_acp", sa.Numeric(24, 2), nullable=False),
        sa.Column("used_acp", sa.Numeric(24, 2), nullable=False),
        sa.Column("per_run", sa.Numeric(24, 2), nullable=False),
        sa.Column("next_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("last_quote_id", UUID(), sa.ForeignKey("ai_model_quotes.id")),
        sa.Index("ix_subscription_owner_recipe", "buyer_id", "recipe_id"),
    )


def downgrade():
    op.drop_table("workflow_subscriptions")
    op.drop_column("workflow_recipes", "publication")
    op.drop_column("workflow_recipes", "title")
