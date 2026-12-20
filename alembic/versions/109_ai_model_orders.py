"""Escrow and review lifecycle for AI quotes."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "109_ai_model_orders"
down_revision = "108_ai_model_quotes"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_model_orders",
        sa.Column(
            "quote_id",
            UUID(),
            sa.ForeignKey("ai_model_quotes.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("manual", sa.Boolean(), nullable=False),
        sa.Column("criteria", sa.String(500), nullable=False),
        sa.Column("charge_acp", sa.Numeric(24, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), index=True),
        sa.Column("history", JSONB(), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved','review','disputed','paid','refunded')",
            name="ck_ai_order_status",
        ),
        sa.CheckConstraint("charge_acp > 0", name="ck_ai_order_charge"),
    )


def downgrade():
    op.drop_table("ai_model_orders")
