"""Owner pause and spare-capacity ceiling for compute nodes.

Revision ID: 128_compute_node_owner_controls
Revises: 127_merge_node_consent_fk
"""

import sqlalchemy as sa

from alembic import op

revision = "128_compute_node_owner_controls"
down_revision = "127_merge_node_consent_fk"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "compute_nodes",
        sa.Column("paused", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "compute_nodes",
        sa.Column(
            "ceiling_cpu_percent",
            sa.Integer(),
            nullable=False,
            server_default="90",
        ),
    )
    op.add_column(
        "compute_nodes",
        sa.Column(
            "ceiling_ram_spare_mb",
            sa.Integer(),
            nullable=False,
            server_default="128",
        ),
    )
    op.add_column("compute_nodes", sa.Column("ceiling_jobs_per_day", sa.Integer()))
    op.add_column("compute_nodes", sa.Column("ceiling_hour_start", sa.Integer()))
    op.add_column("compute_nodes", sa.Column("ceiling_hour_end", sa.Integer()))
    op.add_column(
        "compute_nodes",
        sa.Column(
            "ceiling_jobs_used",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column("compute_nodes", sa.Column("ceiling_jobs_day", sa.String(10)))
    op.create_check_constraint(
        "ck_compute_nodes_ceiling_cpu_percent",
        "compute_nodes",
        "ceiling_cpu_percent >= 1 AND ceiling_cpu_percent <= 90",
    )
    op.create_check_constraint(
        "ck_compute_nodes_ceiling_ram_spare_mb",
        "compute_nodes",
        "ceiling_ram_spare_mb >= 128",
    )
    op.create_check_constraint(
        "ck_compute_nodes_ceiling_jobs_per_day",
        "compute_nodes",
        "ceiling_jobs_per_day IS NULL OR (ceiling_jobs_per_day >= 1 AND ceiling_jobs_per_day <= 50)",
    )
    op.create_check_constraint(
        "ck_compute_nodes_ceiling_hours",
        "compute_nodes",
        "(ceiling_hour_start IS NULL AND ceiling_hour_end IS NULL) OR "
        "(ceiling_hour_start >= 0 AND ceiling_hour_start <= 23 AND "
        "ceiling_hour_end >= 0 AND ceiling_hour_end <= 23)",
    )
    op.alter_column("compute_nodes", "paused", server_default=None)
    op.alter_column("compute_nodes", "ceiling_cpu_percent", server_default=None)
    op.alter_column("compute_nodes", "ceiling_ram_spare_mb", server_default=None)
    op.alter_column("compute_nodes", "ceiling_jobs_used", server_default=None)


def downgrade() -> None:
    op.drop_constraint("ck_compute_nodes_ceiling_hours", "compute_nodes", type_="check")
    op.drop_constraint(
        "ck_compute_nodes_ceiling_jobs_per_day", "compute_nodes", type_="check"
    )
    op.drop_constraint(
        "ck_compute_nodes_ceiling_ram_spare_mb", "compute_nodes", type_="check"
    )
    op.drop_constraint(
        "ck_compute_nodes_ceiling_cpu_percent", "compute_nodes", type_="check"
    )
    op.drop_column("compute_nodes", "ceiling_jobs_day")
    op.drop_column("compute_nodes", "ceiling_jobs_used")
    op.drop_column("compute_nodes", "ceiling_hour_end")
    op.drop_column("compute_nodes", "ceiling_hour_start")
    op.drop_column("compute_nodes", "ceiling_jobs_per_day")
    op.drop_column("compute_nodes", "ceiling_ram_spare_mb")
    op.drop_column("compute_nodes", "ceiling_cpu_percent")
    op.drop_column("compute_nodes", "paused")
