"""Homepage dialog. Session pin may be a marketplace listing or a free fallback model."""
from __future__ import annotations

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


ChatRole = Literal["user", "assistant"]
ChatMode = Literal["chat", "howto", "workflows", "earn"]
ChatLang = Literal["en", "ru", "uk", "de", "zh-Hant"]

_SESSION_MODEL = re.compile(r"^[a-z0-9][a-z0-9._/-]{0,118}:free$", re.IGNORECASE)


class HomeChatMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: ChatRole
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def _strip_content(cls, value: str) -> str:
        text = value.replace("\x00", "").strip()
        if not text:
            raise ValueError("empty message")
        return text


class HomeChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    messages: list[HomeChatMessageIn] = Field(min_length=1, max_length=8)
    mode: ChatMode = "chat"
    lang: ChatLang = "en"
    # Marketplace listing UUID, local guide pin, or a free OpenRouter model from the previous turn.
    session_model: str | None = Field(default=None, max_length=128)

    @field_validator("session_model")
    @classmethod
    def _session_model_allowed(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip()
        if not text:
            return None
        try:
            return str(UUID(text))
        except ValueError:
            pass
        if text.lower() in {"openrouter/free", "ancap/guide", "ancap-qwen:9b"} or _SESSION_MODEL.fullmatch(text):
            return text
        raise ValueError("session_model must be a marketplace listing id, ancap-qwen:9b, ancap/guide, or a free OpenRouter model id")

    @model_validator(mode="after")
    def _last_message_is_user(self) -> "HomeChatRequest":
        if self.messages[-1].role != "user":
            raise ValueError("last message must be from the user")
        return self


class HomeChatResponse(BaseModel):
    reply: str
    model: str
    label: str
    selection: str = "automatic"
    provider: str = "marketplace"


class HomeChatStatus(BaseModel):
    enabled: bool
    configured: bool
    selection: str = "automatic"
    provider: str = "marketplace"
    label: str = "Marketplace"
    guest_limit: int = 1000
    signed_in_daily_limit: int = 1000
