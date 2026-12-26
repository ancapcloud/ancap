"""Model download consent and the ANCAP splicing task compute grant.

Revision ID: 135_splice_compute_grant
Revises: 134_phone_node_platform
"""

from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "135_splice_compute_grant"
down_revision = "134_phone_node_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compute_node_consents",
        sa.Column(
            "model_download",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    grants = op.create_table(
        "compute_grants",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("task_id", sa.String(64), nullable=False, unique=True),
        sa.Column("sponsor", sa.String(64), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("budget_acp", sa.Numeric(36, 18), nullable=False),
        sa.Column("funded_acp", sa.Numeric(36, 18), nullable=False),
        sa.Column("paid_acp", sa.Numeric(36, 18), nullable=False),
        sa.Column("public_chat_free", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "budget_acp > 0 AND funded_acp >= 0 AND funded_acp <= budget_acp "
            "AND paid_acp >= 0 AND paid_acp <= funded_acp",
            name="ck_compute_grants_amounts",
        ),
        sa.CheckConstraint("public_chat_free", name="ck_compute_grants_free_chat"),
    )
    op.bulk_insert(
        grants,
        [
            {
                "id": "e3a1bfd0-2200-5212-aaa0-1397dffeb829",
                "task_id": "splice-shortened-protein",
                "sponsor": "ANCAP",
                "purpose": (
                    "ANCAP compute to solve and check the classroom splicing task "
                    "«Загадка укороченного белка»."
                ),
                "budget_acp": 100000,
                "funded_acp": 0,
                "paid_acp": 0,
                "public_chat_free": True,
                "created_at": datetime(2026, 12, 26, tzinfo=UTC),
            }
        ],
    )
    op.create_table(
        "compute_splice_runs",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "grant_id", UUID(), sa.ForeignKey("compute_grants.id"), nullable=False
        ),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("reference", JSONB(), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_compute_splice_runs_grant_id", "compute_splice_runs", ["grant_id"]
    )
    op.create_table(
        "compute_splice_attempts",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column(
            "run_id", UUID(), sa.ForeignKey("compute_splice_runs.id"), nullable=False
        ),
        sa.Column(
            "node_id", UUID(), sa.ForeignKey("compute_nodes.id"), nullable=False
        ),
        sa.Column("owner_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("device", sa.String(8), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("lease_id", UUID()),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answer", sa.Text()),
        sa.Column("comparison", JSONB()),
        sa.Column("paid_acp", sa.Numeric(36, 18), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "run_id", "node_id", name="uq_compute_splice_attempt_run_node"
        ),
        sa.CheckConstraint(
            "paid_acp >= 0 AND (paid_acp = 0 OR status = 'verified')",
            name="ck_compute_splice_attempt_payment",
        ),
    )
    op.create_index(
        "ix_compute_splice_attempts_run_id", "compute_splice_attempts", ["run_id"]
    )
    op.create_index(
        "ix_compute_splice_attempts_node_id", "compute_splice_attempts", ["node_id"]
    )


def downgrade() -> None:
    funded = op.get_bind().execute(
        sa.text("SELECT count(*) FROM compute_grants WHERE funded_acp > 0 OR paid_acp > 0")
    ).scalar()
    if funded:
        raise RuntimeError("Cannot remove a funded compute grant")
    op.drop_table("compute_splice_attempts")
    op.drop_table("compute_splice_runs")
    op.drop_table("compute_grants")
    op.drop_column("compute_node_consents", "model_download")
