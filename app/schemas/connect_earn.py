"""Public connect-earn catalog and owner readout. Recorded payouts only."""

from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConnectEarnCatalog(BaseModel):
    title: str = "Connect and earn"
    accounting_rate: Literal["1 EUR = 100 ACP"] = "1 EUR = 100 ACP"
    eur_acp_rate: Literal[100] = 100
    compute_owner_percent: Literal[95] = 95
    compute_fee_percent: Literal[5] = 5
    public_chat_free: bool = True
    computer_help_free: bool = True
    computer_help_price_eur: Literal["0.00"] = "0.00"
    computer_help_charge_acp: Literal["0.00"] = "0.00"
    presence_pays_acp: bool = False
    reserve_wait_pays_acp: bool = False
    income_guaranteed: bool = False
    consent_required: bool = True
    terms_url: str = "/legal/terms"
    reward_terms_url: str = "/legal/terms"
    setup_path: str = "/connect-earn"
    recorded_earnings_only: bool = True


class ConnectEarnNode(BaseModel):
    id: UUID
    name: str
    platform: str = "computer"
    enabled: bool
    paused: bool = False
    online: bool
    ceiling_cpu_percent: int = 90
    ceiling_ram_spare_mb: int = 128
    ceiling_jobs_per_day: int | None = None
    ceiling_jobs_remaining: int | None = None
    ceiling_hour_start: int | None = None
    ceiling_hour_end: int | None = None
    earned_acp: Decimal = Decimal("0.00")


class ConnectEarnCommands(BaseModel):
    setup_code: str
    windows: str
    linux: str
    macos: str


class ConnectEarnJoin(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=64)


class ConnectEarnOwnerView(BaseModel):
    consent_accepted: bool
    terms_url: str = "/legal/terms"
    recorded_total_acp: Decimal = Decimal("0.00")
    recorded_node_acp: Decimal = Decimal("0.00")
    recorded_lines: list[dict] = Field(default_factory=list)
    nodes: list[ConnectEarnNode] = Field(default_factory=list)
    commands: ConnectEarnCommands | None = None
    token_hidden: bool = True
    income_guaranteed: bool = False
    presence_pays_acp: bool = False
    reserve_wait_pays_acp: bool = False
