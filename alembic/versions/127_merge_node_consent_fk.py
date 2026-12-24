"""Merge node-consent and missing foreign-key migration branches.

Revision ID: 127_merge_node_consent_fk
Revises: 124_compute_node_consent, 126_missing_model_foreign_keys

Both revisions extend 123 independently. Master already applied 126; this
branch adds 124. Keep both applied histories and restore a single head.
"""

revision = "127_merge_node_consent_fk"
down_revision = ("124_compute_node_consent", "126_missing_model_foreign_keys")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
