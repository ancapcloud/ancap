"""Single-flight, short-lived, encrypted requests to an owner-bound Ollama worker."""

import asyncio
from dataclasses import dataclass
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings
from app.services.workflow_ops_support import seal, unseal

MODEL = "qwen2.5:3b"


@dataclass(frozen=True)
class Worker:
    node: UUID
    owner: UUID

    @property
    def key(self):
        return f"ancap:qwen:{self.owner}:{self.node}"


def credential(conn):
    value = unseal(conn.secret_box, conn.owner_user_id)
    if conn.kind == "pc_qwen":
        return Worker(UUID(value), UUID(str(conn.owner_user_id)))
    return value


def broker():
    return Redis.from_url(
        get_settings().redis_url,
        decode_responses=True,
        socket_timeout=3,
        socket_connect_timeout=3,
    )


async def generate(worker, model, prompt):
    if model != MODEL or not 0 < len(prompt) <= 2000:
        return None
    key = worker.key
    job = str(uuid4())
    context = f"{key}:{job}"
    try:
        async with asyncio.timeout(55), broker() as r:
            if not await r.set(key, job, nx=True, ex=60):
                return None
            try:
                await r.set(context, seal(prompt, context), ex=45)
                while True:
                    await asyncio.sleep(0.4)
                    answer = await r.getdel(context + ":answer")
                    if answer:
                        text = unseal(answer, context + ":answer").strip()
                        return (
                            text
                            if text and len(text) <= 12000 and chr(0) not in text
                            else None
                        )
            finally:
                await r.delete(context, context + ":answer")
                await r.eval(
                    "if redis.call('get',KEYS[1])==ARGV[1] then return redis.call('del',KEYS[1]) end",
                    1,
                    key,
                    job,
                )
    except (TimeoutError, RedisError, ValueError, InvalidTag):
        return None


async def take(node):
    key = Worker(node.id, node.owner_id).key
    async with broker() as r:
        job = await r.get(key)
        if job:
            context = f"{key}:{job}"
            box = await r.getdel(context)
            if box:
                return {"id": job, "prompt": unseal(box, context)}


async def reply(node, job, text):
    key = Worker(node.id, node.owner_id).key
    async with broker() as r:
        if await r.get(key) != str(job):
            return False
        context = f"{key}:{job}:answer"
        return await r.set(context, seal(text, context), nx=True, ex=60)


async def connect(session, owner, node_id):
    """Provision only for a verified node belonging to this seller."""
    from sqlalchemy import select

    from app.db.models import ComputeNode, WorkflowConnection
    from app.services.ai_orders import require
    from app.services.compute_orders import current

    node = await session.scalar(
        select(ComputeNode)
        .where(ComputeNode.id == str(node_id), ComputeNode.owner_id == str(owner))
        .with_for_update()
    )
    require(
        node and current(node) and node.metrics.get("qwen"),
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
            name="Local Qwen 2.5 3B",
            config_json={"model": MODEL, "node": str(node.id)},
            secret_box=seal(str(node.id), owner),
        )
        session.add(conn)
        await session.flush()
    return conn
