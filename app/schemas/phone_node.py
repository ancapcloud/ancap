"""Phone compute-node catalog, join, and owner readout."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PhoneNodeCatalog(BaseModel):
    title: str = "Connect a phone and earn ACP"
    accounting_rate: Literal["1 EUR = 100 ACP"] = "1 EUR = 100 ACP"
    eur_acp_rate: Literal[100] = 100
    compute_owner_percent: Literal[95] = 95
    compute_fee_percent: Literal[5] = 5
    public_chat_free: bool = True
    computer_help_free: bool = True
    presence_pays_acp: bool = False
    reserve_wait_pays_acp: bool = False
    income_guaranteed: bool = False
    consent_required: bool = True
    terms_url: str = "/legal/terms"
    join_path: str = "/connect-earn"
    desktop_install_os: list[str] = Field(
        default_factory=lambda: ["windows", "linux", "macos"]
    )
    phone_platforms: list[str] = Field(default_factory=lambda: ["android", "ios"])
    local_model_on_phone: bool = False
    reads_personal_files: bool = False
    remote_access: bool = False
    recorded_earnings_only: bool = True


class PhoneNodeJoin(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=64)
    platform: Literal["android", "ios"]


class PhoneNodeView(BaseModel):
    id: UUID
    name: str
    platform: Literal["android", "ios"]
    enabled: bool
    paused: bool = False
    online: bool
    earned_acp: Decimal = Decimal("0.00")


class PhoneNodeOwnerView(BaseModel):
    consent_accepted: bool
    terms_url: str = "/legal/terms"
    recorded_total_acp: Decimal = Decimal("0.00")
    nodes: list[PhoneNodeView] = Field(default_factory=list)
    token_hidden: bool = True
    income_guaranteed: bool = False
    presence_pays_acp: bool = False
    reserve_wait_pays_acp: bool = False
    local_model_on_phone: bool = False
    reads_personal_files: bool = False
    remote_access: bool = False
