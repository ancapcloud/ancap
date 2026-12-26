"""Checked internet-model intake. Silent download is forbidden."""

from __future__ import annotations

from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from app.db.models import ComputeModelCheck, ComputeModelClassConsent, ComputeNode
from app.services.compute_clock import now
from app.services.compute_consent import model_download_allowed, require_active
from app.services.compute_models import (
    advertised,
    aliases,
    normalize,
    request_load,
    same_model,
    valid_model_id,
)

MODEL_CLASSES = ("huggingface", "ollama", "openai")
ALLOWED_LICENSES = {
    "apache-2.0": "Apache-2.0",
    "apache2": "Apache-2.0",
    "mit": "MIT",
    "bsd-2-clause": "BSD-2-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "cc-by-4.0": "CC-BY-4.0",
    "llama3": "Llama-3",
    "llama3.1": "Llama-3.1",
    "llama3.2": "Llama-3.2",
    "llama-3": "Llama-3",
    "llama-3.1": "Llama-3.1",
    "llama-3.2": "Llama-3.2",
    "qwen": "Qwen",
    "gemma": "Gemma",
}
UNSAFE_MARKERS = (
    "remote-access",
    "remote_access",
    "keylogger",
    "exfil",
    "ransomware",
    "scan-lan",
    "scan_network",
    "read-files",
    "personal-files",
    "backdoor",
)
KNOWN = {
    ("ollama", "qwen2.5:3b"): {
        "publisher": "Qwen",
        "license": "Apache-2.0",
        "checksum": None,
    },
    ("ollama", "qwen2.5:1.5b"): {
        "publisher": "Qwen",
        "license": "Apache-2.0",
        "checksum": None,
    },
    ("ollama", "llama3.2:latest"): {
        "publisher": "Meta",
        "license": "Llama-3.2",
        "checksum": None,
    },
    ("ollama", "llama3.2"): {
        "publisher": "Meta",
        "license": "Llama-3.2",
        "checksum": None,
    },
    ("huggingface", "qwen/qwen2.5-3b"): {
        "publisher": "Qwen",
        "license": "Apache-2.0",
        "checksum": None,
    },
}


def model_class_of(source: str) -> str:
    source = (source or "").strip().lower()
    if source not in MODEL_CLASSES:
        raise HTTPException(422, "Unsupported model class")
    return source


def normalize_license(value: str | None) -> str | None:
    raw = (value or "").strip().lower().replace(" ", "-").replace("_", "-")
    raw = raw.replace("license", "").strip("-")
    return ALLOWED_LICENSES.get(raw)


def publisher_of(source: str, model: str) -> str | None:
    known = _known(source, model)
    if known:
        return known["publisher"]
    if source == "huggingface":
        name = model[6:] if model.startswith("hf.co/") else model
        if "/" in name:
            return name.split("/", 1)[0][:80]
        return None
    if source == "ollama":
        return (model.split(":", 1)[0].split("/", 1)[0] or None)
    if source == "openai":
        return "local-runtime"
    return None


def _known(source: str, model: str) -> dict | None:
    for alias in aliases(model):
        row = KNOWN.get((source, alias.lower()))
        if row:
            return row
        row = KNOWN.get((source, alias))
        if row:
            return row
    return None


def _unsafe(model: str, flags: dict | None) -> str | None:
    lowered = (model or "").lower()
    for marker in UNSAFE_MARKERS:
        if marker in lowered:
            return "Safety check failed: model requests forbidden access"
    flags = flags or {}
    if flags.get("remote_access") or flags.get("reads_personal_files"):
        return "Safety check failed: remote access or personal files"
    if flags.get("changes_owner_system") or flags.get("scans_local_network"):
        return "Safety check failed: system change or local-network scan"
    return None


def evaluate(
    source: str,
    model: str,
    license_name: str | None = None,
    checksum: str | None = None,
    flags: dict | None = None,
) -> dict:
    source, model = normalize(source, model)
    known = _known(source, model)
    publisher = publisher_of(source, model)
    declared_checksum = (checksum or "").strip() or None
    source_ok = bool(publisher) and valid_model_id(model)
    if source == "huggingface" and "/" not in model and not model.startswith("hf.co/"):
        source_ok = False
    if declared_checksum and known and known.get("checksum"):
        source_ok = source_ok and declared_checksum.lower() == known["checksum"].lower()
    if known and known.get("checksum") and not declared_checksum:
        source_ok = False
    catalog_license = known["license"] if known else None
    declared_license = normalize_license(license_name) if license_name else None
    if catalog_license and declared_license and declared_license != catalog_license:
        license_ok = False
        license_value = declared_license
    elif catalog_license:
        license_ok = True
        license_value = catalog_license
    elif declared_license:
        license_ok = True
        license_value = declared_license
    else:
        license_ok = False
        license_value = (license_name or "").strip() or None
    safety_detail = _unsafe(model, flags)
    safety_ok = safety_detail is None
    passed = source_ok and license_ok and safety_ok
    if not source_ok:
        detail = "Source check failed"
    elif not license_ok:
        detail = "License check failed"
    elif not safety_ok:
        detail = safety_detail
    else:
        detail = "Source, license, and safety checks passed"
    return {
        "source": source,
        "model": model,
        "model_class": model_class_of(source),
        "publisher": publisher,
        "license": license_value,
        "checksum": declared_checksum,
        "source_ok": source_ok,
        "license_ok": license_ok,
        "safety_ok": safety_ok,
        "passed": passed,
        "detail": detail,
    }


