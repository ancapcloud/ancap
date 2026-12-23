"""Google and Twitter/X OAuth login against the existing ANCAP user table."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import OAuthAuthState, OAuthWalletReveal, User, UserOAuthIdentity
from app.services.acp_wallet import create_wallet_for_user
from app.services.anti_sybil import evaluate_registration_signals
from app.services.auth import create_access_token, hash_password
from app.services.crypto_secrets import resolve_pepper, resolve_secret_material
from app.services.referrals import attribute_referral
from app.services.welcome_grant import issue_welcome_grant_idempotent

OAUTH_STATE_TTL_MINUTES = 10
OAUTH_REVEAL_TTL_MINUTES = 15
OAUTH_LOCAL_EMAIL_SUFFIX = "@oauth.ancap.local"
_SAFE_NEXT_RE = re.compile(r"^/[^\s\\]*$")

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
TWITTER_AUTHORIZE_URL = "https://twitter.com/i/oauth2/authorize"
TWITTER_TOKEN_URL = "https://api.twitter.com/2/oauth2/token"
TWITTER_USERINFO_URL = "https://api.twitter.com/2/users/me"


@dataclass(frozen=True)
class OAuthProfile:
    provider: str
    subject: str
    email: str | None
    email_verified: bool
    display_name: str | None


class OAuthLoginError(ValueError):
    """Fail-closed OAuth error with a stable public code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:128]
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


def normalize_provider(provider: str) -> str:
    value = (provider or "").strip().lower()
    if value in {"x", "twitter"}:
        return "twitter"
    if value == "google":
        return "google"
    raise OAuthLoginError("unsupported_provider", "Unsupported sign-in provider")


def provider_credentials(provider: str) -> tuple[str, str]:
    settings = get_settings()
    if provider == "google":
        return (settings.google_oauth_client_id or "").strip(), (settings.google_oauth_client_secret or "").strip()
    if provider == "twitter":
        return (settings.twitter_oauth_client_id or "").strip(), (settings.twitter_oauth_client_secret or "").strip()
    raise OAuthLoginError("unsupported_provider", "Unsupported sign-in provider")


def provider_configured(provider: str) -> bool:
    client_id, client_secret = provider_credentials(provider)
    return bool(client_id and client_secret)


def require_provider_configured(provider: str) -> tuple[str, str]:
    client_id, client_secret = provider_credentials(provider)
    if not client_id or not client_secret:
        label = "Google" if provider == "google" else "Twitter/X"
        env_id = "GOOGLE_OAUTH_CLIENT_ID" if provider == "google" else "TWITTER_OAUTH_CLIENT_ID"
        env_secret = "GOOGLE_OAUTH_CLIENT_SECRET" if provider == "google" else "TWITTER_OAUTH_CLIENT_SECRET"
        raise OAuthLoginError(
            "not_configured",
            f"{label} sign-in is not configured. Set {env_id} and {env_secret} on the API host.",
        )
    return client_id, client_secret


def safe_oauth_next(raw: str | None) -> str:
    path = (raw or "").strip()
    if not path or not path.startswith("/") or path.startswith("//") or not _SAFE_NEXT_RE.match(path):
        return "/dashboard"
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return "/dashboard"
    return path[:500]


def public_app_origin() -> str:
    origin = (get_settings().public_app_url or "").strip().rstrip("/")
    return origin or "https://ancap.cloud"


def request_api_origin(request: Request) -> str:
    configured = (get_settings().oauth_callback_base_url or "").strip().rstrip("/")
    if configured:
        return configured
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    host = forwarded_host or (request.headers.get("host") or "").split(",")[0].strip() or (request.url.hostname or "")
    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    scheme = forwarded_proto or (request.url.scheme or "https").strip().lower()
    if scheme not in {"http", "https"}:
        scheme = "https"
    if not host:
        host = "api.ancap.cloud"
    return f"{scheme}://{host}"


def oauth_callback_uri(request: Request, provider: str) -> str:
    return f"{request_api_origin(request)}/v1/auth/oauth/{provider}/callback"


def frontend_login_error_url(*, provider: str, code: str, next_path: str) -> str:
    query = urlencode({"oauth_error": code, "provider": provider, "next": next_path})
    return f"{public_app_origin()}/login?{query}"


