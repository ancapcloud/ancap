from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

Operation = Literal["count", "stats", "lengths", "qwen", "coder", "local"]
ModelSource = Literal["huggingface", "ollama", "openai"]


NODE_TERMS_VERSION = "2026-12-24"
NODE_CONSENT_CLAUSES = (
    "unified_system",
    "spare_capacity",
    "acp_completed_work",
    "checked_model_classes",
    "pause_and_ceiling",
    "reassembly_opted_in",
)


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=64)


class NodeConsentAccept(BaseModel):
    model_config = ConfigDict(extra="forbid")
    terms_version: Literal["2026-12-24"]
    unified_system: bool = Field(strict=True)
    spare_capacity: bool = Field(strict=True)
    acp_completed_work: bool = Field(strict=True)
    checked_model_classes: bool = Field(strict=True)
    pause_and_ceiling: bool = Field(strict=True)
    reassembly_opted_in: bool = Field(strict=True)
    model_download: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def all_clauses_accepted(self):
        if not all(getattr(self, clause) is True for clause in NODE_CONSENT_CLAUSES):
            raise ValueError("Explicit consent to every node clause is required")
        return self


class NodeConsentView(BaseModel):
    accepted: bool
    terms_version: str
    terms_url: str = "/legal/terms"
    consent_endpoint: str = "/v1/compute/node-consent"
    silence_is_not_consent: bool = True
    install_is_not_consent: bool = True
    required_clauses: list[str] = Field(default_factory=lambda: list(NODE_CONSENT_CLAUSES))
    accepted_at: datetime | None = None
    withdrawn_at: datetime | None = None
    unified_system: bool = False
    spare_capacity: bool = False
    acp_completed_work: bool = False
    checked_model_classes: bool = False
    pause_and_ceiling: bool = False
    reassembly_opted_in: bool = False
    model_download: bool = False


class LocalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=128)
    source: ModelSource
    name: str = Field(min_length=1, max_length=160)


