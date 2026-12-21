"""One-shot seller consent and encrypted buyer answers."""

import sqlalchemy as sa

from alembic import op

revision = "110_ai_paid_calls"
down_revision = "109_ai_model_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "ai_provider_listings", sa.Column("paid_consent_at", sa.DateTime(timezone=True))
    )
    op.add_column("ai_model_orders", sa.Column("result_box", sa.Text()))


def downgrade():
    op.drop_column("ai_model_orders", "result_box")
    op.drop_column("ai_provider_listings", "paid_consent_at")
