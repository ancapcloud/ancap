"""Reuse all home-chat policy, quota, guest cookie and rate-limit checks."""
import json
from time import time
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response

from fastapi.responses import StreamingResponse

from app.api.deps import DbSession, get_current_user_id
from app.api.routers.home_chat import post_home_chat
from app.schemas.compute_chat import ChatCompletionRequest
from app.schemas.home_chat import HomeChatRequest

router = APIRouter(tags=["Chat completions"])


async def events(meta, text):
    """Frame a validated reply. Upstream providers still return a complete answer."""
    def frame(delta, reason=None):
        data = {**meta, "object": "chat.completion.chunk",
                "choices": [{"index": 0, "finish_reason": reason, "delta": delta}]}
        return "data: " + json.dumps(data) + "\n\n"

    yield frame({"role": "assistant"})
    for offset in range(0, len(text), 64):
        yield frame({"content": text[offset:offset + 64]})
    yield frame({}, "stop")
    yield "data: [DONE]\n\n"


@router.post("/chat/completions")
async def complete(payload: ChatCompletionRequest, request: Request, response: Response,
                   session: DbSession, user_id: str | None = Depends(get_current_user_id)):
    original = HomeChatRequest(messages=payload.messages, lang=payload.lang)
    answer = await post_home_chat(original, request, response, session, user_id)
    meta = {
        "id": "chatcmpl-" + uuid4().hex,
        "object": "chat.completion",
        "created": int(time()),
        "model": payload.model,
    }
    if payload.stream:
        stream = StreamingResponse(events(meta, answer.reply), media_type="text/event-stream",
                                   headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
        for cookie in response.headers.getlist("set-cookie"):
            stream.headers.append("set-cookie", cookie)
        return stream
    return {
        **meta,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": answer.reply}}],
    }
