"""Coordinator collects one result and reroutes a failed or timed-out node."""

from __future__ import annotations

MAX_ATTEMPTS = 3


def tried_of(row) -> list[str]:
    raw = getattr(row, "tried_nodes", None)
    if raw is None and isinstance(getattr(row, "terms", None), dict):
        raw = row.terms.get("tried_nodes")
    if not isinstance(raw, list):
        return []
    seen = []
    for item in raw:
        key = str(item)
        if key and key not in seen:
            seen.append(key)
    return seen


def remember_failure(row, node_id) -> list[str]:
    tried = tried_of(row)
    key = str(node_id) if node_id else ""
    if key and key not in tried:
        tried.append(key)
    if hasattr(row, "tried_nodes"):
        row.tried_nodes = tried
    if isinstance(getattr(row, "terms", None), dict):
        row.terms = {**row.terms, "tried_nodes": tried}
    return tried


def collect_job_result(job, counts: dict) -> dict:
    """Keep one verified result for the person. Later retries reuse it."""
    if job.status == "verified" and isinstance(job.result, dict):
        return job.result
    job.result = dict(counts)
    return job.result


def job_attempts_left(job) -> bool:
    return int(getattr(job, "attempts", 0) or 0) < MAX_ATTEMPTS
