"""Paid computer and server help orders, commands, usage, and reports.

Revision ID: 121_computer_help
Revises: 120_home_chat_quotas
"""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

from alembic import op

revision = "121_computer_help"
down_revision = "120_home_chat_quotas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "computer_help_orders",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("user_id", UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("price_eur", sa.Numeric(8, 2), nullable=False),
        sa.Column("charge_acp", sa.Numeric(24, 2), nullable=False),
        sa.Column("ledger_event_id", UUID(), sa.ForeignKey("ledger_events.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("target IN ('computer', 'server')", name="ck_computer_help_order_target"),
        sa.CheckConstraint("status IN ('paid', 'failed')", name="ck_computer_help_order_status"),
        sa.CheckConstraint("price_eur = 1.00", name="ck_computer_help_order_price_eur"),
        sa.CheckConstraint("charge_acp = 100.00", name="ck_computer_help_order_charge_acp"),
        sa.CheckConstraint("status <> 'paid' OR paid_at IS NOT NULL", name="ck_computer_help_order_paid_at"),
    )
    op.create_index("ix_computer_help_orders_user_id", "computer_help_orders", ["user_id"])

    op.create_table(
        "computer_help_commands",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("user_id", UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", UUID(), sa.ForeignKey("computer_help_orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_code", sa.String(40), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("run_token", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("order_id", name="uq_computer_help_commands_order_id"),
        sa.UniqueConstraint("command_code", name="uq_computer_help_commands_command_code"),
        sa.UniqueConstraint("token_hash", name="uq_computer_help_commands_token_hash"),
    )
    op.create_index("ix_computer_help_commands_user_id", "computer_help_commands", ["user_id"])
    op.create_index("ix_computer_help_commands_command_code", "computer_help_commands", ["command_code"])

    op.create_table(
        "computer_help_usage",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("user_id", UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", UUID(), sa.ForeignKey("computer_help_commands.id", ondelete="SET NULL"), nullable=True),
        sa.Column("order_id", UUID(), sa.ForeignKey("computer_help_orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("os_name", sa.String(16), nullable=True),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("details", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_computer_help_usage_user_id", "computer_help_usage", ["user_id"])
    op.create_index("ix_computer_help_usage_command_id", "computer_help_usage", ["command_id"])
    op.create_index("ix_computer_help_usage_action", "computer_help_usage", ["action"])
    op.create_index("ix_computer_help_usage_created_at", "computer_help_usage", ["created_at"])

    op.create_table(
        "computer_help_reports",
        sa.Column("id", UUID(), primary_key=True),
        sa.Column("user_id", UUID(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", UUID(), sa.ForeignKey("computer_help_commands.id", ondelete="SET NULL"), nullable=True),
        sa.Column("order_id", UUID(), sa.ForeignKey("computer_help_orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target", sa.String(16), nullable=False),
        sa.Column("os_name", sa.String(16), nullable=True),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_computer_help_reports_user_id", "computer_help_reports", ["user_id"])
    op.create_index("ix_computer_help_reports_created_at", "computer_help_reports", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_computer_help_reports_created_at", table_name="computer_help_reports")
    op.drop_index("ix_computer_help_reports_user_id", table_name="computer_help_reports")
    op.drop_table("computer_help_reports")
    op.drop_index("ix_computer_help_usage_created_at", table_name="computer_help_usage")
    op.drop_index("ix_computer_help_usage_action", table_name="computer_help_usage")
    op.drop_index("ix_computer_help_usage_command_id", table_name="computer_help_usage")
    op.drop_index("ix_computer_help_usage_user_id", table_name="computer_help_usage")
    op.drop_table("computer_help_usage")
    op.drop_index("ix_computer_help_commands_command_code", table_name="computer_help_commands")
    op.drop_index("ix_computer_help_commands_user_id", table_name="computer_help_commands")
    op.drop_table("computer_help_commands")
    op.drop_index("ix_computer_help_orders_user_id", table_name="computer_help_orders")
    op.drop_table("computer_help_orders")
