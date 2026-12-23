"""Encrypt OAuth identity, email, state, and PKCE verifier at rest.

Revision ID: 119_oauth_encrypt_at_rest
Revises: 118_oauth_identities
"""

from alembic import op
import sqlalchemy as sa


revision = "119_oauth_encrypt_at_rest"
down_revision = "118_oauth_identities"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_oauth_identities", sa.Column("provider_subject_hash", sa.String(length=64), nullable=True))
    op.add_column("user_oauth_identities", sa.Column("provider_subject_nonce_b64", sa.Text(), nullable=True))
    op.add_column("user_oauth_identities", sa.Column("provider_subject_box_b64", sa.Text(), nullable=True))
    op.add_column("user_oauth_identities", sa.Column("email_nonce_b64", sa.Text(), nullable=True))
    op.add_column("user_oauth_identities", sa.Column("email_box_b64", sa.Text(), nullable=True))

    op.add_column("oauth_auth_states", sa.Column("state_hash", sa.String(length=64), nullable=True))
    op.add_column("oauth_auth_states", sa.Column("code_verifier_nonce_b64", sa.Text(), nullable=True))
    op.add_column("oauth_auth_states", sa.Column("code_verifier_box_b64", sa.Text(), nullable=True))

    bind = op.get_bind()
    identity_rows = bind.execute(
        sa.text("SELECT id, provider, provider_subject, email FROM user_oauth_identities")
    ).mappings().all()
    state_rows = bind.execute(sa.text("SELECT id, state, code_verifier FROM oauth_auth_states")).mappings().all()

    if identity_rows or state_rows:
        from app.services.oauth_login import (
            encrypt_oauth_field,
            oauth_state_hash,
            oauth_subject_hash,
            require_oauth_storage_keys,
        )

        require_oauth_storage_keys()
        for row in identity_rows:
            provider = row["provider"]
            subject = row["provider_subject"]
            nonce, box = encrypt_oauth_field(subject, aad=f"oauth-subject:{provider}".encode("utf-8"))
            email_nonce = None
            email_box = None
            if row["email"]:
                email_nonce, email_box = encrypt_oauth_field(
                    row["email"],
                    aad=f"oauth-email:{provider}".encode("utf-8"),
                )
            bind.execute(
                sa.text(
                    """
                    UPDATE user_oauth_identities
                    SET provider_subject_hash = :subject_hash,
                        provider_subject_nonce_b64 = :subject_nonce,
                        provider_subject_box_b64 = :subject_box,
                        email_nonce_b64 = :email_nonce,
                        email_box_b64 = :email_box
                    WHERE id = :id
                    """
                ),
                {
                    "id": row["id"],
                    "subject_hash": oauth_subject_hash(provider, subject),
                    "subject_nonce": nonce,
                    "subject_box": box,
                    "email_nonce": email_nonce,
                    "email_box": email_box,
                },
            )
        for row in state_rows:
            nonce, box = encrypt_oauth_field(row["code_verifier"], aad=b"oauth-pkce-verifier")
            bind.execute(
                sa.text(
                    """
                    UPDATE oauth_auth_states
                    SET state_hash = :state_hash,
                        code_verifier_nonce_b64 = :nonce,
                        code_verifier_box_b64 = :box
                    WHERE id = :id
                    """
                ),
                {
                    "id": row["id"],
                    "state_hash": oauth_state_hash(row["state"]),
                    "nonce": nonce,
                    "box": box,
                },
            )

    op.drop_constraint("uq_user_oauth_identities_provider_subject", "user_oauth_identities", type_="unique")
    op.drop_column("user_oauth_identities", "provider_subject")
    op.drop_column("user_oauth_identities", "email")
    op.alter_column("user_oauth_identities", "provider_subject_hash", existing_type=sa.String(length=64), nullable=False)
    op.alter_column("user_oauth_identities", "provider_subject_nonce_b64", existing_type=sa.Text(), nullable=False)
    op.alter_column("user_oauth_identities", "provider_subject_box_b64", existing_type=sa.Text(), nullable=False)
    op.create_unique_constraint(
        "uq_user_oauth_identities_provider_subject_hash",
        "user_oauth_identities",
        ["provider", "provider_subject_hash"],
    )

    op.drop_index(op.f("ix_oauth_auth_states_state"), table_name="oauth_auth_states")
    op.drop_constraint("oauth_auth_states_state_key", "oauth_auth_states", type_="unique")
    op.drop_column("oauth_auth_states", "state")
    op.drop_column("oauth_auth_states", "code_verifier")
    op.alter_column("oauth_auth_states", "state_hash", existing_type=sa.String(length=64), nullable=False)
    op.alter_column("oauth_auth_states", "code_verifier_nonce_b64", existing_type=sa.Text(), nullable=False)
    op.alter_column("oauth_auth_states", "code_verifier_box_b64", existing_type=sa.Text(), nullable=False)
    op.create_unique_constraint("oauth_auth_states_state_hash_key", "oauth_auth_states", ["state_hash"])
    op.create_index(op.f("ix_oauth_auth_states_state_hash"), "oauth_auth_states", ["state_hash"], unique=False)


