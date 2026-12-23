from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AuthLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    turnstile_token: Optional[str] = Field(None, min_length=1, max_length=4096)


class AuthLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    wallet_backup_mnemonic: Optional[str] = None


class WalletAuthNonceRequest(BaseModel):
    address: str = Field(..., min_length=42, max_length=66)
    chain_id: Optional[int] = None
    domain: Optional[str] = Field(None, min_length=1, max_length=255)
    uri: Optional[str] = Field(None, min_length=1, max_length=500)
    turnstile_token: Optional[str] = Field(None, min_length=1, max_length=4096)


class WalletAuthNonceResponse(BaseModel):
    challenge_id: str
    address: str
    chain_id: int
    nonce: str
    message: str
    issued_at: datetime
    expires_at: datetime


class WalletAuthVerifyRequest(BaseModel):
    challenge_id: str = Field(..., min_length=1, max_length=64)
    address: str = Field(..., min_length=42, max_length=66)
    signature: str = Field(..., min_length=10, max_length=2048)


class PasswordForgotRequest(BaseModel):
    email: EmailStr
    turnstile_token: Optional[str] = Field(None, min_length=1, max_length=4096)


class PasswordForgotResponse(BaseModel):
    success: bool = True


class PasswordResetRequest(BaseModel):
    token: str = Field(..., min_length=12, max_length=512)
    password: str = Field(..., min_length=8)
    turnstile_token: Optional[str] = Field(None, min_length=1, max_length=4096)


class PasswordResetResponse(BaseModel):
    success: bool = True


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=8)
    new_password: str = Field(..., min_length=8)


class PasswordChangeResponse(BaseModel):
    success: bool = True


class PasswordRecoverWithWalletRequest(BaseModel):
    challenge_id: str = Field(..., min_length=1, max_length=64)
    address: str = Field(..., min_length=42, max_length=66)
    signature: str = Field(..., min_length=10, max_length=2048)
    new_password: str = Field(..., min_length=8)


class PasswordRecoverWithWalletResponse(BaseModel):
    success: bool = True


class WalletLinkRequest(BaseModel):
    challenge_id: str = Field(..., min_length=1, max_length=64)
    address: str = Field(..., min_length=42, max_length=66)
    signature: str = Field(..., min_length=10, max_length=2048)


class WalletLinkResponse(BaseModel):
    success: bool = True
    wallet_address: str
    chain_id: int


class UserCreateRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    display_name: Optional[str] = Field(None, min_length=1, max_length=80)
    referral_code: Optional[str] = Field(None, min_length=3, max_length=64)
    turnstile_token: Optional[str] = Field(None, min_length=1, max_length=4096)
    # Optional browser/device fingerprint for free-ACP anti-sybil (hashed server-side).
    device_fingerprint: Optional[str] = Field(None, min_length=8, max_length=128)


class OAuthProviderStatus(BaseModel):
    configured: bool
    start_path: str


class OAuthProvidersResponse(BaseModel):
    google: OAuthProviderStatus
    twitter: OAuthProviderStatus


class OAuthWalletRevealRequest(BaseModel):
    ticket: str = Field(..., min_length=12, max_length=512)


class OAuthWalletRevealResponse(BaseModel):
    wallet_backup_mnemonic: Optional[str] = None


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: Optional[str] = None
    created_at: datetime
    wallet_address: Optional[str] = None
    wallet_chain_id: Optional[int] = None
    wallet_backup_mnemonic: Optional[str] = None
    access_token: Optional[str] = None
    token_type: Optional[str] = None
    expires_in: Optional[int] = None
