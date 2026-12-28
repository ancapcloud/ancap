"""Archive the exact response when an inquiry is reopened."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "138_business_reviews"
down_revision = "137_business_pilot"


def upgrade():
    op.add_column("business_inquiries", sa.Column("approved_at", sa.DateTime(timezone=True)))
    op.create_table(
        "business_reviews",
        sa.Column("inquiry_id", UUID(), sa.ForeignKey("business_inquiries.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("version", sa.Integer(), primary_key=True),
        sa.Column("draft", sa.Text(), nullable=False),
        sa.Column("approved_by", UUID(), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("reopened_by", UUID(), nullable=False),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
    )


def downgrade():
    op.drop_table("business_reviews")
    op.drop_column("business_inquiries", "approved_at")
