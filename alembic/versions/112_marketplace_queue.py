"""Persistent paid workflow leases and public compute pilot."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "112_marketplace_queue"
down_revision = "111_ai_workflows"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("ai_model_orders", sa.Column("ready_at", sa.DateTime(timezone=True)))
    op.create_index("ix_ai_model_orders_ready_at", "ai_model_orders", ["ready_at"])
    op.create_table(
        "compute_nodes",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "owner_id", UUID(), sa.ForeignKey("users.id"), nullable=False, index=True
        ),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("token_digest", sa.String(64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True)),
        sa.Column("metrics", JSONB()),
    )
    op.create_table(
        "compute_jobs",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("requester_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("node_id", UUID(), sa.ForeignKey("compute_nodes.id"), index=True),
        sa.Column("lease_id", UUID()),
        sa.Column("lease_until", sa.DateTime(timezone=True), index=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("reward", JSONB()),
    )


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM ai_model_orders WHERE ready_at IS NOT NULL)
        OR EXISTS (SELECT 1 FROM compute_jobs WHERE status IN ('queued','running')) THEN
        RAISE EXCEPTION 'Drain marketplace queues before rollback';
      END IF;
    END $$;""")
    op.drop_table("compute_jobs")
    op.drop_table("compute_nodes")
    op.drop_column("ai_model_orders", "ready_at")
