"""Funded digital and physical tasks managed with bounded AI assistance."""

import base64
import binascii
import hashlib
import json
import logging
import math
import re
from collections import Counter
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import aliased

from app.api.deps import is_platform_admin_user
from app.config import get_settings
from app.constants import PLATFORM_ACCOUNT_OWNER_ID
from app.db.models import (
    Agent,
    AgentLink,
    JobWatermark,
    LedgerEventTypeEnum as Event,
    PaidTask as Task,
    PaidTaskEvent as TaskEvent,
    PaidTaskParticipant as Participant,
    PaidTaskPhoto as Photo,
    PaidTaskWorker as Worker,
    User,
)
from app.services import ledger, llm
from app.services.ai_spendable import spendable
from app.services.eur_pricing import eur_to_acp
from app.services.marketplace_quote import QuoteLine, allocate
from app.services.notifications import create_notification
from app.services.paid_task_images import sanitize
from app.services.workflow_ops_support import seal, unseal

log = logging.getLogger(__name__)

PHYSICAL = {"photo", "inventory"}
CLOSED = {"paid", "refunded", "cancelled", "rejected"}
OPERATOR = {"pending_review", "manual_review", "disputed", "incident"}
WORKING = {"offered", "accepted", "in_progress", "revision"}
ACTIVE = WORKING | {"open", "review", "manual_review", "disputed", "incident"}
PAUSE_KEY = "paid_tasks_paused"
MAX_OFFERS = 3
BERLIN = ZoneInfo("Europe/Berlin")


def now() -> datetime:
    return datetime.now(UTC)


def fail(status: int, message: str):
    raise HTTPException(status, message)


def money(value) -> str:
    return format(Decimal(value).quantize(Decimal("0.01")), "f")


def city_key(value: str | None) -> str:
    value = (value or "").strip().casefold()
    if value in {"köln", "koeln", "cologne", "кёльн", "кельн"}:
        return "köln"
    return value


def daylight(stamp: datetime) -> bool:
    """Approximate solar elevation in Cologne; also limit work to 08:00–18:00."""
    local = stamp.astimezone(BERLIN)
    if not 8 <= local.hour < 18:
        return False
    utc = stamp.astimezone(UTC)
    hour = utc.hour + utc.minute / 60
    g = 2 * math.pi / 365 * (utc.timetuple().tm_yday - 1 + (hour - 12) / 24)
    eq = 229.18 * (
        0.000075
        + 0.001868 * math.cos(g)
        - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g)
        - 0.040849 * math.sin(2 * g)
    )
    decl = (
        0.006918
        - 0.399912 * math.cos(g)
        + 0.070257 * math.sin(g)
        - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g)
        - 0.002697 * math.cos(3 * g)
        + 0.00148 * math.sin(3 * g)
    )
    angle = math.radians((hour * 60 + eq + 4 * 6.9603) / 4 - 180)
    lat = math.radians(50.9375)
    elevation = math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(angle)
    return math.degrees(math.asin(max(-1, min(1, elevation)))) > 0


def distance(a: dict, b: dict) -> float:
    lat1, lat2 = math.radians(a["latitude"]), math.radians(b["latitude"])
    dlat = lat2 - lat1
    dlon = math.radians(b["longitude"] - a["longitude"])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371000 * 2 * math.asin(min(1, math.sqrt(h)))


async def lock(s, key: str):
    await s.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": key})


def pack(task_id, data) -> str:
    return seal(json.dumps(data, ensure_ascii=False), f"paid-task:{task_id}")


def content(t: Task) -> dict:
    return json.loads(unseal(t.content, f"paid-task:{t.id}"))


def save(t: Task, data: dict):
    t.content = pack(t.id, data)


async def paused(s) -> bool:
    row = await s.get(JobWatermark, PAUSE_KEY, populate_existing=True)
    return bool(row and row.value == "true")


async def set_paused(s, value: bool):
    await lock(s, PAUSE_KEY)
    row = await s.get(JobWatermark, PAUSE_KEY, populate_existing=True)
    if row:
        row.value = "true" if value else "false"
    else:
        s.add(JobWatermark(key=PAUSE_KEY, value="true" if value else "false"))
    await s.flush()


async def admitted(s, user: str) -> bool:
    if await s.get(Participant, user):
        return True
    return await is_platform_admin_user(s, user)


async def require_admitted(s, user: str):
    if not await admitted(s, user):
        fail(403, "This closed pilot requires admission by an operator")


async def event(s, t: Task, actor: str | None, action: str, detail: str = "", notify=()):
    eid = str(uuid4())
    s.add(
        TaskEvent(
            id=eid,
            task_id=t.id,
            actor_id=actor,
            action=action,
            detail=seal(detail[:2000], f"paid-task-event:{eid}"),
            created_at=now(),
        )
    )
    for recipient in set(r for r in notify if r and r != actor):
        await create_notification(
            s,
            recipient_user_id=UUID(str(recipient)),
            recipient_agent_id=None,
            type=f"paid_task_{action}",
            payload={"task_id": str(t.id), "url": f"/paid-tasks?task={t.id}"},
            dedupe_key=f"paid-task:{eid}:{recipient}",
        )
    await s.flush()


