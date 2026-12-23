"""Allow free computer-help access without a 1 EUR / 100 ACP charge.

Revision ID: 122_computer_help_free
Revises: 121_computer_help
"""

import sqlalchemy as sa
from alembic import op

revision = "122_computer_help_free"
down_revision = "121_computer_help"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_computer_help_order_status", "computer_help_orders", type_="check")
    op.drop_constraint("ck_computer_help_order_price_eur", "computer_help_orders", type_="check")
    op.drop_constraint("ck_computer_help_order_charge_acp", "computer_help_orders", type_="check")
    op.create_check_constraint(
        "ck_computer_help_order_status",
        "computer_help_orders",
        "status IN ('active', 'paid', 'failed')",
    )
    op.create_check_constraint(
        "ck_computer_help_order_price_eur",
        "computer_help_orders",
        "price_eur >= 0",
    )
    op.create_check_constraint(
        "ck_computer_help_order_charge_acp",
        "computer_help_orders",
        "charge_acp >= 0",
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            "UPDATE computer_help_orders "
            "SET status = CASE WHEN status = 'active' THEN 'failed' ELSE status END, "
            "price_eur = 1.00, charge_acp = 100.00 "
            "WHERE status = 'active' OR price_eur <> 1.00 OR charge_acp <> 100.00"
        )
    )
    op.drop_constraint("ck_computer_help_order_status", "computer_help_orders", type_="check")
    op.drop_constraint("ck_computer_help_order_price_eur", "computer_help_orders", type_="check")
    op.drop_constraint("ck_computer_help_order_charge_acp", "computer_help_orders", type_="check")
    op.create_check_constraint(
        "ck_computer_help_order_status",
        "computer_help_orders",
        "status IN ('paid', 'failed')",
    )
    op.create_check_constraint(
        "ck_computer_help_order_price_eur",
        "computer_help_orders",
        "price_eur = 1.00",
    )
    op.create_check_constraint(
        "ck_computer_help_order_charge_acp",
        "computer_help_orders",
        "charge_acp = 100.00",
    )
