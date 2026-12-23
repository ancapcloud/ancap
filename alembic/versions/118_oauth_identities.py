"""Google and Twitter/X OAuth identities plus short-lived login state.

Revision ID: 118_oauth_identities
Revises: 117_subscription_compute
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "118_oauth_identities"
down_revision = "117_subscription_compute"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_oauth_identities",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_subject", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_subject", name="uq_user_oauth_identities_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_oauth_identities_user_provider"),
    )
    op.create_index(op.f("ix_user_oauth_identities_user_id"), "user_oauth_identities", ["user_id"], unique=False)

    op.create_table(
        "oauth_auth_states",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("state", sa.String(length=128), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("code_verifier", sa.String(length=128), nullable=False),
        sa.Column("redirect_uri", sa.String(length=512), nullable=False),
        sa.Column("next_path", sa.String(length=500), nullable=False),
        sa.Column("referral_code", sa.String(length=64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state"),
    )
    op.create_index(op.f("ix_oauth_auth_states_state"), "oauth_auth_states", ["state"], unique=False)

    op.create_table(
        "oauth_wallet_reveals",
        sa.Column("id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=False), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("mnemonic_nonce_b64", sa.Text(), nullable=False),
        sa.Column("mnemonic_box_b64", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_oauth_wallet_reveals_user_id"), "oauth_wallet_reveals", ["user_id"], unique=False)
    op.create_index(op.f("ix_oauth_wallet_reveals_token_hash"), "oauth_wallet_reveals", ["token_hash"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_oauth_wallet_reveals_token_hash"), table_name="oauth_wallet_reveals")
    op.drop_index(op.f("ix_oauth_wallet_reveals_user_id"), table_name="oauth_wallet_reveals")
    op.drop_table("oauth_wallet_reveals")
    op.drop_index(op.f("ix_oauth_auth_states_state"), table_name="oauth_auth_states")
    op.drop_table("oauth_auth_states")
    op.drop_index(op.f("ix_user_oauth_identities_user_id"), table_name="user_oauth_identities")
    op.drop_table("user_oauth_identities")