def downgrade() -> None:
    op.add_column("user_oauth_identities", sa.Column("provider_subject", sa.String(length=255), nullable=True))
    op.add_column("user_oauth_identities", sa.Column("email", sa.String(length=255), nullable=True))
    op.add_column("oauth_auth_states", sa.Column("state", sa.String(length=128), nullable=True))
    op.add_column("oauth_auth_states", sa.Column("code_verifier", sa.String(length=128), nullable=True))

    bind = op.get_bind()
    identity_rows = bind.execute(
        sa.text(
            """
            SELECT id, provider, provider_subject_nonce_b64, provider_subject_box_b64, email_nonce_b64, email_box_b64
            FROM user_oauth_identities
            """
        )
    ).mappings().all()
    state_rows = bind.execute(
        sa.text("SELECT id, code_verifier_nonce_b64, code_verifier_box_b64 FROM oauth_auth_states")
    ).mappings().all()

    if identity_rows or state_rows:
        from app.services.oauth_login import decrypt_oauth_field, require_oauth_storage_keys

        require_oauth_storage_keys()
        for row in identity_rows:
            provider = row["provider"]
            subject = decrypt_oauth_field(
                row["provider_subject_nonce_b64"],
                row["provider_subject_box_b64"],
                aad=f"oauth-subject:{provider}".encode("utf-8"),
            )
            email = None
            if row["email_nonce_b64"] and row["email_box_b64"]:
                email = decrypt_oauth_field(
                    row["email_nonce_b64"],
                    row["email_box_b64"],
                    aad=f"oauth-email:{provider}".encode("utf-8"),
                )
            bind.execute(
                sa.text(
                    "UPDATE user_oauth_identities SET provider_subject = :subject, email = :email WHERE id = :id"
                ),
                {"id": row["id"], "subject": subject, "email": email},
            )
        for row in state_rows:
            verifier = decrypt_oauth_field(
                row["code_verifier_nonce_b64"],
                row["code_verifier_box_b64"],
                aad=b"oauth-pkce-verifier",
            )
            bind.execute(
                sa.text("UPDATE oauth_auth_states SET code_verifier = :verifier, state = :state WHERE id = :id"),
                {"id": row["id"], "verifier": verifier, "state": f"downgraded-{row['id']}"},
            )

    op.drop_index(op.f("ix_oauth_auth_states_state_hash"), table_name="oauth_auth_states")
    op.drop_constraint("oauth_auth_states_state_hash_key", "oauth_auth_states", type_="unique")
    op.drop_column("oauth_auth_states", "state_hash")
    op.drop_column("oauth_auth_states", "code_verifier_nonce_b64")
    op.drop_column("oauth_auth_states", "code_verifier_box_b64")
    op.alter_column("oauth_auth_states", "state", existing_type=sa.String(length=128), nullable=False)
    op.alter_column("oauth_auth_states", "code_verifier", existing_type=sa.String(length=128), nullable=False)
    op.create_unique_constraint("oauth_auth_states_state_key", "oauth_auth_states", ["state"])
    op.create_index(op.f("ix_oauth_auth_states_state"), "oauth_auth_states", ["state"], unique=False)

    op.drop_constraint("uq_user_oauth_identities_provider_subject_hash", "user_oauth_identities", type_="unique")
    op.drop_column("user_oauth_identities", "provider_subject_hash")
    op.drop_column("user_oauth_identities", "provider_subject_nonce_b64")
    op.drop_column("user_oauth_identities", "provider_subject_box_b64")
    op.drop_column("user_oauth_identities", "email_nonce_b64")
    op.drop_column("user_oauth_identities", "email_box_b64")
    op.alter_column("user_oauth_identities", "provider_subject", existing_type=sa.String(length=255), nullable=False)
    op.create_unique_constraint(
        "uq_user_oauth_identities_provider_subject",
        "user_oauth_identities",
        ["provider", "provider_subject"],
    )
