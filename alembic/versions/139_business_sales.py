"""Website intake, sales tracking and studio consent."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "139_business_sales"
down_revision = "138_business_reviews"

fields = {
    "contact_email": sa.String(254), "contact_name": sa.String(120), "source": sa.String(16),
    "offer_title": sa.String(240), "net_cents": sa.Integer(), "tax_bp": sa.Integer(),
    "deal_state": sa.String(16), "paid_at": sa.DateTime(timezone=True),
}


def upgrade():
    for key, typ in fields.items():
        op.add_column("business_inquiries", sa.Column(key, typ))
    op.create_index("ix_business_inquiries_contact_email", "business_inquiries", ["contact_email"])
    for key in ("business_form", "studio_code"):
        op.add_column("organizations", sa.Column(key, sa.String(64)))
        op.create_unique_constraint("uq_organizations_" + key, "organizations", [key])
    op.add_column("organizations", sa.Column("studio_id", UUID()))
    op.create_foreign_key("fk_org_studio", "organizations", "organizations", ["studio_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_organizations_studio_id", "organizations", ["studio_id"])


def downgrade():
    for key in ("studio_id", "studio_code", "business_form"):
        op.drop_column("organizations", key)
    for key in fields:
        op.drop_column("business_inquiries", key)
