from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InquiryInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    message: str = Field(min_length=1, max_length=4000)


class Findings(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    urgency: Literal["Normal", "Dringend", "Unklar"]
    summary: str = Field(min_length=1, max_length=500)
    missing: str = Field(max_length=400)


class Suggestion(Findings):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    draft: str = Field(min_length=1, max_length=4000)


class InboxFilter(BaseModel):
    customer: str | None = Field(default=None, max_length=254)
    query: str = Field(default="", max_length=120)
    state: Literal["all", "new", "draft", "approved", "urgent", "overdue", "calendar"] = "all"
    offset: int = Field(default=0, ge=0, le=2147483647)


class Revision(BaseModel):
    version: int = Field(ge=1)


class Appointment(Revision):
    # Local time in Germany. Business hours exclude ambiguous DST transitions.
    slot: str | None = Field(pattern=r"^\d{4}-\d{2}-\d{2}T(0[7-9]|1[0-9]):00$")


class PlanAction(BaseModel):
    action: Literal["purchase", "pause", "resume", "cancel"]
    version: int = Field(ge=0)
    confirm_acp: int | None = None


class PlanStatus(BaseModel):
    available: bool
    version: int
    state: str
    expires_at: datetime | None
    imported: int


class Approval(Revision):
    model_config = ConfigDict(str_strip_whitespace=True)
    draft: str = Field(min_length=1, max_length=4000)


class Reopen(Revision):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reason: str = Field(min_length=1, max_length=500)


class Review(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    draft: str
    approved_by: UUID
    approved_at: datetime | None
    reopened_by: UUID
    reopened_at: datetime
    reason: str


class Inquiry(BaseModel):
    contact_email: str | None
    contact_name: str | None
    source: str | None
    offer_title: str | None
    net_cents: int | None
    tax_bp: int | None
    deal_state: str | None
    paid_at: datetime | None
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    appointment: datetime | None
    message: str
    analysis: Findings | None
    draft: str
    approved_by: UUID | None
    approved_at: datetime | None
    version: int