def frontend_complete_url(*, next_path: str, ticket: str | None) -> str:
    params = {"next": next_path}
    if ticket:
        params["ticket"] = ticket
    return f"{public_app_origin()}/auth/oauth/complete?{urlencode(params)}"


def _reveal_key() -> bytes:
    material = resolve_secret_material(
        dedicated=None,
        secret_key_suffix=b"|oauth-wallet-reveal",
        development_fallback=b"ancap-dev-oauth-wallet-reveal",
        purpose="OAuth wallet reveal",
    )
    return hashlib.sha256(material).digest()


def _oauth_storage_key() -> bytes:
    material = resolve_secret_material(
        dedicated=None,
        secret_key_suffix=b"|oauth-at-rest",
        development_fallback=b"ancap-dev-oauth-at-rest",
        purpose="OAuth identity encryption",
    )
    return hashlib.sha256(material).digest()


def require_oauth_storage_keys() -> None:
    """Fail closed when OAuth rows cannot be encrypted or hashed."""
    _reveal_key()
    _oauth_storage_key()
    resolve_pepper(purpose="OAuth subject lookup")


def encrypt_oauth_field(plaintext: str, *, aad: bytes) -> tuple[str, str]:
    nonce = os.urandom(12)
    box = AESGCM(_oauth_storage_key()).encrypt(nonce, plaintext.encode("utf-8"), aad)
    return base64.b64encode(nonce).decode("ascii"), base64.b64encode(box).decode("ascii")


def decrypt_oauth_field(nonce_b64: str, box_b64: str, *, aad: bytes) -> str:
    nonce = base64.b64decode(nonce_b64.encode("ascii"))
    box = base64.b64decode(box_b64.encode("ascii"))
    return AESGCM(_oauth_storage_key()).decrypt(nonce, box, aad).decode("utf-8")


def oauth_subject_hash(provider: str, subject: str) -> str:
    pepper = resolve_pepper(purpose="OAuth subject lookup")
    return hmac.new(pepper.encode("utf-8"), f"{provider}:{subject}".encode("utf-8"), hashlib.sha256).hexdigest()


def oauth_state_hash(state: str) -> str:
    return hashlib.sha256(state.encode("utf-8")).hexdigest()


def encrypt_mnemonic(mnemonic: str) -> tuple[str, str]:
    nonce = os.urandom(12)
    box = AESGCM(_reveal_key()).encrypt(nonce, mnemonic.encode("utf-8"), b"oauth-wallet-reveal")
    return base64.b64encode(nonce).decode("ascii"), base64.b64encode(box).decode("ascii")


def decrypt_mnemonic(nonce_b64: str, box_b64: str) -> str:
    nonce = base64.b64decode(nonce_b64.encode("ascii"))
    box = base64.b64decode(box_b64.encode("ascii"))
    return AESGCM(_reveal_key()).decrypt(nonce, box, b"oauth-wallet-reveal").decode("utf-8")


def _synthetic_email(provider: str) -> str:
    return f"{provider}-{secrets.token_hex(16)}{OAUTH_LOCAL_EMAIL_SUFFIX}"


def _is_local_placeholder_email(email: str) -> bool:
    return email.endswith(".ancap.local")


async def create_oauth_state(
    session: AsyncSession,
    *,
    provider: str,
    redirect_uri: str,
    next_path: str,
    referral_code: str | None,
) -> tuple[OAuthAuthState, str, str]:
    require_oauth_storage_keys()
    verifier, challenge = _pkce_pair()
    raw_state = secrets.token_urlsafe(32)
    nonce_b64, box_b64 = encrypt_oauth_field(verifier, aad=b"oauth-pkce-verifier")
    row = OAuthAuthState(
        state_hash=oauth_state_hash(raw_state),
        provider=provider,
        code_verifier_nonce_b64=nonce_b64,
        code_verifier_box_b64=box_b64,
        redirect_uri=redirect_uri,
        next_path=safe_oauth_next(next_path),
        referral_code=(referral_code or "").strip()[:64] or None,
        expires_at=utc_now() + timedelta(minutes=OAUTH_STATE_TTL_MINUTES),
    )
    session.add(row)
    await session.flush()
    return row, challenge, raw_state