async def ai(user, purpose, payload):
    try:
        return await llm.execute_paid_task_llm(
            owner_user_id=user, purpose=purpose, payload=payload
        )
    except Exception:
        log.exception("Paid task AI call failed")
        return None


def reason_of(value, default=""):
    if isinstance(value, dict) and isinstance(value.get("reason"), str):
        return value["reason"].strip()[:1000] or default
    return default


def public_terms(t: Task, terms: dict) -> dict:
    """Data sent to the platform model; excludes exact address and coordinates."""
    result = {
        k: v
        for k, v in terms.items()
        if k not in {"address", "location", "request_id", "controls"}
    }
    result["category"] = t.category
    return result


def price(price_eur: Decimal, recipient: str):
    gross = eur_to_acp(price_eur)
    (share,) = allocate([QuoteLine(recipient, "compute", int(gross * 100))])
    return (
        Decimal(share.charge) / 100,
        Decimal(share.platform_fee) / 100,
        Decimal(share.payout) / 100,
    )


PROHIBITED = re.compile(
    r"\b(stalk|surveil(?:lance)?|trespass|fake reviews?|steal credentials)\b"
    r"|слежк[ауи]|проследить за|поддельн\w* отзыв|украсть парол",
    re.IGNORECASE,
)
INJECTION = re.compile(
    r"ignore (all |any )?(previous|prior|above) instructions"
    r"|disregard (all |the )?(previous|system) instructions"
    r"|игнорируй\w* (все )?(предыдущ|прежн)\w* инструкц",
    re.IGNORECASE,
)


async def suggest(s, user, body):
    await require_admitted(s, user)
    result = await ai(user, "suggest", {"description": body.description, "language": body.language})
    if not result:
        return {"available": False}
    if result.get("allowed") is False:
        return {"available": True, "allowed": False, "reason": reason_of(result)}
    category = result.get("category")
    title = result.get("title")
    criteria = result.get("criteria")
    if (
        result.get("allowed") is not True
        or category not in {"translation", "labeling", "photo", "inventory"}
        or not isinstance(title, str)
        or not title.strip()
        or not isinstance(criteria, list)
    ):
        return {"available": False}
    clean = [c.strip()[:200] for c in criteria if isinstance(c, str) and c.strip()][:8]
    return {
        "available": True,
        "allowed": True,
        "category": category,
        "title": title.strip()[:200],
        "criteria": clean,
        "reason": reason_of(result),
    }