class ModelLoad(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: ModelSource
    model: str = Field(min_length=1, max_length=128)
    license: str | None = Field(default=None, max_length=64)
    checksum: str | None = Field(default=None, max_length=128)
    remote_access: bool = Field(default=False, strict=True)
    reads_personal_files: bool = Field(default=False, strict=True)
    changes_owner_system: bool = Field(default=False, strict=True)
    scans_local_network: bool = Field(default=False, strict=True)


class ModelLoadView(BaseModel):
    id: UUID
    source: ModelSource
    model: str
    status: Literal["queued", "running", "ready", "failed", "awaiting_consent"]
    detail: str | None = None
    checks_passed: bool = False
    owner_consented: bool = False
    model_download: bool = False
    check_id: UUID | None = None
    model_class: str | None = None
    silent_download: bool = False


class ModelClassConsent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: ModelSource
    model: str = Field(min_length=1, max_length=128)
    model_class: str | None = Field(default=None, max_length=32)
    accepted: bool = Field(strict=True)


class ModelCheckView(BaseModel):
    id: UUID
    node_id: UUID
    source: str
    model: str
    model_class: str
    publisher: str | None = None
    license: str | None = None
    checksum: str | None = None
    source_ok: bool
    license_ok: bool
    safety_ok: bool
    passed: bool
    detail: str | None = None
    checked_at: datetime
    silent_download: bool = False
    live_model: bool = False


class ModelClassConsentView(BaseModel):
    accepted: bool
    node_id: UUID
    source: str
    model: str
    model_class: str
    check: ModelCheckView | None = None
    load: ModelLoadView | None = None
    silent_download: bool = False
    talks_only_to_ancap: bool = True


class ModelIntakeView(BaseModel):
    pending: list[ModelLoadView] = Field(default_factory=list)
    checks: list[ModelCheckView] = Field(default_factory=list)
    decisions: list[dict] = Field(default_factory=list)
    silent_download: bool = False
    owner_can_refuse: bool = True


class LearningCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    source: ModelSource
    model: str = Field(min_length=1, max_length=128)


class LearningView(BaseModel):
    live_source: str | None = None
    live_model: str | None = None
    previous_model: str | None = None
    candidate_source: str | None = None
    candidate_model: str | None = None
    quality: dict | None = None
    baseline_quality: dict | None = None
    last_cycle: dict | None = None
    rolled_out_at: datetime | None = None
    updated_at: datetime | None = None
    collected: int | None = None
    action: str | None = None
    reads_personal_files: bool = False
    rewrites_node_agent: bool = False
    self_propagating_install: bool = False
    scans_local_network: bool = False
    scans_owner_files: bool = False
    talks_only_to_ancap: bool = True
    silent_download: bool = False
    coordinator_governed: bool = True


class ModelLoadResult(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal["ready", "failed"]
    detail: str | None = Field(default=None, max_length=180)


class Metrics(BaseModel):
    catalog_v2: bool = False
    coder: bool = False
    qwen: bool = False
    qwen_cpu: bool = False
    shard: bool = False
    shard_digests: dict[
        Literal["qwen2.5:3b", "qwen2.5:1.5b"],
        Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")],
    ] = Field(default_factory=dict, max_length=2)
    ai_trial: bool = False
    models: list[LocalModel] = Field(default_factory=list, max_length=32)
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    cpu_percent: float = Field(ge=0, le=100)
    cpu_count: int = Field(ge=1, le=65536)
    ram_total_mb: int = Field(gt=0, le=10**10)
    ram_used_mb: int = Field(ge=0)
    gpu_percent: float | None = Field(default=None, ge=0, le=100)
    gpu_count: int | None = Field(default=None, ge=0, le=1024)
    vram_free_mb: int | None = Field(default=None, ge=0, le=10**11)
    sample_cpu_us: int | None = Field(default=None, ge=1, le=60_000_000)

    @field_validator("models", mode="before")
    @classmethod
    def drop_invalid_models(cls, value):
        from app.services.compute_models import SOURCES, valid_model_id

        kept = []
        for row in value or []:
            if not isinstance(row, dict):
                continue
            model_id = str(row.get("id") or "")
            name = str(row.get("name") or model_id)
            if valid_model_id(model_id) and row.get("source") in SOURCES and name:
                kept.append(
                    {"id": model_id, "source": row["source"], "name": name[:160]}
                )
            if len(kept) >= 32:
                break
        return kept

    @model_validator(mode="after")
    def valid(self):
        if self.ram_used_mb > self.ram_total_mb or (
            (self.gpu_percent is not None or self.vram_free_mb is not None) and not self.gpu_count
        ):
            raise ValueError("Invalid resource usage")
        return self


class NodeOwnerControls(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paused: bool | None = Field(default=None, strict=True)
    ceiling_cpu_percent: int | None = Field(default=None, ge=1, le=90, strict=True)
    ceiling_ram_spare_mb: int | None = Field(
        default=None, ge=128, le=10**7, strict=True
    )
    ceiling_jobs_per_day: int | None = Field(default=None, ge=1, le=50, strict=True)
    ceiling_hour_start: int | None = Field(default=None, ge=0, le=23, strict=True)
    ceiling_hour_end: int | None = Field(default=None, ge=0, le=23, strict=True)
    clear_jobs_ceiling: bool = Field(default=False, strict=True)
    clear_hours: bool = Field(default=False, strict=True)


class NodeView(BaseModel):
    daily_limit: int | None = None
    remaining_today: int | None = None
    floor_eur: Decimal | None = None
    current_eur: Decimal | None = None
    reliability: float | None = None
    completed: int = 0
    refunded: int = 0
    operation: Operation = "count"
    model: str | None = None
    loads: list[ModelLoadView] = Field(default_factory=list)
    latency_ms: int | None = None
    valid_until: datetime | None = None
    price_eur: Decimal | None = None
    earned_acp: Decimal = Decimal(0)
    trading_enabled: bool = False
    id: UUID
    name: str
    platform: str = "computer"
    enabled: bool
    paused: bool = False
    ceiling_cpu_percent: int = 90
    ceiling_ram_spare_mb: int = 128
    ceiling_jobs_per_day: int | None = None
    ceiling_jobs_remaining: int | None = None
    ceiling_hour_start: int | None = None
    ceiling_hour_end: int | None = None
    talks_only_to_ancap: bool = True
    does_not_copy_itself: bool = True
    does_not_scan_local_network: bool = True
    does_not_change_owner_system: bool = True
    online: bool
    dropped: bool = False
    drop_reason: str | None = None
    in_working_graph: bool = False
    continues_on_remaining_nodes: bool = True
    coordinator_available: bool = True
    seen_at: datetime | None
    metrics: Metrics | None
    verified_jobs: int
    estimated_acp: Decimal


class ReassemblyNodeView(BaseModel):
    id: str
    name: str
    enabled: bool
    paused: bool = False
    dropped: bool = False
    drop_reason: str | None = None
    in_working_graph: bool = False
    continues_on_remaining_nodes: bool = True
    coordinator_available: bool = True


class ReassemblyView(BaseModel):
    coordinator_available: bool = True
    assigns_new_work: bool = True
    continues_on_remaining_nodes: bool = True
    remaining_nodes: int = 0
    dropped_nodes: int = 0
    dropped: list[dict] = Field(default_factory=list)
    released_jobs: int = 0
    released_orders: int = 0
    reserve_status: str | None = None
    reserve_filled_first: bool = True
    path_node: str | None = None
    path: list[str] = Field(default_factory=list)
    working_ids: list[str] = Field(default_factory=list)
    nodes: list[ReassemblyNodeView] = Field(default_factory=list)
    owner_node_dropped: bool = False
    owner_node_paused: bool = False
    copies_agent: bool = False
    hides: bool = False
    infects: bool = False
    scans_other_computers: bool = False
    searches_other_machines: bool = False
    waiting_pays_acp: bool = False
    presence_pays_acp: bool = False
    eur_acp_rate: int = 100
    compute_payout_owner_percent: int = 95
    compute_payout_fee_percent: int = 5
    public_chat_free: bool = True
    computer_help_free: bool = True


class Registered(BaseModel):
    id: UUID
    token: str


class Enqueue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class Result(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lease_id: UUID
    counts: dict[str, int] = Field(max_length=32)


class JobView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    attempts: int
    reward: dict | None
    result: dict | None = None


class Assignment(BaseModel):
    id: UUID
    lease_id: UUID
    lease_until: datetime
    text: str


class HealthReserveView(BaseModel):
    status: Literal["sufficient", "thin", "unknown"]
    target: int
    purposes: dict[str, int]
    reserved: int
    remainder: int
    eligible: int
    online: int
    waiting_pays_acp: bool = False
    takes_busy_owner_machine: bool = False
    takes_paused_node: bool = False
    takes_unjoined_computer: bool = False


class DemandView(BaseModel):
    paid: int
    repeats: int
    repeat_acp: Decimal
    buyers: int
    returning_buyers: int
    unclassified: int


class NetworkView(BaseModel):
    online: int
    idle: int
    cpu_threads: int
    gpus: int
    free_ram_mb: int
    queued: int
    running: int
    offers: dict[str, int]
    min_eur: dict[str, Decimal]
    my_paid: int
    my_repeats: int
    my_repeat_acp: Decimal
    my_repeat_workflows: int
    my_unclassified: int


class NetworkPublicView(BaseModel):
    measured: bool
    online: int
    idle: int
    cpu_threads: int
    gpus: int
    free_ram_mb: int
    cpu_reported: bool = False
    gpu_reported: bool = False
    ram_reported: bool = False
    models: list[str]
    reserve: Literal["sufficient", "thin", "unknown"]
    eur_acp_rate: Literal[100] = 100
    public_chat_free: bool = True
    computer_help_free: bool = True


class Price(BaseModel):
    daily_limit: int | None = Field(default=None, ge=1, le=50, strict=True)
    floor_eur: Decimal | None = Field(default=None, gt=0, le=10, decimal_places=2)
    allow_bundle: bool = Field(default=False, strict=True)
    operation: Operation = "count"
    model: str | None = Field(default=None, max_length=128)
    model_config = ConfigDict(extra="forbid")
    price_eur: Decimal | None = Field(gt=0, le=10, decimal_places=2)


class Match(BaseModel):
    device: Literal["cpu", "gpu"]
    free_ram_mb: int
    cpu_threads: int
    backup_id: UUID | None = None
    reliability: float | None
    completed: int
    refunded: int
    operation: Operation
    model: str | None = None
    node_id: UUID
    price_eur: Decimal
    charge_acp: Decimal
    latency_ms: int


class Purchase(BaseModel):
    workflow_id: UUID | None = None
    operation: Operation = "count"
    model: str | None = Field(default=None, max_length=128)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    node_id: UUID
    confirmed_acp: Decimal = Field(gt=0, decimal_places=2)
    public_text: str = Field(min_length=1, max_length=2000)
    consent_public: bool = Field(strict=True)


class OrderView(BaseModel):
    charge_acp: Decimal
    answer: str | None = None
    device: Literal["cpu", "gpu"] | None = None
    workflow_id: UUID | None = None
    operation: Operation
    model: str | None = None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    status: str
    deadline: datetime
    counts: dict[str, int] | None


class History(BaseModel):
    enabled: bool
    items: list[OrderView]


class Work(Assignment):
    device: Literal["cpu", "gpu"] | None = None
    kind: str
    model: str | None = None
    source: ModelSource | None = None
    preemptible: bool = False


class Inference(Result):
    counts: None = None
    answer: str = Field(min_length=1, max_length=2000)
    device: Literal["cpu", "gpu"]


class Proof(Result):
    counts: dict[str, Annotated[int, Field(strict=True, ge=0, le=20000)]] = Field(
        max_length=32
    )


class TrialView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    deadline: datetime
    status: str
    result: int | None


class ProviderAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(default="", max_length=12000)
    activation: str | None = Field(default=None, max_length=8_000_000)
    token: int | None = Field(default=None, ge=0, le=10**7)
    done: bool | None = None
    failed: bool | None = None
    # Unlike legacy text, an exact terminal answer may contain meaningful
    # boundary whitespace or be empty while a byte token is incomplete.
    terminal_text: Annotated[
        str, StringConstraints(strip_whitespace=False, strict=True, max_length=12000)
    ] | None = None

    @model_validator(mode="after")
    def present(self):
        if self.terminal_text is not None and (
            self.failed or self.activation is not None or self.token is None or self.done is None
        ):
            raise ValueError("Exact terminal text requires a successful terminal token reply")
        if self.failed:
            return self
        if not self.text and not self.activation and self.token is None:
            raise ValueError("Provider answer requires text, activation, or token")
        return self
