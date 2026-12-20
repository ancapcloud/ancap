"""Verified AI offers backed by existing encrypted workflow connections."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID
from alembic import op

revision = "107_ai_provider_listings"
down_revision = "106_renewal_events_rop04"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_provider_listings",
        sa.Column("id", UUID(as_uuid=False), primary_key=True),
        sa.Column(
            "connection_id",
            UUID(as_uuid=False),
            sa.ForeignKey("workflow_connections.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("price_eur", sa.Numeric(12, 2), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True)),
        sa.Column("latency_ms", sa.Integer),
        sa.CheckConstraint("price_eur > 0", name="ck_ai_listing_price"),
    )
    op.create_index(
        "ix_ai_listing_catalog", "ai_provider_listings", ["status", "checked_at"]
    )


def downgrade():
    op.drop_table("ai_provider_listings")
