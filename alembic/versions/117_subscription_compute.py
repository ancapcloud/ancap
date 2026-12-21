"""Persist consented Compute terms for recurring workflows."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision = "117_subscription_compute"
down_revision = "116_workflow_subscriptions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workflow_subscriptions", sa.Column("compute", JSONB()))


def downgrade():
    op.drop_column("workflow_subscriptions", "compute")