def authorization_url(*, provider: str, client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    if provider == "google":
        query = urlencode(
            {
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "online",
                "prompt": "select_account",
            }
        )
        return f"{GOOGLE_AUTHORIZE_URL}?{query}"
    query = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "tweet.read users.read users.email offline.access",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return f"{TWITTER_AUTHORIZE_URL}?{query}"


async def consume_oauth_state(session: AsyncSession, *, provider: str, state: str) -> tuple[OAuthAuthState, str]:
    result = await session.execute(select(OAuthAuthState).where(OAuthAuthState.state_hash == oauth_state_hash(state)))
    row = result.scalar_one_or_none()
    if row is None or row.provider != provider:
        raise OAuthLoginError("invalid_state", "OAuth state is invalid")
    if row.used_at is not None:
        raise OAuthLoginError("invalid_state", "OAuth state was already used")
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utc_now():
        raise OAuthLoginError("invalid_state", "OAuth state expired")
    try:
        code_verifier = decrypt_oauth_field(
            row.code_verifier_nonce_b64,
            row.code_verifier_box_b64,
            aad=b"oauth-pkce-verifier",
        )
    except Exception as exc:
        raise OAuthLoginError("invalid_state", "OAuth state is invalid") from exc
    row.used_at = utc_now()
    await session.flush()
    return row, code_verifier


async def fetch_oauth_profile(
    *,
    provider: str,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    client_id: str,
    client_secret: str,
) -> OAuthProfile:
    timeout = httpx.Timeout(15.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        if provider == "google":
            token_res = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "code_verifier": code_verifier,
                },
            )
            if token_res.status_code >= 400:
                raise OAuthLoginError("provider_error", "Google token exchange failed")
            access_token = str((token_res.json() or {}).get("access_token") or "")
            if not access_token:
                raise OAuthLoginError("provider_error", "Google token exchange failed")
            info_res = await client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if info_res.status_code >= 400:
                raise OAuthLoginError("provider_error", "Google profile lookup failed")
            payload = info_res.json() or {}
            subject = str(payload.get("sub") or "").strip()
            if not subject:
                raise OAuthLoginError("provider_error", "Google profile is missing a subject")
            email = str(payload.get("email") or "").strip().lower() or None
            verified = bool(payload.get("email_verified") is True or str(payload.get("email_verified")).lower() == "true")
            name = str(payload.get("name") or "").strip() or None
            return OAuthProfile("google", subject, email, verified, name)

        basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
        token_res = await client.post(
            TWITTER_TOKEN_URL,
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
                "client_id": client_id,
            },
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        if token_res.status_code >= 400:
            raise OAuthLoginError("provider_error", "Twitter/X token exchange failed")
        access_token = str((token_res.json() or {}).get("access_token") or "")
        if not access_token:
            raise OAuthLoginError("provider_error", "Twitter/X token exchange failed")
        info_res = await client.get(
            TWITTER_USERINFO_URL,
            params={"user.fields": "id,name,username,confirmed_email"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if info_res.status_code >= 400:
            raise OAuthLoginError("provider_error", "Twitter/X profile lookup failed")
        payload = (info_res.json() or {}).get("data") or {}
        subject = str(payload.get("id") or "").strip()
        if not subject:
            raise OAuthLoginError("provider_error", "Twitter/X profile is missing a subject")
        email = str(payload.get("confirmed_email") or "").strip().lower() or None
        name = str(payload.get("name") or payload.get("username") or "").strip() or None
        return OAuthProfile("twitter", subject, email, bool(email), name)


async def _find_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(func.lower(User.email) == email.lower()).limit(2))
    rows = result.scalars().all()
    return rows[0] if len(rows) == 1 else None


async def resolve_oauth_user(
    session: AsyncSession,
    *,
    request: Request,
    profile: OAuthProfile,
    referral_code: str | None,
) -> tuple[User, str | None, bool]:
    require_oauth_storage_keys()
    identity_result = await session.execute(
        select(UserOAuthIdentity).where(
            UserOAuthIdentity.provider == profile.provider,
            UserOAuthIdentity.provider_subject_hash == oauth_subject_hash(profile.provider, profile.subject),
        )
    )
    identity = identity_result.scalar_one_or_none()
    created = False
    mnemonic: str | None = None

    if identity is not None:
        user_result = await session.execute(select(User).where(User.id == identity.user_id))
        user = user_result.scalar_one_or_none()
        if user is None:
            raise OAuthLoginError("account_missing", "Linked ANCAP account was not found")
        return user, None, False

    user: User | None = None
    verified_email = profile.email if profile.email_verified and profile.email else None
    if verified_email and not _is_local_placeholder_email(verified_email):
        user = await _find_user_by_email(session, verified_email)
        if user is not None:
            existing_provider = await session.execute(
                select(UserOAuthIdentity).where(
                    UserOAuthIdentity.user_id == user.id,
                    UserOAuthIdentity.provider == profile.provider,
                )
            )
            if existing_provider.scalar_one_or_none() is not None:
                raise OAuthLoginError(
                    "identity_conflict",
                    "This ANCAP account is already linked to a different identity for that provider",
                )

    if user is None:
        email = verified_email or _synthetic_email(profile.provider)
        if await _find_user_by_email(session, email) is not None:
            email = _synthetic_email(profile.provider)
        password = secrets.token_urlsafe(48)
        user = User(
            email=email,
            password_hash=hash_password(password),
            display_name=(profile.display_name or (verified_email.split("@")[0] if verified_email else profile.provider))[:80],
        )
        session.add(user)
        await session.flush()
        _, mnemonic = await create_wallet_for_user(session=session, user_id=str(user.id), password=password)
        if referral_code and referral_code.strip():
            await attribute_referral(
                session,
                code=referral_code.strip(),
                referred_user_id=user.id,
                referred_agent_id=None,
                source="signup",
            )
        sybil = await evaluate_registration_signals(
            session,
            request=request,
            user_id=user.id,
            device_fingerprint=None,
        )
        await issue_welcome_grant_idempotent(
            session,
            user_id=user.id,
            free_grants_allowed=sybil.free_grants_allowed,
        )
        created = True

    subject_nonce, subject_box = encrypt_oauth_field(
        profile.subject,
        aad=f"oauth-subject:{profile.provider}".encode("utf-8"),
    )
    email_nonce = None
    email_box = None
    if verified_email:
        email_nonce, email_box = encrypt_oauth_field(
            verified_email,
            aad=f"oauth-email:{profile.provider}".encode("utf-8"),
        )
    session.add(
        UserOAuthIdentity(
            user_id=user.id,
            provider=profile.provider,
            provider_subject_hash=oauth_subject_hash(profile.provider, profile.subject),
            provider_subject_nonce_b64=subject_nonce,
            provider_subject_box_b64=subject_box,
            email_nonce_b64=email_nonce,
            email_box_b64=email_box,
        )
    )
    await session.flush()
    return user, mnemonic, created


async def issue_wallet_reveal(session: AsyncSession, *, user_id, mnemonic: str) -> str:
    raw = secrets.token_urlsafe(32)
    nonce_b64, box_b64 = encrypt_mnemonic(mnemonic)
    session.add(
        OAuthWalletReveal(
            user_id=user_id,
            token_hash=_hash_token(raw),
            mnemonic_nonce_b64=nonce_b64,
            mnemonic_box_b64=box_b64,
            expires_at=utc_now() + timedelta(minutes=OAUTH_REVEAL_TTL_MINUTES),
        )
    )
    await session.flush()
    return raw


async def consume_wallet_reveal(session: AsyncSession, *, user_id: str, ticket: str) -> str:
    token_hash = _hash_token(ticket)
    result = await session.execute(select(OAuthWalletReveal).where(OAuthWalletReveal.token_hash == token_hash))
    row = result.scalar_one_or_none()
    if row is None or str(row.user_id) != str(user_id):
        raise OAuthLoginError("invalid_ticket", "Wallet backup ticket is invalid")
    if row.used_at is not None:
        raise OAuthLoginError("invalid_ticket", "Wallet backup ticket was already used")
    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utc_now():
        raise OAuthLoginError("invalid_ticket", "Wallet backup ticket expired")
    mnemonic = decrypt_mnemonic(row.mnemonic_nonce_b64, row.mnemonic_box_b64)
    row.used_at = utc_now()
    await session.flush()
    return mnemonic


def issue_session_token(user: User) -> str:
    return create_access_token(str(user.id))
