"""Seller-requested local models. Weights stay on the node, never on the API host."""

from __future__ import annotations

import re
from uuid import uuid4

from fastapi import HTTPException

SOURCES = ("huggingface", "ollama", "openai")
MODEL_ID = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}"
    r"(?:/[A-Za-z0-9][A-Za-z0-9._-]{0,80}){0,4}"
    r"(?::[A-Za-z0-9][A-Za-z0-9._+-]{0,40})?$"
)
MAX_LOADS = 8


def valid_model_id(value: str) -> bool:
    return (
        bool(value)
        and len(value) <= 128
        and ".." not in value
        and "//" not in value
        and MODEL_ID.fullmatch(value) is not None
    )


def normalize(source: str, model: str) -> tuple[str, str]:
    source = (source or "").strip().lower()
    model = (model or "").strip()
    if source not in SOURCES or not valid_model_id(model):
        raise HTTPException(422, "Unsupported model source or name")
    if source == "huggingface" and "/" not in model and not model.startswith("hf.co/"):
        raise HTTPException(422, "Hugging Face models use owner/name")
    return source, model


def aliases(model: str) -> set[str]:
    names = {model}
    if model.startswith("hf.co/"):
        names.add(model[6:])
    elif "/" in model:
        names.add("hf.co/" + model)
    return names


def same_model(left: str | None, right: str | None) -> bool:
    return bool(left and right and aliases(left) & aliases(right))


def advertised(metrics) -> set[str]:
    rows = (metrics or {}).get("models") or []
    return {row.get("id") for row in rows if isinstance(row, dict) and row.get("id")}


def canonical(metrics, model: str) -> str:
    for name in advertised(metrics):
        if same_model(model, name):
            return name
    return model


def known(metrics, model: str | None) -> bool:
    return bool(model) and any(same_model(model, name) for name in advertised(metrics))


LOAD_OPEN = ("queued", "running", "awaiting_consent")


def request_load(
    node,
    source: str,
    model: str,
    *,
    status: str = "queued",
    checks_passed: bool = False,
    owner_consented: bool = False,
    check_id: str | None = None,
    model_class: str | None = None,
    detail: str | None = None,
):
    source, model = normalize(source, model)
    if status not in ("queued", "awaiting_consent", "failed"):
        raise HTTPException(422, "Invalid load status")
    proof = dict(node.benchmark or {})
    loads = [row for row in proof.get("loads") or [] if isinstance(row, dict)]
    if any(
        row.get("model") == model and row.get("status") in LOAD_OPEN for row in loads
    ):
        raise HTTPException(409, "Model load already queued")
    if known(node.metrics, model):
        raise HTTPException(409, "Model already available on this node")
    row = {
        "id": str(uuid4()),
        "source": source,
        "model": model,
        "status": status,
        "checks_passed": bool(checks_passed),
        "owner_consented": bool(owner_consented),
        "check_id": check_id,
        "model_class": model_class or source,
        "silent_download": False,
    }
    if detail:
        row["detail"] = detail[:180]
    loads = (loads + [row])[-MAX_LOADS:]
    node.benchmark = {**proof, "loads": loads}
    return loads[-1]


def claim_load(node):
    proof = dict(node.benchmark or {})
    loads = [dict(row) for row in proof.get("loads") or [] if isinstance(row, dict)]
    for wanted in ("queued", "running"):
        for row in loads:
            if row.get("status") != wanted:
                continue
            if row.get("checks_passed") is not True or row.get("owner_consented") is not True:
                continue
            row["status"] = "running"
            if row.get("detail") == "Model download consent checkbox required":
                row["detail"] = None
            node.benchmark = {**proof, "loads": loads}
            return row
    return None


def finish_load(node, load_id, status: str, detail: str | None = None):
    if status not in ("ready", "failed"):
        raise HTTPException(422, "Invalid load status")
    proof = dict(node.benchmark or {})
    loads = [dict(row) for row in proof.get("loads") or [] if isinstance(row, dict)]
    found = None
    for row in loads:
        if row.get("id") == str(load_id) and row.get("status") in ("queued", "running"):
            if status == "ready" and (
                row.get("checks_passed") is not True
                or row.get("owner_consented") is not True
            ):
                raise HTTPException(409, "Failed check is not the live model")
            row["status"] = status
            if detail:
                row["detail"] = detail[:180]
            found = row
            break
    if not found:
        raise HTTPException(404, "Model load not found")
    node.benchmark = {**proof, "loads": loads}
    return found
