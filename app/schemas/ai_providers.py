from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProviderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    connection_id: UUID
    price_eur: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2, description="Price per request"
    )


class ProviderCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_provider_call: Literal[True] = Field(
        description="Authorize a synthetic request on your connector"
    )
    publish_on_success: bool = Field(default=False, strict=True)


class ModelEstimate(BaseModel):
    estimate_only: Literal[True] = True
    charge_acp: Decimal
    racp_equivalent: Decimal
    fee_acp: Decimal
    provider_acp: Decimal


class DraftEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_ids: list[UUID] = Field(min_length=1, max_length=5)
    rows: int = Field(default=1, ge=1, le=20, strict=True)


class DraftEstimate(ModelEstimate):
    requests: int
    price_eur: Decimal


class QuoteRequest(DraftEstimateRequest):
    request_id: UUID


class QuoteOfferTerm(BaseModel):
    id: UUID
    model: str
    price_eur: Decimal


class SavedQuote(QuoteRequest):
    id: UUID
    created_at: datetime
    expires_at: datetime
    status: Literal["current", "expired", "unavailable", "changed"]
    estimate: DraftEstimate
    offer_terms: list[QuoteOfferTerm]


class OrderView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    quote_id: UUID
    status: Literal["reserved", "review", "disputed", "paid", "refunded"]
    manual: bool
    criteria: str
    charge_acp: Decimal
    created_at: datetime
    due_at: datetime | None


class OpenDispute(OrderView):
    reason: str
    opened_at: datetime
    receipt: UUID


class OrderDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["accept", "dispute"]
    reason: str | None = Field(default=None, min_length=1, max_length=500)


class DisputeResolution(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["pay", "refund"]
    reason: str = Field(min_length=1, max_length=500)


class PaidConsent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allow_one_call: bool = Field(strict=True)


class CallBudget(BaseModel):
    renew_daily: bool = Field(default=False, strict=True)
    model_config = ConfigDict(extra="forbid")
    calls: int = Field(strict=True, ge=0, le=100)


class PaidStep(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    offer_id: UUID
    fallback_id: UUID | None = None
    instruction: str = Field(min_length=1, max_length=500)


Mode = Literal["sequential", "parallel", "synthesis"]


class Recipe(BaseModel):
    mode: Mode = "sequential"
    model_config = ConfigDict(extra="forbid")
    steps: list[PaidStep] = Field(min_length=2, max_length=5)
    price_eur: Decimal = Field(gt=0, le=10, decimal_places=2)


class ComputeTail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["qwen", "coder", "stats"]
    node_id: UUID
    backup_id: UUID | None = None
    charge_acp: Decimal = Field(gt=0, decimal_places=2)
    consent_public: bool = Field(strict=True)


class PaidWorkflow(BaseModel):
    input_text: str | None = Field(default=None, min_length=1, max_length=1200)
    mode: Mode = "sequential"
    recipe_id: UUID | None = None
    compute: ComputeTail | None = None
    compute_order_id: UUID | None = None
    model_config = ConfigDict(extra="forbid")
    steps: list[PaidStep] = Field(min_length=2, max_length=5)
    confirmed_acp: Decimal = Field(gt=0, decimal_places=2)
    confirm_external_review_48h: bool = Field(strict=True)


class PaidRequest(BaseModel):
    compute_order_id: UUID | None = None
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    offer_id: UUID
    confirmed_acp: Decimal = Field(gt=0, decimal_places=2)
    prompt: str = Field(min_length=1, max_length=2000)
    confirm_external_review_48h: bool = Field(strict=True)


class BundleReceipt(BaseModel):
    recipe_id: UUID | None
    operation: Literal["qwen", "coder", "stats"] | None
    node_id: UUID | None
    attempts: int
    ai_acp: Decimal
    author_acp: Decimal
    compute_acp: Decimal
    fee_acp: Decimal | None


class WorkflowStepReceipt(BaseModel):
    position: int = Field(ge=1, le=5)
    planned_offer_id: UUID
    planned_model: str
    recorded_offer_id: UUID | None
    recorded_model: str | None


class BuyerOrder(OrderView):
    mode: Mode = "sequential"
    bundle: BundleReceipt | None = None
    executed_offers: list[UUID] = Field(default_factory=list)
    step_receipts: list[WorkflowStepReceipt] = Field(
        default_factory=list, description="Recorded per-step response metadata; null is unknown, not necessarily failure."
    )
    answer: str | None
    answer_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 of exact stored answer UTF-8 bytes at read time; not a signature or independent attestation.",
    )
    model: str = Field(description="Legacy route summary; may include planned models. See step_receipts for recorded responses.")
    receipt: UUID | None


class ModelOffer(BaseModel):
    paid_available: bool = False
    demand_price_cap_acp: int | None = None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    model: str
    price_eur: Decimal
    checked_at: datetime
    latency_ms: int
    per_request: ModelEstimate
    runtime: Literal["hosted", "local"] = "hosted"
    check_fresh: bool = True


class ProviderView(BaseModel):
    connection_model_matches: bool | None = None
    daily_limit: int | None = None
    calls_left: int = 0
    paid_consent_at: datetime | None = None
    paid_enabled: bool = False
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    connection_id: UUID
    model: str
    price_eur: Decimal
    status: Literal["pending", "failed", "verified", "published", "expired"]
    checked_at: datetime | None
    latency_ms: int | None


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=3, max_length=100)
    public: bool = Field(strict=True)


class SubscriptionRequest(BaseModel):
    compute: ComputeTail | None = None
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    inspected_offer_terms: list[QuoteOfferTerm] | None = Field(
        default=None, min_length=1, max_length=5
    )
    publication: UUID
    interval_hours: Literal[1, 24, 168]
    runs: int = Field(ge=1, le=30, strict=True)
    per_run: Decimal = Field(gt=0, decimal_places=2, max_digits=14)
    cap_acp: Decimal = Field(gt=0, decimal_places=2, max_digits=14)
    confirm_external_review_48h: bool = Field(strict=True)


class SubscriptionView(BaseModel):
    compute: ComputeTail | None = None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    recipe_id: UUID
    interval_hours: int
    remaining: int
    per_run: Decimal
    cap_acp: Decimal
    used_acp: Decimal
    status: str
    next_at: datetime
    last_quote_id: UUID | None
    pause_reason: str | None


class OptimizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_ids: list[UUID] = Field(min_length=1, max_length=5)
    priority: Literal["price", "reliability", "latency", "balanced"] = "balanced"