def check_view(row: ComputeModelCheck | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "node_id": row.node_id,
        "source": row.source,
        "model": row.model,
        "model_class": row.model_class,
        "publisher": row.publisher,
        "license": row.license,
        "checksum": row.checksum,
        "source_ok": row.source_ok,
        "license_ok": row.license_ok,
        "safety_ok": row.safety_ok,
        "passed": row.passed,
        "detail": row.detail,
        "checked_at": row.checked_at,
        "silent_download": False,
        "live_model": False,
    }


async def latest_check(session, source: str, model: str, node_id: str | None = None):
    query = select(ComputeModelCheck).where(
        ComputeModelCheck.source == source,
        ComputeModelCheck.model == model,
    )
    if node_id:
        query = query.where(ComputeModelCheck.node_id == str(node_id))
    query = query.order_by(ComputeModelCheck.checked_at.desc())
    return await session.scalar(query)


async def latest_check_for_model(session, model: str, node_id: str | None = None):
    query = select(ComputeModelCheck).order_by(ComputeModelCheck.checked_at.desc())
    if node_id:
        query = query.where(ComputeModelCheck.node_id == str(node_id))
    rows = list(await session.scalars(query))
    for row in rows:
        if same_model(row.model, model):
            return row
    return None


async def owner_decision(session, node_id: str, source: str, model: str):
    return await session.scalar(
        select(ComputeModelClassConsent).where(
            ComputeModelClassConsent.node_id == str(node_id),
            ComputeModelClassConsent.source == source,
            ComputeModelClassConsent.model == model,
        )
    )


async def record_check(session, owner_id: str, node: ComputeNode, result: dict):
    row = ComputeModelCheck(
        id=str(uuid4()),
        owner_id=str(owner_id),
        node_id=str(node.id),
        source=result["source"],
        model=result["model"],
        model_class=result["model_class"],
        publisher=result["publisher"],
        license=result["license"],
        checksum=result["checksum"],
        source_ok=result["source_ok"],
        license_ok=result["license_ok"],
        safety_ok=result["safety_ok"],
        passed=result["passed"],
        detail=result["detail"],
        checked_at=now(),
    )
    session.add(row)
    await session.flush()
    return row


def _pending_load(node, source, model, check, status, detail=None):
    return request_load(
        node,
        source,
        model,
        status=status,
        checks_passed=bool(check and check.passed),
        owner_consented=False,
        check_id=str(check.id) if check else None,
        model_class=model_class_of(source),
        detail=detail,
    )


async def intake(session, owner_id: str, node: ComputeNode, body) -> dict:
    await require_active(session, owner_id)
    flags = {
        "remote_access": bool(getattr(body, "remote_access", False)),
        "reads_personal_files": bool(getattr(body, "reads_personal_files", False)),
        "changes_owner_system": bool(getattr(body, "changes_owner_system", False)),
        "scans_local_network": bool(getattr(body, "scans_local_network", False)),
    }
    result = evaluate(
        body.source,
        body.model,
        getattr(body, "license", None),
        getattr(body, "checksum", None),
        flags,
    )
    check = await record_check(session, owner_id, node, result)
    if not result["passed"]:
        load = _pending_load(
            node, result["source"], result["model"], check, "failed", result["detail"]
        )
        return load
    decision = await owner_decision(session, node.id, result["source"], result["model"])
    if decision and decision.accepted:
        load = request_load(
            node,
            result["source"],
            result["model"],
            status="queued",
            checks_passed=True,
            owner_consented=True,
            check_id=str(check.id),
            model_class=result["model_class"],
        )
        return load
    if decision and not decision.accepted:
        return _pending_load(
            node,
            result["source"],
            result["model"],
            check,
            "failed",
            "Owner refused this model class",
        )
    return _pending_load(
        node,
        result["source"],
        result["model"],
        check,
        "awaiting_consent",
        "Owner consent required for this model class",
    )


