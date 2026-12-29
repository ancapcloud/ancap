"""Single-flight, short-lived, encrypted requests to an owner-bound Ollama worker."""

import asyncio
import logging
from dataclasses import dataclass
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings
from app.services.workflow_ops_support import seal, unseal

log = logging.getLogger(__name__)

CHAT_NODE = "5f4e2be9-1388-472b-b560-8a8071027c08"
CHAT_SLOT = f"ancap:home-chat:{CHAT_NODE}"
MODEL = "qwen2.5:3b"
CPU_MODEL = "qwen2.5:1.5b"
MODELS = {MODEL: "qwen", CPU_MODEL: "qwen_cpu"}


@dataclass(frozen=True)
class Worker:
    node: UUID
    owner: UUID
    model: str = MODEL

    @property
    def key(self):
        return f"ancap:{MODELS[self.model]}:{self.owner}:{self.node}"


def credential(conn):
    value = unseal(conn.secret_box, conn.owner_user_id)
    if conn.kind == "pc_qwen":
        return Worker(
            UUID(value), UUID(str(conn.owner_user_id)), conn.config_json["model"]
        )
    return value


def broker():
    return Redis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        socket_timeout=3,
        socket_connect_timeout=3,
    )


async def _publish(r, key, job, context, raw, *, kind, lease_ttl, payload_ttl):
    # Publish the lease and its encrypted payload together. A worker cannot
    # observe a half-published request, and a busy slot is never overwritten.
    return bool(await r.eval(
        "if redis.call('set',KEYS[1],ARGV[1],'NX','EX',ARGV[3]) then "
        "redis.call('set',KEYS[2],ARGV[2],'EX',ARGV[4]); return 1 end; return 0",
        2, key, context, job, _encode_job(raw, context, kind), lease_ttl, payload_ttl,
    ))


async def _release(r, key, job, context):
    # The answer remains present until the lease is released. Removing it
    # separately would allow a duplicate reply to succeed in that gap.
    # Always clear this job's unique keys, but never release a successor.
    await r.eval(
        "if redis.call('get',KEYS[1])==ARGV[1] then redis.call('del',KEYS[1]) end;"
        "return redis.call('del',KEYS[2],KEYS[3])",
        3, key, context, context + ":answer", job,
    )


async def generate(worker, model, prompt):
    if model not in MODELS or worker.model != model or not 0 < len(prompt) <= 2000:
        return None
    key = worker.key
    job = str(uuid4())
    context = f"{key}:{job}"
    result = None
    try:
        async with asyncio.timeout(55), broker() as r:
            acquired = None
            try:
                acquired = await _publish(
                    r, key, job, context, prompt, kind="prompt", lease_ttl=60, payload_ttl=45,
                )
                if not acquired:
                    return None
                polls = 0
                while True:
                    await asyncio.sleep(0.4)
                    polls += 1
                    # Atomically withdraw only a job nobody has claimed. A slow
                    # active model still has the full response window.
                    if polls == 40 and await r.getdel(context):
                        break
                    answer = await r.get(context + ":answer")
                    if answer:
                        text = unseal(answer, context + ":answer").strip()
                        if text and len(text) <= 12000 and chr(0) not in text:
                            result = text
                        break
            finally:
                # None means the publication response may have been lost.
                # Best-effort cleanup must also cover that ambiguous outcome.
                if acquired is not False:
                    # Marketplace chat cancels generate after a short wait. Shield the
                    # lock release so the next visitor is not blocked by a stale key.
                    try:
                        await asyncio.shield(_release(r, key, job, context))
                    except asyncio.CancelledError:
                        raise
                    except (TimeoutError, RedisError):
                        # Redis keys expire in 45-60s. A cleanup miss must not hide
                        # the generate result or a cancellation of the wait.
                        log.warning("pc_provider cleanup failed job=%s", job)
        return result
    except (TimeoutError, RedisError, ValueError, InvalidTag):
        return None


def agent_model(node):
    cpu = (getattr(node, "metrics", None) or {}).get("qwen_cpu")
    return CPU_MODEL if cpu else MODEL


