"""Paid text workflow routing and call budgets."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "111_ai_workflows"
down_revision = "110_ai_paid_calls"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ai_model_orders", sa.Column("routing", JSONB()))
    op.add_column(
        "ai_provider_listings",
        sa.Column("calls_left", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        "UPDATE ai_provider_listings SET calls_left=1 WHERE paid_consent_at IS NOT NULL"
    )


def downgrade():
    # The previous code would pay the original seller instead of a successful backup.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM ai_model_orders
                WHERE routing IS NOT NULL AND status NOT IN ('paid', 'refunded')
            ) THEN
                RAISE EXCEPTION 'Resolve outstanding routed AI orders before downgrade';
            END IF;
        END $$;
    """)
    op.execute(
        "UPDATE ai_provider_listings SET paid_consent_at=NULL WHERE calls_left>1"
    )
    op.drop_column("ai_provider_listings", "calls_left")
    op.drop_column("ai_model_orders", "routing")
