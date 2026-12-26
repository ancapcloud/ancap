"""Small JSON and SSE subset of Chat Completions."""
from typing import Literal
from pydantic import Field, StrictBool
from app.schemas.home_chat import HomeChatRequest, HomeChatMessageIn


class ChatCompletionRequest(HomeChatRequest):
    model: Literal["ancap-auto"]
    stream: StrictBool = False
    messages: list[HomeChatMessageIn] = Field(min_length=1, max_length=8)
    mode: Literal["chat"] = "chat"
    session_model: None = None
