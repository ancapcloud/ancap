"""Allow Ask ANCAP guest quotas keyed by a browser guest cookie."""

from alembic import op

revision = "123_home_chat_guest_cookie"
down_revision = "122_computer_help_free"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_home_chat_quota_kind", "home_chat_quotas", type_="check")
    op.create_check_constraint(
        "ck_home_chat_quota_kind",
        "home_chat_quotas",
        "subject_kind IN ('guest_ip', 'guest_id', 'user')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM home_chat_quotas WHERE subject_kind = 'guest_id'")
    op.drop_constraint("ck_home_chat_quota_kind", "home_chat_quotas", type_="check")
    op.create_check_constraint(
        "ck_home_chat_quota_kind",
        "home_chat_quotas",
        "subject_kind IN ('guest_ip', 'user')",
    )
