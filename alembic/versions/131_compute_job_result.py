"""Store the coordinator result and failed node attempts for a compute job.

Revision ID: 131_compute_job_result
Revises: 130_compute_dijkstra_load
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "131_compute_job_result"
down_revision = "130_compute_dijkstra_load"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("compute_jobs", sa.Column("result", JSONB(), nullable=True))
    op.add_column("compute_jobs", sa.Column("tried_nodes", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("compute_jobs", "tried_nodes")
    op.drop_column("compute_jobs", "result")
