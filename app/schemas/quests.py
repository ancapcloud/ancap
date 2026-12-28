from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Launch(Request):
    key: UUID
    kind: Literal["launch", "sponsored"]
    brief: str = Field(min_length=12, max_length=800)
    confirm_acp: int = Field(strict=True)


class Submission(Request):
    task: int = Field(ge=0, le=2, strict=True)
    answer: str = Field(min_length=30, max_length=1200)


class Review(Request):
    entry: UUID
    accept: bool


class Plan(Request):
    previous_expiry: datetime | None = None
    action: Literal["start", "pause", "resume", "cancel"]
    confirm_acp: int | None = Field(default=None, strict=True)
