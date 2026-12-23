"""Persist Ask ANCAP guest and signed-in answer quotas."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

from alembic import op

revision = "120_home_chat_quotas"
down_revision = "119_oauth_encrypt_at_rest"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "home_chat_quotas",
        sa.Column("id", UUID(as_uuid=False), primary_key=True),
        sa.Column("subject_kind", sa.String(length=16), nullable=False),
        sa.Column("subject_key", sa.String(length=80), nullable=False),
        sa.Column("window_key", sa.String(length=16), nullable=False),
        sa.Column("answer_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("answer_count >= 0", name="ck_home_chat_quota_count"),
        sa.CheckConstraint("subject_kind IN ('guest_ip', 'user')", name="ck_home_chat_quota_kind"),
        sa.UniqueConstraint("subject_kind", "subject_key", "window_key", name="uq_home_chat_quota_subject"),
    )


def downgrade() -> None:
    op.drop_table("home_chat_quotas")