def agent_key(node):
    return Worker(node.id, node.owner_id, agent_model(node)).key


def polls_model(node, model):
    """Whether the reported model has the slot this claim API polls."""
    metrics = getattr(node, "metrics", None) or {}
    return (
        isinstance(model, str)
        and model in MODELS
        and metrics.get(MODELS[model]) is True
        and model == agent_model(node)
    )


def _shard_slot(node, payload):
    """Match the pinned job against this node's reported shard capability."""
    from app.services.compute_model_shard import valid_model_digest

    if not isinstance(payload, dict) or payload.get("ancap") != "shard":
        return None
    model, digest, phase = (
        payload.get("model"), payload.get("model_digest"), payload.get("phase"),
    )
    if not isinstance(model, str) or model not in MODELS or not valid_model_digest(digest):
        return None
    metrics = getattr(node, "metrics", None) or {}
    # The current claim API polls only its preferred model slot. Use the
    # same capability predicate as the pool planner, without activating
    # another model implicitly.
    if metrics.get("shard") is not True or not polls_model(node, model):
        return None
    key = Worker(node.id, node.owner_id, model).key
    if phase == "finish":
        # Cleanup may still release the old run after a digest change. It
        # carries no input or activation and the worker checks the run binding.
        if any(field in payload for field in ("prompt", "activation", "token")):
            return None
    elif phase in ("prefill", "decode"):
        digests = metrics.get("shard_digests")
        if not isinstance(digests, dict) or digests.get(model) != digest:
            return None
    else:
        return None
    return key


def _encode_job(raw, context, kind):
    # The server chooses the kind; authenticate it with the request context.
    # A customer's ordinary prompt must never become a worker control job.
    return f"{kind}:{seal(raw, f'{context}:{kind}')}"


def _decode_job(box, context):
    import json

    kind, separator, ciphertext = box.partition(":")
    try:
        if separator:
            if kind not in ("prompt", "shard"):
                return None
            raw = unseal(ciphertext, f"{context}:{kind}")
        else:
            # Old in-flight ciphertexts have no authenticated kind. Preserve
            # ordinary prompts but discard the ambiguous legacy shard prefix.
            raw = unseal(box, context)
            if raw.startswith('{"ancap":"shard"'):
                return None
            kind = "prompt"
        if kind == "shard":
            payload = json.loads(raw)
            if not isinstance(payload, dict) or payload.get("ancap") != "shard":
                return None
            return {"kind": "shard", "job": payload, "prompt": raw}
        if not 0 < len(raw) <= 2000:
            return None
        return {"kind": "prompt", "prompt": raw}
    except (ValueError, InvalidTag, RecursionError):
        return None


async def busy(node, *, include_chat: bool = True) -> bool:
    """Whether a chat or shard request holds either provider slot for this node."""
    keys = [
        Worker(node.id, node.owner_id, model).key for model in (MODEL, CPU_MODEL)
    ]
    if include_chat and str(node.id) == CHAT_NODE:
        keys.append(CHAT_SLOT)
    try:
        async with broker() as r:
            return bool(await r.exists(*keys))
    except (RedisError, TimeoutError, OSError, ValueError):
        # Do not start optional work when provider activity cannot be checked.
        log.warning("pc_provider activity check failed node=%s", node.id)
        return True


async def take(node):
    key = agent_key(node)
    async with broker() as r:
        job = await r.get(key)
        if job:
            context = f"{key}:{job}"
            # Recheck the lease and consume its payload atomically. The slot
            # may have expired or been reassigned since the initial GET.
            box = await r.eval(
                "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('getdel',KEYS[2]) end",
                2, key, context, job,
            )
            if box:
                decoded = _decode_job(box, context)
                if decoded is None:
                    return None
                if decoded["kind"] == "shard":
                    # A queued job may outlive the heartbeat used to plan it.
                    if _shard_slot(node, decoded["job"]) != key:
                        # The authenticated shard payload was consumed, so
                        # its coordinator can stop waiting for this hop.
                        # Use only the exact claimed lease, never another
                        # model slot, and retain the first answer if present.
                        try:
                            await _reply_to_slot(r, key, job, '{"failed":true}')
                        except (TimeoutError, RedisError):
                            # A lost rejection still has the original timeout.
                            log.warning("pc_provider shard rejection failed job=%s", job)
                        return None
                    return {"id": job, "kind": "shard", "job": decoded["job"], "prompt": decoded["prompt"]}
                return {"id": job, "prompt": decoded["prompt"]}
    return None