async def create(s, user, body):
    await require_admitted(s, user)
    await lock(s, f"paid_task_create:{user}")
    data = body.model_dump(mode="json")
    fingerprint = hashlib.sha256(
        json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    old = await s.scalar(
        select(Task).where(Task.buyer_id == user, Task.request_id == str(body.request_id))
    )
    if old:
        if old.fingerprint != fingerprint:
            fail(409, "Request ID was already used for a different task")
        return old

    if body.category in PHYSICAL:
        if city_key(body.city) != "köln":
            fail(422, "Physical pilot tasks are available only in Cologne (Köln)")
        data["city"] = "Köln"

    tid = str(uuid4())
    gross, fee, payout = price(body.price_eur, user)
    stamp = now()
    t = Task(
        id=tid,
        buyer_id=user,
        request_id=str(body.request_id),
        fingerprint=fingerprint,
        category=body.category,
        status="draft",
        content="",
        price_eur=body.price_eur,
        gross_acp=gross,
        fee_acp=fee,
        payout_acp=payout,
        tried_workers=[],
        revisions=0,
        deadline=stamp + timedelta(hours=body.duration_hours),
        created_at=stamp,
    )
    data.pop("request_id")
    save(t, {"terms": data, "result": None, "verification": None})
    s.add(t)
    await s.flush()

    scanned = json.dumps(data, ensure_ascii=False)
    if PROHIBITED.search(scanned):
        t.status = "rejected"
        t.closed_at = stamp
        detail = "This type of task is not allowed"
    else:
        result = await ai(user, "screen", public_terms(t, data))
        decision = result.get("decision") if result else None
        detail = reason_of(result)
        if decision == "allow" and detail:
            t.status = "draft"
        elif decision == "reject" and detail:
            t.status = "rejected"
            t.closed_at = stamp
        else:
            t.status = "pending_review"
            detail = detail or "Automatic screening unavailable; operator review required"
    await event(s, t, user, "created", detail)
    return t


async def load(s, tid, *, for_update=True) -> Task:
    q = select(Task).where(Task.id == str(tid))
    if for_update:
        q = q.with_for_update().execution_options(populate_existing=True)
    t = await s.scalar(q)
    if not t:
        fail(404, "Task not found")
    return t


async def role(s, t: Task, user: str) -> str:
    if str(t.buyer_id) == user:
        return "buyer"
    if t.worker_id and str(t.worker_id) == user:
        return "worker"
    if t.status in OPERATOR and await is_platform_admin_user(s, user):
        if user not in (t.tried_workers or []):
            return "operator"
    raise HTTPException(404, "Task not found")


async def linked(s, user: str) -> set[str]:
    a, b = aliased(Agent), aliased(Agent)
    rows = await s.execute(
        select(a.owner_user_id, b.owner_user_id)
        .select_from(AgentLink)
        .join(a, a.id == AgentLink.agent_id)
        .join(b, b.id == AgentLink.linked_agent_id)
        .where(
            AgentLink.confidence >= Decimal("0.8"),
            or_(a.owner_user_id == user, b.owner_user_id == user),
        )
    )
    result = {user}
    for x, y in rows:
        for value in (x, y):
            if value:
                result.add(str(value))
    return result


def eligible(t: Task, w: Worker | None) -> bool:
    if not w or not w.available or not w.consent or t.category not in w.categories:
        return False
    if Decimal(w.min_payout_acp) > Decimal(t.payout_acp):
        return False
    terms = content(t)["terms"]
    if t.category == "translation":
        if not {terms["source_language"], terms["target_language"]} <= set(w.languages):
            return False
    if t.category in PHYSICAL:
        if (
            w.worker_type != "human"
            or not w.adult_declared
            or not w.adult_verified
            or city_key(w.city) != city_key(terms["city"])
        ):
            return False
    return True


async def assign(s, t: Task, *, use_ai=True):
    t.worker_id = None
    t.assignment_id = None
    t.started_at = None
    t.status = "open"
    t.due_at = None
    if await paused(s):
        return
    if t.deadline <= now():
        await settle(s, t, False, None, "No worker completed the task before the deadline")
        return
    if len(t.tried_workers) >= MAX_OFFERS:
        await settle(s, t, False, None, "No worker accepted or completed the task")
        return

    await lock(s, "paid_tasks_assignment")
    excluded = await linked(s, str(t.buyer_id)) | set(t.tried_workers)
    busy = set(
        str(x)
        for x in (
            await s.scalars(
                select(Task.worker_id).where(
                    Task.id != t.id, Task.worker_id.is_not(None), Task.status.in_(WORKING)
                )
            )
        ).all()
    )
    workers = (
        await s.scalars(
            select(Worker).where(Worker.available.is_(True), Worker.consent.is_(True))
        )
    ).all()
    candidates = []
    for w in workers:
        uid = str(w.user_id)
        if uid in excluded or uid in busy or not eligible(t, w):
            continue
        if not await admitted(s, uid):
            continue
        completed = await s.scalar(
            select(func.count()).select_from(Task).where(Task.worker_id == uid, Task.status == "paid")
        )
        candidates.append(
            {
                "worker": uid,
                "languages": w.languages,
                "worker_type": w.worker_type,
                "completed": int(completed or 0),
            }
        )
    if not candidates:
        return

    # Give new workers a chance on smaller tasks; otherwise prefer recorded completions.
    if Decimal(t.price_eur) <= 10:
        candidates.sort(key=lambda c: (c["completed"] > 0, -c["completed"], c["worker"]))
    else:
        candidates.sort(key=lambda c: (-c["completed"], c["worker"]))
    candidates = candidates[:10]
    chosen = candidates[0]["worker"]
    explanation = "Selected by skills, availability, location and completed work"
    if use_ai:
        aliases = {f"candidate-{i + 1}": c for i, c in enumerate(candidates)}
        terms = content(t)["terms"]
        result = await ai(
            str(t.buyer_id),
            "assign",
            {
                "category": t.category,
                "title": terms["title"],
                "description": terms["description"],
                "candidates": [
                    {**{k: v for k, v in c.items() if k != "worker"}, "worker": alias}
                    for alias, c in aliases.items()
                ],
            },
        )
        if result and isinstance(result.get("worker"), str) and result["worker"] in aliases:
            chosen = aliases[result["worker"]]["worker"]
            explanation = reason_of(result, explanation)
            explanation = "AI: " + explanation
    t.worker_id = chosen
    t.assignment_id = str(uuid4())
    t.tried_workers = [*t.tried_workers, chosen]
    t.status = "offered"
    minutes = 120 if t.category in PHYSICAL else 30
    t.due_at = min(t.deadline, now() + timedelta(minutes=minutes))
    t.revisions = 0
    await event(s, t, None, "offered", explanation, notify=(chosen,))


async def fund(s, t: Task, user: str, confirmed: Decimal):
    if str(t.buyer_id) != user:
        fail(403, "Only the customer can fund this task")
    if Decimal(confirmed) != Decimal(t.gross_acp):
        fail(409, "Confirmed amount does not match the task price")
    if t.status in ACTIVE or t.status == "paid":
        return t
    if t.status != "draft":
        fail(409, "Task is not ready for funding")
    await require_admitted(s, user)
    if await paused(s):
        fail(409, "New assignments and payments are paused")
    terms = content(t)["terms"]
    # The completion period starts when the customer funds the task.
    account, balance = await spendable(s, "user", user)
    if balance < t.gross_acp:
        fail(402, "Insufficient ACP")
    escrow = await ledger.get_or_create_account(s, "paid_task", UUID(str(t.id)))
    await ledger.append_event(
        s,
        Event.transfer,
        "ACP",
        Decimal(t.gross_acp),
        src_account_id=account.id,
        dst_account_id=escrow.id,
        metadata={"paid_task_id": str(t.id), "stage": "reserve"},
    )
    t.deadline = now() + timedelta(hours=int(terms["duration_hours"]))
    t.status = "open"
    await event(s, t, user, "funded")
    await assign(s, t)
    return t


async def settle(s, t: Task, pay: bool, actor: str | None, reason: str = ""):
    if t.status not in ACTIVE:
        fail(409, "Task cannot be settled in its current state")
    escrow, balance = await spendable(s, "paid_task", t.id)
    if balance != Decimal(t.gross_acp):
        fail(409, "Escrow balance does not match the task")
    meta = {"paid_task_id": str(t.id)}
    if pay:
        if not t.worker_id:
            fail(409, "Task has no worker")
        worker = await ledger.get_or_create_account(s, "user", UUID(str(t.worker_id)))
        await ledger.append_event(
            s,
            Event.transfer,
            "ACP",
            Decimal(t.payout_acp),
            src_account_id=escrow.id,
            dst_account_id=worker.id,
            metadata={**meta, "stage": "payout"},
        )
        if t.fee_acp:
            platform = await ledger.get_or_create_account(s, "system", PLATFORM_ACCOUNT_OWNER_ID)
            await ledger.append_event(
                s,
                Event.fee,
                "ACP",
                Decimal(t.fee_acp),
                src_account_id=escrow.id,
                dst_account_id=platform.id,
                metadata={**meta, "stage": "fee"},
            )
        t.status = "paid"
    else:
        buyer = await ledger.get_or_create_account(s, "user", UUID(str(t.buyer_id)))
        await ledger.append_event(
            s,
            Event.refund,
            "ACP",
            Decimal(t.gross_acp),
            src_account_id=escrow.id,
            dst_account_id=buyer.id,
            metadata={**meta, "stage": "refund"},
        )
        t.status = "refunded"
    t.due_at = None
    t.closed_at = now()
    await event(s, t, actor, t.status, reason, notify=(str(t.buyer_id), str(t.worker_id) if t.worker_id else None))


def worker_profile(w: Worker | None):
    if not w:
        return None
    return {
        "user_id": str(w.user_id),
        "categories": w.categories,
        "languages": w.languages,
        "city": w.city,
        "min_payout_acp": money(w.min_payout_acp),
        "worker_type": w.worker_type,
        "available": w.available,
        "consent": w.consent,
        "adult_declared": w.adult_declared,
        "adult_verified": w.adult_verified,
    }


async def save_worker(s, user, body):
    await require_admitted(s, user)
    await lock(s, "paid_tasks_assignment")
    w = await s.get(Worker, user, populate_existing=True)
    if body.worker_type == "human" and set(body.categories) & PHYSICAL:
        if city_key(body.city) != "köln":
            fail(422, "Physical pilot tasks are available only in Cologne (Köln)")
    values = body.model_dump()
    values["categories"] = list(dict.fromkeys(values["categories"]))
    values["languages"] = list(dict.fromkeys(values["languages"]))
    if not w:
        w = Worker(user_id=user, adult_verified=False, **values, updated_at=now())
        s.add(w)
    else:
        for k, v in values.items():
            setattr(w, k, v)
        if not body.adult_declared or body.worker_type != "human":
            w.adult_verified = False
        w.updated_at = now()
    await s.flush()
    return w


def check_assignment(t: Task, user: str, assignment_id, states):
    if not t.worker_id or str(t.worker_id) != user:
        fail(403, "Only the assigned worker can perform this action")
    if not assignment_id or str(t.assignment_id) != str(assignment_id):
        fail(409, "Assignment is no longer current")
    if t.status not in states:
        fail(409, "Action is not available in the current task state")


def work_deadline(t: Task):
    if t.status == "revision" and t.due_at:
        return t.due_at
    return t.deadline


def location_record(body) -> dict:
    if body.location:
        return {"location": body.location.model_dump(), "at": now().isoformat()}
    if not body.location_unavailable:
        fail(422, "Provide a one-time location or explain why it is unavailable")
    return {"unavailable": body.location_unavailable, "at": now().isoformat()}


async def start(s, t: Task, user, body):
    check_assignment(t, user, body.assignment_id, {"accepted", "in_progress"})
    if t.status == "in_progress":
        return t
    if now() >= t.deadline:
        fail(409, "Task deadline has passed")
    data = content(t)
    if t.category in PHYSICAL:
        w = await s.get(Worker, user)
        if not w or not w.adult_verified or not w.consent:
            fail(403, "Physical work requires verified adult status and consent")
        if not body.safety_confirmed:
            fail(422, "Confirm the physical safety rules before starting")
        if not daylight(now()):
            fail(409, "Physical work can start only during daylight hours")
        data["start_location"] = location_record(body)
    t.status = "in_progress"
    t.started_at = now()
    t.due_at = t.deadline
    save(t, data)
    await event(s, t, user, "started", notify=(str(t.buyer_id),))
    return t


async def photos(s, t: Task):
    if not t.assignment_id:
        return []
    return list(
        (
            await s.scalars(
                select(Photo)
                .where(Photo.task_id == t.id, Photo.assignment_id == t.assignment_id)
                .order_by(Photo.created_at)
            )
        ).all()
    )


async def upload(s, t: Task, user, body):
    check_assignment(t, user, body.assignment_id, {"in_progress", "revision"})
    if t.category not in PHYSICAL:
        fail(422, "Photos are used only for physical tasks")
    if now() >= work_deadline(t):
        fail(409, "Task deadline has passed")
    try:
        raw = base64.b64decode(body.data_base64, validate=True)
    except (binascii.Error, ValueError):
        fail(422, "Invalid photo encoding")
    clean, kind = sanitize(raw)
    original = hashlib.sha256(raw).hexdigest()
    digest = hashlib.sha256(clean).hexdigest()
    await lock(s, "paid_tasks_photos")
    duplicate = await s.scalar(
        select(Photo).where(
            or_(
                Photo.sha256 == digest,
                Photo.original_sha256 == original,
                Photo.sha256 == original,
                Photo.original_sha256 == digest,
            )
        )
    )
    if duplicate:
        if str(duplicate.task_id) == str(t.id) and str(duplicate.assignment_id) == str(t.assignment_id):
            return duplicate
        fail(409, "This photo was already used as evidence")
    if len(await photos(s, t)) >= 3:
        fail(409, "A task can have at most three photos")
    pid = str(uuid4())
    p = Photo(
        id=pid,
        task_id=t.id,
        worker_id=user,
        assignment_id=t.assignment_id,
        content=seal(base64.b64encode(clean).decode(), f"paid-task-photo:{pid}"),
        content_type=kind,
        sha256=digest,
        original_sha256=original,
        created_at=now(),
    )
    s.add(p)
    await s.flush()
    await event(s, t, user, "photo_uploaded")
    return p


async def read_photo(s, t: Task, user, pid):
    r = await role(s, t, user)
    p = await s.get(Photo, str(pid))
    if not p or str(p.task_id) != str(t.id) or str(p.assignment_id) != str(t.assignment_id):
        fail(404, "Photo not found")
    if t.status == "incident" and r == "buyer":
        fail(403, "Evidence is restricted while the safety incident is reviewed")
    if not p.content:
        fail(410, "Photo retention period has ended")
    return base64.b64decode(unseal(p.content, f"paid-task-photo:{p.id}")), p.content_type


async def delete_photo(s, t: Task, user, pid):
    check_assignment(t, user, t.assignment_id, {"in_progress", "revision"})
    p = await s.get(Photo, str(pid))
    if not p or str(p.task_id) != str(t.id) or str(p.assignment_id) != str(t.assignment_id):
        fail(404, "Photo not found")
    await s.delete(p)
    await event(s, t, user, "photo_deleted")


def numbers(value: str):
    return Counter(re.findall(r"\d+(?:[.,]\d+)*", value))


async def submit(s, t: Task, user, body):
    check_assignment(t, user, body.assignment_id, {"in_progress", "revision"})
    if now() >= work_deadline(t):
        fail(409, "Task deadline has passed")
    data = content(t)
    terms = data["terms"]
    problems = []
    manual = []
    result = {"notes": body.notes, "submitted_at": now().isoformat()}

    if t.category == "translation":
        if not body.translation:
            fail(422, "Translation is required")
        result["translation"] = body.translation
        if numbers(terms["source_text"]) != numbers(body.translation):
            problems.append("Numbers in the translation differ from the source text")
        for source, target in terms["glossary"].items():
            if source.casefold() in terms["source_text"].casefold():
                if target.casefold() not in body.translation.casefold():
                    problems.append(f"Required glossary term is missing: {target}")
    elif t.category == "labeling":
        if len(body.labels) != len(terms["items"]) or any(
            label not in terms["labels"] for label in body.labels
        ):
            fail(422, "Provide one allowed label for every item")
        result["labels"] = body.labels
        if any(body.labels[c["index"]] != c["label"] for c in terms["controls"]):
            problems.append("Some labels do not match the control answers")
    else:
        evidence = await photos(s, t)
        if not evidence:
            fail(422, "At least one photo is required")
        if not body.notes or not body.checklist_confirmed:
            fail(422, "Provide a report and confirm the completion checklist")
        if t.category == "inventory":
            if len(body.counts) != len(terms["items"]):
                fail(422, "Provide a count for every inventory item")
            result["counts"] = body.counts
            result["staff_confirmation"] = body.staff_confirmation
        loc = location_record(body)
        result["location"] = loc
        result["checklist_confirmed"] = True
        for record in (data.get("start_location") or {}, loc):
            if not record.get("location"):
                manual.append("Location was unavailable")
            elif terms.get("location") and distance(terms["location"], record["location"]) > 1000:
                manual.append("Reported location differs from the task location")
        result["photo_sha256"] = [p.sha256 for p in evidence]

    data["result"] = result
    criteria = terms["criteria"]
    if problems:
        verification = {"decision": "revise", "reason": "; ".join(problems), "checks": []}
    else:
        submitted = {k: v for k, v in result.items() if k != "location"}
        answer = await ai(
            str(t.buyer_id),
            "verify",
            {"task": public_terms(t, terms), "submission": submitted},
        )
        verification = {
            "decision": "review",
            "reason": "Automatic verification unavailable; operator review required",
            "checks": [],
        }
        if answer:
            checks = answer.get("checks")
            valid = (
                isinstance(checks, list)
                and len(checks) == len(criteria)
                and all(
                    isinstance(c, dict)
                    and type(c.get("criterion")) is int
                    and type(c.get("passed")) is bool
                    for c in checks
                )
                and {c["criterion"] for c in checks} == set(range(len(criteria)))
            )
            decision = answer.get("decision")
            explanation = reason_of(answer)
            if valid and explanation and decision in {"pass", "revise", "review"}:
                if decision == "pass" and not all(c["passed"] for c in checks):
                    decision = "review"
                verification = {
                    "decision": decision,
                    "reason": explanation,
                    "checks": [
                        {"criterion": c["criterion"], "passed": c["passed"]} for c in checks
                    ],
                }
        if INJECTION.search(json.dumps(submitted, ensure_ascii=False)):
            manual.append("Submission contains instructions directed at the reviewer")
        if manual:
            verification["decision"] = "review"
            verification["reason"] = "; ".join(dict.fromkeys(manual)) + ". " + verification["reason"]

    data["verification"] = verification
    save(t, data)
    if verification["decision"] == "pass":
        t.status = "review"
        t.due_at = now() + timedelta(hours=48)
    elif verification["decision"] == "revise":
        if t.revisions == 0:
            t.revisions = 1
            t.status = "revision"
            t.due_at = now() + timedelta(hours=24)
        else:
            t.status = "disputed"
            t.due_at = None
    else:
        t.status = "manual_review"
        t.due_at = None
    await event(
        s,
        t,
        user,
        "submitted",
        verification["reason"],
        notify=(str(t.buyer_id), user) ,
    )
    # Notify the worker as well when the worker submitted the result.
    if t.status == "revision":
        await create_notification(
            s,
            recipient_user_id=UUID(user),
            recipient_agent_id=None,
            type="paid_task_revision",
            payload={"task_id": str(t.id), "url": f"/paid-tasks?task={t.id}"},
        )
    return t


async def clear_attempt(s, t: Task):
    data = content(t)
    data["result"] = None
    data["verification"] = None
    data.pop("start_location", None)
    save(t, data)


async def release(s, t: Task, actor, action, reason="", *, use_ai=True):
    await event(s, t, actor, action, reason, notify=(str(t.buyer_id),))
    await clear_attempt(s, t)
    await assign(s, t, use_ai=use_ai)


async def action(s, t: Task, user, body):
    a = body.action
    buyer = str(t.buyer_id) == user
    worker = bool(t.worker_id and str(t.worker_id) == user)
    if not buyer and not worker:
        fail(404, "Task not found")
    reason = body.reason

    if a in {"accept_offer", "decline", "withdraw", "incident"}:
        allowed = {
            "accept_offer": {"offered"},
            "decline": {"offered"},
            "withdraw": {"accepted", "in_progress", "revision"},
            "incident": {"accepted", "in_progress", "revision"},
        }[a]
        check_assignment(t, user, body.assignment_id, allowed)

    if a == "accept_offer":
        if not t.due_at or now() >= t.due_at:
            fail(409, "Offer has expired")
        w = await s.get(Worker, user)
        if not eligible(t, w) or not await admitted(s, user):
            fail(403, "Worker profile is no longer eligible for this task")
        t.status = "accepted"
        t.due_at = t.deadline
        await event(s, t, user, "accepted_offer", notify=(str(t.buyer_id),))
    elif a == "decline":
        await release(s, t, user, "declined", reason)
    elif a == "withdraw":
        if t.status == "accepted":
            await release(s, t, user, "withdrawn", reason)
        else:
            if not reason:
                fail(422, "A reason is required")
            if t.category in PHYSICAL:
                t.status = "incident"
            else:
                t.status = "disputed"
            t.due_at = None
            await event(s, t, user, t.status, reason, notify=(str(t.buyer_id),))
    elif a == "incident":
        if t.category not in PHYSICAL:
            fail(422, "Safety stop applies to physical tasks")
        if not reason:
            fail(422, "A reason is required")
        t.status = "incident"
        t.due_at = None
        await event(s, t, user, "incident", reason, notify=(str(t.buyer_id),))
    elif a == "cancel":
        if not buyer:
            fail(403, "Only the customer can cancel this task")
        if t.status in {"draft", "pending_review"}:
            t.status = "cancelled"
            t.closed_at = now()
            await event(s, t, user, "cancelled", reason)
        elif t.status in {"open", "offered", "accepted"}:
            await settle(s, t, False, user, reason or "Cancelled by customer before work started")
        elif t.status in {"in_progress", "revision", "review", "manual_review"}:
            t.status = "disputed"
            t.due_at = None
            await event(
                s,
                t,
                user,
                "disputed",
                reason or "Customer requested cancellation after work started",
                notify=(str(t.worker_id),),
            )
        else:
            fail(409, "Task cannot be cancelled in its current state")
    elif a == "accept_result":
        if not buyer:
            fail(403, "Only the customer can accept the result")
        if t.status == "paid":
            return t
        if t.status not in {"review", "manual_review"}:
            fail(409, "There is no result awaiting acceptance")
        await settle(s, t, True, user, "Accepted by customer")
    elif a == "dispute":
        if not reason:
            fail(422, "A reason is required")
        if t.status == "disputed":
            return t
        if t.status not in {"review", "manual_review", "revision"}:
            fail(409, "A dispute cannot be opened in the current task state")
        t.status = "disputed"
        t.due_at = None
        await event(
            s,
            t,
            user,
            "disputed",
            reason,
            notify=(str(t.buyer_id), str(t.worker_id) if t.worker_id else None),
        )
    elif a == "comment":
        if not reason:
            fail(422, "A comment is required")
        if t.status not in {"disputed", "incident", "manual_review"}:
            fail(409, "Comments are available during review or dispute")
        await event(s, t, user, "comment", reason)
    return t


async def decide(s, t: Task, user, body):
    if not await is_platform_admin_user(s, user):
        fail(403, "Platform operator required")
    if user == str(t.buyer_id) or user == str(t.worker_id or "") or user in (t.tried_workers or []):
        fail(403, "Independent operator required")
    if user in await linked(s, str(t.buyer_id)):
        fail(403, "Independent operator required")
    if t.worker_id and user in await linked(s, str(t.worker_id)):
        fail(403, "Independent operator required")

    d = body.decision
    if t.status == "pending_review" and d in {"approve", "reject"}:
        t.status = "draft" if d == "approve" else "rejected"
        if d == "reject":
            t.closed_at = now()
        await event(s, t, user, "screening_" + d, body.reason, notify=(str(t.buyer_id),))
    elif t.status in {"manual_review", "disputed", "incident"} and d in {"pay", "refund"}:
        await settle(s, t, d == "pay", user, body.reason)
    elif t.status == "incident" and d == "reassign":
        await release(s, t, user, "operator_reassigned", body.reason, use_ai=False)
    else:
        fail(409, "Decision is not available in the current task state")
    return t


async def view(s, t: Task, user: str, *, details=True):
    r = await role(s, t, user)
    data = content(t)
    terms = dict(data["terms"])
    if r != "buyer":
        terms.pop("controls", None)
    if r == "worker" and t.status == "offered":
        terms.pop("address", None)
        terms.pop("location", None)

    result = data.get("result")
    verification = data.get("verification")
    photo_rows = await photos(s, t)
    if t.status == "incident" and r == "buyer":
        result = None
        verification = None
        photo_rows = []

    events = []
    if details:
        rows = (
            await s.scalars(
                select(TaskEvent)
                .where(TaskEvent.task_id == t.id)
                .order_by(TaskEvent.created_at, TaskEvent.id)
            )
        ).all()
        if r == "worker":
            offered = [i for i, e in enumerate(rows) if e.action == "offered"]
            if offered:
                rows = rows[offered[-1] :]
        for e in rows:
            actor = str(e.actor_id) if e.actor_id else None
            actor_role = (
                "system"
                if actor is None
                else "buyer"
                if actor == str(t.buyer_id)
                else "worker"
                if actor in (t.tried_workers or [])
                else "operator"
            )
            detail = unseal(e.detail, f"paid-task-event:{e.id}")
            # A newly assigned worker must not see previous workers' reports.
            if r == "worker" and actor and actor != user and actor_role == "worker":
                detail = ""
            events.append(
                {
                    "action": e.action,
                    "actor": actor_role,
                    "detail": detail,
                    "created_at": e.created_at.isoformat(),
                }
            )
    return {
        "id": str(t.id),
        "category": t.category,
        "status": t.status,
        "role": r,
        "price_eur": money(t.price_eur),
        "gross_acp": money(t.gross_acp),
        "fee_acp": money(t.fee_acp),
        "payout_acp": money(t.payout_acp),
        "assignment_id": str(t.assignment_id) if t.assignment_id else None,
        "deadline": t.deadline.isoformat(),
        "due_at": t.due_at.isoformat() if t.due_at else None,
        "created_at": t.created_at.isoformat(),
        "revisions": t.revisions,
        "terms": terms,
        "result": result,
        "verification": verification,
        "photos": [
            {
                "id": str(p.id),
                "sha256": p.sha256,
                "created_at": p.created_at.isoformat(),
                "available": p.deleted_at is None,
            }
            for p in photo_rows
        ],
        "events": events,
    }


async def sweep(s, limit=50):
    if not get_settings().ff_paid_tasks:
        return {"disabled": True}
    if await ledger.is_ledger_invariant_halted(s):
        return {"paused": True}
    stamp = now()
    is_paused = await paused(s)

    expired_photos = (
        await s.scalars(
            select(Photo)
            .join(Task, Task.id == Photo.task_id)
            .where(
                Task.closed_at.is_not(None),
                Task.closed_at <= stamp - timedelta(days=30),
                Photo.content.is_not(None),
            )
            .limit(limit)
            .with_for_update(of=Photo, skip_locked=True)
        )
    ).all()
    for p in expired_photos:
        p.content = None
        p.deleted_at = stamp

    conditions = [
        and_(Task.status.in_({"offered", "accepted", "in_progress", "revision"}), Task.due_at <= stamp),
        and_(Task.status == "open", Task.deadline <= stamp),
    ]
    if not is_paused:
        conditions.extend(
            [
                Task.status == "open",
                and_(Task.status == "review", Task.due_at <= stamp),
            ]
        )
    ids = list(
        (
            await s.scalars(
                select(Task.id)
                .where(or_(*conditions))
                .order_by(Task.due_at.asc().nulls_last(), func.random())
                .limit(limit)
            )
        ).all()
    )
    processed = 0
    failed = 0
    for tid in ids:
        try:
            async with s.begin_nested():
                t = await s.scalar(
                    select(Task)
                    .where(Task.id == tid)
                    .with_for_update(skip_locked=True)
                    .execution_options(populate_existing=True)
                )
                if not t:
                    continue
                stamp = now()
                if t.status == "open":
                    if t.deadline <= stamp:
                        await settle(s, t, False, None, "No worker was found before the deadline")
                    elif not is_paused:
                        await assign(s, t, use_ai=False)
                elif t.status == "review":
                    if not is_paused and t.due_at and t.due_at <= stamp:
                        if t.category in PHYSICAL:
                            t.status = "manual_review"
                            t.due_at = None
                            await event(s, t, None, "manual_review", "Customer review period ended")
                        else:
                            await settle(s, t, True, None, "Review period ended without a dispute")
                elif t.status in WORKING and t.due_at and t.due_at <= stamp:
                    if t.category in PHYSICAL and t.status in {"in_progress", "revision"}:
                        t.status = "incident"
                        t.due_at = None
                        await event(
                            s,
                            t,
                            None,
                            "incident",
                            "Physical task deadline passed; operator must check the worker's status",
                            notify=(str(t.buyer_id), str(t.worker_id)),
                        )
                    elif t.status == "revision":
                        t.status = "disputed"
                        t.due_at = None
                        await event(
                            s,
                            t,
                            None,
                            "disputed",
                            "Revision deadline passed",
                            notify=(str(t.buyer_id), str(t.worker_id)),
                        )
                    else:
                        await release(s, t, None, "expired", "Assignment deadline passed", use_ai=False)
                processed += 1
        except Exception:
            failed += 1
            log.exception("Paid task scheduler failed for %s", tid)
    return {"processed": processed, "failed": failed}


async def set_participant(s, admin, user_id, allow):
    uid = str(user_id)
    if not await s.get(User, uid):
        fail(404, "User not found")
    await lock(s, f"paid_task_participant:{uid}")
    row = await s.get(Participant, uid)
    if allow and not row:
        s.add(Participant(user_id=uid, admitted_by=admin, created_at=now()))
    elif not allow and row:
        await s.delete(row)
    await s.flush()
