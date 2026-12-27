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


async def generate(worker, model, prompt):
    if model not in MODELS or worker.model != model or not 0 < len(prompt) <= 2000:
        return None
    key = worker.key
    job = str(uuid4())
    context = f"{key}:{job}"
    result = None
    try:
        async with asyncio.timeout(55), broker() as r:
            if not await r.set(key, job, nx=True, ex=60):
                return None
            try:
                await r.set(context, seal(prompt, context), ex=45)
                polls = 0
                while True:
                    await asyncio.sleep(0.4)
                    polls += 1
                    # Atomically withdraw only a job nobody has claimed. A slow
                    # active model still has the full response window.
                    if polls == 40 and await r.getdel(context):
                        break
                    answer = await r.getdel(context + ":answer")
                    if answer:
                        text = unseal(answer, context + ":answer").strip()
                        if text and len(text) <= 12000 and chr(0) not in text:
                            result = text
                        break
            finally:
                # Marketplace chat cancels generate after a short wait. Shield the
                # lock release so the next visitor is not blocked by a stale key.
                cleanup_failed = False
                try:
                    await asyncio.shield(r.delete(context, context + ":answer"))
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, RedisError):
                    cleanup_failed = True
                try:
                    await asyncio.shield(
                        r.eval(
                            "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end",
                            1,
                            key,
                            job,
                        )
                    )
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, RedisError):
                    cleanup_failed = True
                if cleanup_failed:
                    # Redis keys expire in 45-60s. A cleanup miss must not hide
                    # the generate result or a cancellation of the wait.
                    log.warning("pc_provider cleanup failed job=%s", job)
        return result
    except (TimeoutError, RedisError, ValueError, InvalidTag):
        return None


def agent_key(node):
    cpu = (getattr(node, "metrics", None) or {}).get("qwen_cpu")
    return Worker(node.id, node.owner_id, CPU_MODEL if cpu else MODEL).key


def _decode_job(raw):
    if isinstance(raw, str) and raw.startswith('{"ancap":"shard"'):
        import json

        payload = json.loads(raw)
        if payload.get("ancap") == "shard":
            return {"kind": "shard", "job": payload, "prompt": raw}
    return {"kind": "prompt", "prompt": raw}


async def busy(node) -> bool:
    """Whether a chat or shard request holds either provider slot for this node."""
    keys = [
        Worker(node.id, node.owner_id, model).key for model in (MODEL, CPU_MODEL)
    ]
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
                decoded = _decode_job(unseal(box, context))
                if decoded["kind"] == "shard":
                    return {"id": job, "kind": "shard", "job": decoded["job"], "prompt": decoded["prompt"]}
                return {"id": job, "prompt": decoded["prompt"]}
    return None


async def reply(node, job, text):
    key = agent_key(node)
    async with broker() as r:
        context = f"{key}:{job}:answer"
        # Do not acknowledge an orphaned answer if the lease expired or
        # another request acquired the slot while this reply was arriving.
        # Keep the existing first-answer and expiry semantics.
        return bool(await r.eval(
            "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('set',KEYS[2],ARGV[2],'NX','EX',60) end",
            2, key, context, str(job), seal(text, context),
        ))


async def exchange(node, payload, *, timeout=50):
    """Send one shard hop to a node and wait for its activation or token."""
    import json

    if not isinstance(payload, dict) or payload.get("ancap") != "shard":
        return None
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    if not 0 < len(raw) <= 8_000_000:
        return None
    key = agent_key(node)
    job = str(uuid4())
    context = f"{key}:{job}"
    result = None
    try:
        async with asyncio.timeout(timeout), broker() as r:
            if not await r.set(key, job, nx=True, ex=timeout + 5):
                return None
            try:
                await r.set(context, seal(raw, context), ex=timeout)
                while True:
                    await asyncio.sleep(0.05)
                    answer = await r.getdel(context + ":answer")
                    if answer:
                        text = unseal(answer, context + ":answer")
                        if text.startswith("{"):
                            parsed = json.loads(text)
                            if isinstance(parsed, dict) and not parsed.get("failed"):
                                result = parsed
                        break
            finally:
                try:
                    await asyncio.shield(r.delete(context, context + ":answer"))
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, RedisError):
                    log.warning("pc_provider shard cleanup failed job=%s", job)
                try:
                    await asyncio.shield(
                        r.eval(
                            "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end",
                            1,
                            key,
                            job,
                        )
                    )
                except asyncio.CancelledError:
                    raise
                except (TimeoutError, RedisError):
                    log.warning("pc_provider shard lock cleanup failed job=%s", job)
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