def _loads(node) -> list[dict]:
    proof = dict(node.benchmark or {})
    return [dict(row) for row in proof.get("loads") or [] if isinstance(row, dict)]


def _save_loads(node, loads: list[dict]) -> None:
    node.benchmark = {**(node.benchmark or {}), "loads": loads}


async def decide(session, owner_id: str, node: ComputeNode, body) -> dict:
    await require_active(session, owner_id)
    source, model = normalize(body.source, body.model)
    model_class = model_class_of(getattr(body, "model_class", None) or source)
    if model_class != source:
        raise HTTPException(422, "Model class must match the checked source")
    check = await latest_check(session, source, model, node.id)
    if check is None:
        raise HTTPException(409, "Recorded model check required")
    stamp = now()
    row = await owner_decision(session, node.id, source, model)
    if row is None:
        row = ComputeModelClassConsent(
            owner_id=str(owner_id),
            node_id=str(node.id),
            model_class=model_class,
            source=source,
            model=model,
            accepted=bool(body.accepted),
            decided_at=stamp,
        )
        session.add(row)
    else:
        row.accepted = bool(body.accepted)
        row.model_class = model_class
        row.decided_at = stamp
    loads = _loads(node)
    found = None
    for load in loads:
        if load.get("source") == source and same_model(load.get("model"), model):
            found = load
            if not body.accepted:
                load["status"] = "failed"
                load["owner_consented"] = False
                load["detail"] = "Owner refused this model class"
            elif check.passed and load.get("status") in ("awaiting_consent", "failed"):
                load["status"] = "queued"
                load["checks_passed"] = True
                load["owner_consented"] = True
                load["detail"] = None
            elif not check.passed:
                load["status"] = "failed"
                load["owner_consented"] = False
                load["detail"] = check.detail or "Failed check is not the live model"
    if found is None and body.accepted and check.passed:
        found = request_load(
            node,
            source,
            model,
            status="queued",
            checks_passed=True,
            owner_consented=True,
            check_id=str(check.id),
            model_class=model_class,
        )
    else:
        _save_loads(node, loads)
    if (
        body.accepted
        and found is not None
        and found.get("status") == "queued"
        and not await model_download_allowed(session, owner_id)
    ):
        found["detail"] = "Model download consent checkbox required"
        saved = _loads(node)
        for item in saved:
            if item.get("id") == found.get("id"):
                item["detail"] = found["detail"]
        _save_loads(node, saved)
    await session.flush()
    return {
        "accepted": bool(row.accepted),
        "node_id": node.id,
        "source": source,
        "model": model,
        "model_class": model_class,
        "check": check_view(check),
        "load": found,
        "silent_download": False,
        "talks_only_to_ancap": True,
    }


async def list_pending(session, owner_id: str, node: ComputeNode) -> dict:
    await require_active(session, owner_id)
    pending = []
    for load in _loads(node):
        if load.get("status") == "awaiting_consent":
            pending.append(load)
    checks = list(
        await session.scalars(
            select(ComputeModelCheck)
            .where(ComputeModelCheck.node_id == str(node.id))
            .order_by(ComputeModelCheck.checked_at.desc())
        )
    )
    decisions = list(
        await session.scalars(
            select(ComputeModelClassConsent).where(
                ComputeModelClassConsent.node_id == str(node.id)
            )
        )
    )
    return {
        "pending": pending,
        "checks": [check_view(row) for row in checks[:12]],
        "decisions": [
            {
                "source": row.source,
                "model": row.model,
                "model_class": row.model_class,
                "accepted": row.accepted,
                "decided_at": row.decided_at,
            }
            for row in decisions
        ],
        "silent_download": False,
        "owner_can_refuse": True,
    }


def already_local(metrics, model: str) -> bool:
    names = advertised(metrics)
    return any(same_model(model, name) for name in names)


async def require_runnable(session, node: ComputeNode, model: str) -> None:
    check = await latest_check_for_model(session, model, node.id)
    if check is None:
        return
    if not check.passed:
        raise HTTPException(409, "Failed check is not the live model")
    if already_local(node.metrics, model) and check.passed:
        decision = await owner_decision(session, node.id, check.source, check.model)
        if decision and not decision.accepted:
            raise HTTPException(403, "Owner refused this model class")
        return
    decision = await owner_decision(session, node.id, check.source, check.model)
    if not decision or not decision.accepted:
        raise HTTPException(403, "Owner consent required before this node runs a new model")


def claim_allowed(load: dict) -> bool:
    return (
        load.get("status") in ("queued", "running")
        and load.get("checks_passed") is True
        and load.get("owner_consented") is True
    )