async def _reply_to_slot(r, key, job, text):
    context = f"{key}:{job}:answer"
    return await r.eval(
        "if redis.call('get',KEYS[1])==ARGV[1] then "
        "return redis.call('set',KEYS[2],ARGV[2],'NX','EX',60) end; return -1",
        2, key, context, str(job), seal(text, context),
    )


async def reply(node, job, text):
    preferred = agent_key(node)
    keys = [preferred]
    for model in MODELS:
        key = Worker(node.id, node.owner_id, model).key
        if key != preferred:
            keys.append(key)
    async with broker() as r:
        for key in keys:
            # Heartbeats can change the preferred model after a job is
            # claimed. Try the other owner/node-bound slot only if the
            # current lease is not this job, never for a duplicate answer.
            result = await _reply_to_slot(r, key, job, text)
            if result != -1:
                return bool(result)
    return False


async def exchange(node, payload, *, timeout=50):
    """Send one shard hop to a node and wait for its activation or token."""
    import json

    key = _shard_slot(node, payload)
    if key is None:
        return None
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    if not 0 < len(raw) <= 8_000_000:
        return None
    job = str(uuid4())
    context = f"{key}:{job}"
    result = None
    try:
        async with asyncio.timeout(timeout), broker() as r:
            acquired = None
            try:
                acquired = await _publish(
                    r, key, job, context, raw, kind="shard",
                    lease_ttl=timeout + 5, payload_ttl=timeout,
                )
                if not acquired:
                    return None
                while True:
                    await asyncio.sleep(0.05)
                    answer = await r.get(context + ":answer")
                    if answer:
                        text = unseal(answer, context + ":answer")
                        if text.startswith("{"):
                            parsed = json.loads(text)
                            if isinstance(parsed, dict) and not parsed.get("failed"):
                                result = parsed
                        break
            finally:
                # None means the publication response may have been lost.
                # Best-effort cleanup must also cover that ambiguous outcome.
                if acquired is not False:
                    try:
                        await asyncio.shield(_release(r, key, job, context))
                    except asyncio.CancelledError:
                        raise
                    except (TimeoutError, RedisError):
                        log.warning("pc_provider shard cleanup failed job=%s", job)
        return result
    except (TimeoutError, RedisError, ValueError, InvalidTag):
        return None


async def connect(session, owner, node_id, model=MODEL):
    """Provision only for a verified node belonging to this seller."""
    from sqlalchemy import select

    from app.db.models import ComputeNode, WorkflowConnection
    from app.services.ai_require import require
    from app.services.compute_status import current

    node = await session.scalar(
        select(ComputeNode)
        .where(ComputeNode.id == str(node_id), ComputeNode.owner_id == str(owner))
        .with_for_update()
    )
    require(
        node and current(node) and model in MODELS and node.metrics.get(MODELS[model]),
        "Verified Qwen node required",
    )
    conn = await session.scalar(
        select(WorkflowConnection).where(
            WorkflowConnection.owner_user_id == str(owner),
            WorkflowConnection.kind == "pc_qwen",
            WorkflowConnection.config_json["node"].as_string() == str(node.id),
        )
    )
    if not conn:
        conn = WorkflowConnection(
            owner_user_id=str(owner),
            kind="pc_qwen",
            name="Local Qwen 2.5 3B" if model == MODEL else "Home Qwen 2.5 1.5B",
            config_json={"model": model, "node": str(node.id)},
            secret_box=seal(str(node.id), owner),
        )
        session.add(conn)
        await session.flush()
    return conn
