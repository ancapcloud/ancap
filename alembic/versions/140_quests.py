"""Quest campaigns and scheduled reports."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "140_quests"
down_revision = "139_business_sales"


def upgrade():
    op.create_table("quest_campaigns",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("owner", UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("brief", sa.Text(), nullable=False),
        sa.Column("entries", JSONB(), nullable=False),
        sa.Column("reports", JSONB(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("due", sa.DateTime(timezone=True), index=True),
        sa.Column("expires", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_table("quest_campaigns")
