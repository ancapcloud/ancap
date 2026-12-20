"""Opt-in fixed model trials."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "114_compute_trials"
down_revision = "113_compute_orders"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "compute_trials",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("requester_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "first_id", UUID(), sa.ForeignKey("compute_nodes.id"), nullable=False
        ),
        sa.Column(
            "second_id", UUID(), sa.ForeignKey("compute_nodes.id"), nullable=False
        ),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("parts", JSONB(), nullable=False),
        sa.Column("result", sa.Integer()),
    )


def downgrade():
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM compute_orders WHERE status IN ('queued','running') AND terms->>'operation' <> 'count') THEN
        RAISE EXCEPTION 'Finish outstanding catalog orders before rollback';
      END IF;
    END $$;""")
    op.execute(
        "UPDATE compute_nodes SET price_eur=NULL WHERE benchmark->>'operation'<>'count'"
    )
    op.drop_table("compute_trials")
