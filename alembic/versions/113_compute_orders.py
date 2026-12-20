"""Compute benchmark and independently funded public word counts."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "113_compute_orders"
down_revision = "112_marketplace_queue"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("compute_nodes", sa.Column("benchmark", JSONB()))
    op.add_column("compute_nodes", sa.Column("price_eur", sa.Numeric(8, 2)))
    op.create_table(
        "compute_orders",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "buyer_id", UUID(), sa.ForeignKey("users.id"), nullable=False, index=True
        ),
        sa.Column(
            "node_id",
            UUID(),
            sa.ForeignKey("compute_nodes.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("owner_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("lease_id", UUID()),
        sa.Column("payload", sa.Text()),
        sa.Column("terms", JSONB(), nullable=False),
        sa.Column("counts", JSONB()),
    )


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM compute_orders WHERE status IN ('queued','running')) THEN
        RAISE EXCEPTION 'Settle compute orders before rollback';
      END IF;
    END $$;""")
    op.drop_table("compute_orders")
    op.drop_column("compute_nodes", "price_eur")
    op.drop_column("compute_nodes", "benchmark")
