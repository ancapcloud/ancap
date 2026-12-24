"""Governed learning cycle and checked internet-model intake.

Revision ID: 133_compute_learning_models
Revises: 132_connect_earn_setup
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "133_compute_learning_models"
down_revision = "132_connect_earn_setup"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "compute_model_checks",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("owner_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("node_id", UUID(), sa.ForeignKey("compute_nodes.id"), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("model_class", sa.String(32), nullable=False),
        sa.Column("publisher", sa.String(80), nullable=True),
        sa.Column("license", sa.String(64), nullable=True),
        sa.Column("checksum", sa.String(128), nullable=True),
        sa.Column("source_ok", sa.Boolean(), nullable=False),
        sa.Column("license_ok", sa.Boolean(), nullable=False),
        sa.Column("safety_ok", sa.Boolean(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("detail", sa.String(180), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_compute_model_checks_node_id",
        "compute_model_checks",
        ["node_id"],
    )
    op.create_index(
        "ix_compute_model_checks_owner_id",
        "compute_model_checks",
        ["owner_id"],
    )
    op.create_index(
        "ix_compute_model_checks_source_model",
        "compute_model_checks",
        ["source", "model"],
    )

    op.create_table(
        "compute_model_class_consents",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("owner_id", UUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("node_id", UUID(), sa.ForeignKey("compute_nodes.id"), nullable=False),
        sa.Column("model_class", sa.String(32), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "node_id",
            "source",
            "model",
            name="uq_compute_model_class_consents_node_model",
        ),
    )
    op.create_index(
        "ix_compute_model_class_consents_owner_id",
        "compute_model_class_consents",
        ["owner_id"],
    )

    op.create_table(
        "compute_learning_states",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("live_source", sa.String(32), nullable=True),
        sa.Column("live_model", sa.String(128), nullable=True),
        sa.Column("previous_source", sa.String(32), nullable=True),
        sa.Column("previous_model", sa.String(128), nullable=True),
        sa.Column("candidate_source", sa.String(32), nullable=True),
        sa.Column("candidate_model", sa.String(128), nullable=True),
        sa.Column("quality", JSONB(), nullable=True),
        sa.Column("baseline_quality", JSONB(), nullable=True),
        sa.Column("last_cycle", JSONB(), nullable=True),
        sa.Column("rolled_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "compute_learning_outcomes",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("ref_id", UUID(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("refused", sa.Boolean(), nullable=False),
        sa.Column("repeated", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("model", sa.String(128), nullable=True),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "kind",
            "ref_id",
            name="uq_compute_learning_outcomes_kind_ref",
        ),
    )


def downgrade() -> None:
    op.drop_table("compute_learning_outcomes")
    op.drop_table("compute_learning_states")
    op.drop_index(
        "ix_compute_model_class_consents_owner_id",
        table_name="compute_model_class_consents",
    )
    op.drop_table("compute_model_class_consents")
    op.drop_index(
        "ix_compute_model_checks_source_model", table_name="compute_model_checks"
    )
    op.drop_index("ix_compute_model_checks_owner_id", table_name="compute_model_checks")
    op.drop_index("ix_compute_model_checks_node_id", table_name="compute_model_checks")
    op.drop_table("compute_model_checks")
