"""Single dedicated ANCAP chat host. Only its authenticated outbound poll enables it."""
import asyncio
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from redis.exceptions import RedisError
from sqlalchemy import or_, select

from app.db.models import ComputeJob
from app.services.compute_clock import now

from app.config import get_settings
from app.services import pc_provider as pc
from app.services.home_chat import HomeChatResult, scrub_model_reply
from app.services.home_chat_ancap import MODEL
from app.services.home_chat_marketplace import pack_marketplace_prompt

NODE = pc.CHAT_NODE
SLOT = pc.CHAT_SLOT
READY = SLOT + ":ready"


async def system_work_waiting(session):
    """Yield to both queued and retryable expired jobs before taking chat."""
    expired = (ComputeJob.status == "running") & (ComputeJob.lease_until <= now())
    return await session.scalar(
        select(ComputeJob.id)
        .where(or_(ComputeJob.status == "queued", expired), ComputeJob.attempts < 3)
        .limit(1)
    ) is not None


async def online():
    if not getattr(get_settings(), "redis_url", ""):
        return False
    try:
        async with asyncio.timeout(1), pc.broker() as r:
            return bool(await r.exists(READY))
    except (TimeoutError, RedisError, ValueError, OSError):
        return False


async def claim():
    async with pc.broker() as r:
        await r.set(READY, "1", ex=12)
        job = await r.get(SLOT)
        if not job:
            return None
        context = f"{SLOT}:{job}"
        box = await r.eval(
            "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('getdel',KEYS[2]) end",
            2, SLOT, context, job,
        )
        decoded = pc._decode_job(box, context) if box else None
        if decoded and decoded["kind"] == "prompt":
            return {"id": job, "prompt": decoded["prompt"], "model": MODEL}
    return None


async def reply(job, text):
    async with pc.broker() as r:
        return bool(await pc._reply_to_slot(r, SLOT, str(job), text) == "OK")


async def answer(payload):
    if not await online():
        return None
    prompt = pack_marketplace_prompt(messages=payload.messages, mode=payload.mode, lang=payload.lang)
    job = str(uuid4())
    context = f"{SLOT}:{job}"
    try:
        async with asyncio.timeout(24), pc.broker() as r:
            if not await pc._publish(r, SLOT, job, context, prompt, kind="prompt",
                                     lease_ttl=28, payload_ttl=7):
                return None
            try:
                for i in range(90):
                    await asyncio.sleep(0.25)
                    sealed = await r.get(context + ":answer")
                    if sealed:
                        raw = pc.unseal(sealed, context + ":answer")
                        text = scrub_model_reply(raw).strip()
                        if text:
                            return HomeChatResult(reply=text, model=MODEL, label=MODEL)
                        return None
                    if i == 23 and await r.getdel(context):
                        return None
            finally:
                await asyncio.shield(pc._release(r, SLOT, job, context))
    except (TimeoutError, RedisError, InvalidTag, OSError, ValueError):
        return None
    return None
