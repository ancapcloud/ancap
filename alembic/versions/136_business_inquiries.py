"""Organization inbox for ANCAP Business."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "136_business_inquiries"
down_revision = "135_splice_compute_grant"


def upgrade():
    op.create_table(
        "business_inquiries",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("org_id", UUID(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("analysis", sa.JSON()),
        sa.Column("draft", sa.Text(), nullable=False),
        sa.Column("approved_by", UUID()),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("business_inquiries")
