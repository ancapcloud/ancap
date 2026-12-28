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
    query: str = Field(default="", max_length=120)
    state: Literal["all", "new", "draft", "approved", "urgent"] = "all"
    offset: int = Field(default=0, ge=0, le=2147483647)


class Revision(BaseModel):
    version: int = Field(ge=1)


class Approval(Revision):
    model_config = ConfigDict(str_strip_whitespace=True)
    draft: str = Field(min_length=1, max_length=4000)


class Inquiry(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    message: str
    analysis: Findings | None
    draft: str
    approved_by: UUID | None
    version: int
