"""Request and response models for the paid task network."""

from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Category = Literal["translation", "labeling", "photo", "inventory"]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Language = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z]{2,3}$")
]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Location(Strict):
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)


class ControlAnswer(Strict):
    index: int = Field(ge=0, le=49)
    label: Short


class PaidTaskCreate(Strict):
    request_id: UUID
    category: Category
    title: Short
    description: Text
    criteria: list[Short] = Field(min_length=1, max_length=8)
    price_eur: Decimal = Field(ge=1, le=50, max_digits=4, decimal_places=2)
    duration_hours: int = Field(default=48, ge=1, le=168)
    rights_confirmed: Literal[True]
    source_language: Language | None = None
    target_language: Language | None = None
    source_text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)] = ""
    glossary: dict[Short, Short] = Field(default_factory=dict, max_length=20)
    items: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]] = Field(
        default_factory=list, max_length=50
    )
    labels: list[Short] = Field(default_factory=list, max_length=12)
    controls: list[ControlAnswer] = Field(default_factory=list, max_length=50)
    city: Short | None = None
    district: Short | None = None
    address: Short | None = None
    risks: Text | None = None
    location: Location | None = None

    @model_validator(mode="after")
    def check_category(self):
        if self.category == "translation":
            if not self.source_text or not self.source_language or not self.target_language:
                raise ValueError("Translation requires source text and both languages")
            if self.source_language == self.target_language:
                raise ValueError("Translation languages must differ")
        elif self.category == "labeling":
            if not self.items or len(self.labels) < 2 or len(set(self.labels)) != len(self.labels):
                raise ValueError("Labeling requires items and at least two distinct labels")
            seen = set()
            for c in self.controls:
                if c.index >= len(self.items) or c.label not in self.labels or c.index in seen:
                    raise ValueError("Invalid control answer")
                seen.add(c.index)
        else:
            if not all((self.city, self.district, self.address, self.risks)):
                raise ValueError("Physical task requires city, district, address and risk description")
            if self.category == "inventory":
                if not self.items or len(set(self.items)) != len(self.items):
                    raise ValueError("Inventory requires distinct items")
        return self


class PaidTaskSuggest(Strict):
    description: Text
    language: Literal["ru", "en"] = "ru"


class PaidTaskFund(Strict):
    confirmed_acp: Decimal = Field(gt=0, allow_inf_nan=False)


class PaidTaskWorkerProfile(Strict):
    categories: list[Category] = Field(min_length=1, max_length=4)
    languages: list[Language] = Field(default_factory=list, max_length=12)
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    min_payout_acp: Decimal = Field(default=Decimal("0"), ge=0, le=100000, decimal_places=2)
    worker_type: Literal["human", "agent"] = "human"
    available: bool = True
    consent: bool = False
    adult_declared: bool = False

    @model_validator(mode="after")
    def check_physical(self):
        if set(self.categories) & {"photo", "inventory"}:
            if self.worker_type != "human":
                raise ValueError("Physical tasks are performed by people")
            if not self.adult_declared or not self.city:
                raise ValueError("Physical work requires an adult declaration and a city")
        if "translation" in self.categories and not self.languages:
            raise ValueError("Translation requires languages")
        return self


class PaidTaskStart(Strict):
    assignment_id: UUID
    safety_confirmed: bool = False
    location: Location | None = None
    location_unavailable: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class PaidTaskPhotoUpload(Strict):
    assignment_id: UUID
    data_base64: str = Field(min_length=1, max_length=2_800_000)
    privacy_confirmed: Literal[True]


class PaidTaskSubmit(Strict):
    assignment_id: UUID
    translation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=8000)] = ""
    labels: list[Short] = Field(default_factory=list, max_length=50)
    counts: list[Annotated[int, Field(strict=True, ge=0, le=100000)]] = Field(
        default_factory=list, max_length=50
    )
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    checklist_confirmed: bool = False
    staff_confirmation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    location: Location | None = None
    location_unavailable: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class PaidTaskAction(Strict):
    action: Literal[
        "accept_offer",
        "decline",
        "cancel",
        "withdraw",
        "accept_result",
        "dispute",
        "comment",
        "incident",
    ]
    assignment_id: UUID | None = None
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class PaidTaskDecision(Strict):
    decision: Literal["approve", "reject", "pay", "refund", "reassign"]
    reason: Text


class PaidTaskParticipantUpdate(Strict):
    user_id: UUID
    admitted: bool = True


class PaidTaskAdultVerification(Strict):
    verified: bool


class PaidTaskPause(Strict):
    paused: bool


class PaidTaskView(BaseModel):
    id: str
    category: Category
    status: str
    role: Literal["buyer", "worker", "operator"]
    price_eur: str
    gross_acp: str
    fee_acp: str
    payout_acp: str
    assignment_id: str | None
    deadline: str
    due_at: str | None
    created_at: str
    revisions: int
    terms: dict[str, Any]
    result: dict[str, Any] | None
    verification: dict[str, Any] | None
    photos: list[dict[str, Any]]
    events: list[dict[str, Any]]
