"""Organization calendar and opt-in automation."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "137_business_pilot"
down_revision = "136_business_inquiries"


def upgrade():
    op.add_column("business_inquiries", sa.Column("appointment", sa.DateTime(timezone=True)))
    op.create_unique_constraint("uq_business_slot", "business_inquiries", ["org_id", "appointment"])
    op.create_table(
        "business_plans",
        sa.Column("org_id", UUID(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("mailbox", sa.String(64)),
        sa.Column("cursor_uid", sa.BigInteger()),
        sa.Column("imported", sa.Integer(), nullable=False),
        sa.Column("notice_key", sa.String(128)),
    )


def downgrade():
    op.drop_table("business_plans")
    op.drop_constraint("uq_business_slot", "business_inquiries", type_="unique")
    op.drop_column("business_inquiries", "appointment")
