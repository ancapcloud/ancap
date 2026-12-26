"""Reuse all home-chat policy, quota, guest cookie and rate-limit checks."""
from time import time
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import DbSession, get_current_user_id
from app.api.routers.home_chat import post_home_chat
from app.schemas.compute_chat import ChatCompletionRequest
from app.schemas.home_chat import HomeChatRequest

router = APIRouter(tags=["Chat completions"])


@router.post("/chat/completions")
async def complete(payload: ChatCompletionRequest, request: Request, response: Response,
                   session: DbSession, user_id: str | None = Depends(get_current_user_id)):
    original = HomeChatRequest(messages=payload.messages, lang=payload.lang)
    answer = await post_home_chat(original, request, response, session, user_id)
    return {
        "id": "chatcmpl-" + uuid4().hex,
        "object": "chat.completion",
        "created": int(time()),
        "model": payload.model,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": answer.reply}}],
    }
