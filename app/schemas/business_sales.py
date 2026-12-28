from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.schemas.business_inbox import Revision


class Contact(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contact_email: Annotated[EmailStr, Field(max_length=254)]
    contact_name: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")


class WebsiteRequest(Contact):
    message: str = Field(min_length=1, max_length=4000, pattern=r"^[^\x00]+$")
    consent: Literal["yes"]
    website: str = Field(default="", max_length=0)


class Sale(Contact, Revision):
    offer_title: str | None = Field(default=None, min_length=1, max_length=240, pattern=r"^[^\x00-\x1f]+$")
    net_cents: int | None = Field(default=None, ge=1, le=100000000, strict=True)
    tax_bp: int | None = Field(default=None, ge=0, le=10000, strict=True)
    deal_state: Literal["quoted", "won", "paid", "lost"] | None = None

    @model_validator(mode="after")
    def complete_offer(self):
        fields = (self.offer_title, self.net_cents, self.tax_bp, self.deal_state)
        if any(x is not None for x in fields) and None in fields:
            raise ValueError("Angebot unvollständig")
        return self


class Connection(BaseModel):
    action: Literal["enable_form", "disable_form", "studio_code", "connect", "disconnect"]
    code: str | None = Field(default=None, min_length=24, max_length=64)
    studio_id: UUID | None = None


class Customer(BaseModel):
    email: str
    count: int
    latest: datetime


class Portfolio(BaseModel):
    name: str
    inquiries: int
    website: int


class Summary(BaseModel):
    inquiries: int
    offered: int
    won: int
    lost: int
    paid: int
    open_gross: int
    won_gross: int
    paid_gross: int
    paid_net: int
    form: str | None
    code: str | None
    studio: str | None
    portfolio: list[Portfolio]


class Studio(BaseModel):
    id: UUID
    name: str
