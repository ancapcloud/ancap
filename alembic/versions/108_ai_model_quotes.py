"""Buyer-scoped snapshots of indicative AI pricing."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "108_ai_model_quotes"
down_revision = "107_ai_provider_listings"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_model_quotes",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "buyer_id",
            UUID(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_id", UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("terms", JSONB(), nullable=False),
        sa.UniqueConstraint("buyer_id", "request_id", name="uq_ai_quote_request"),
    )


def downgrade():
    op.drop_table("ai_model_quotes")
