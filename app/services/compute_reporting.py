"""Exact public totals. Never count estimates, child invoices or active leases."""
from collections import deque
from decimal import Decimal
from threading import Lock
from time import monotonic


def totals(paid, customers, net, fees, refunded, failed):
    terminal = paid + refunded + failed
    return {
        "paid": paid,
        "customers": customers,
        "provider_acp": format(Decimal(net or 0).scaleb(-2), ".2f"),
        "fees_acp": format(Decimal(fees or 0).scaleb(-2), ".2f"),
        "refunded": refunded,
        "failed": failed,
        "paid_pct": round(100 * paid / terminal, 2) if terminal else None,
    }


def grant_totals(budget, funded, paid):
    return {key: format(Decimal(value or 0), "f") for key, value in (
        ("budget_acp", budget), ("funded_acp", funded), ("paid_acp", paid),
    )}



# Per-process operational samples only. No prompts, owners, model ids or tokens.
_recent = deque(maxlen=256)
_lock = Lock()


def record_run(steps, seconds, first):
    if steps > 0 and seconds > 0 and first is not None:
        with _lock:
            _recent.append((monotonic(), steps, seconds, first))


def recent_runs():
    cutoff = monotonic() - 300
    with _lock:
        rows = [row for row in _recent if row[0] >= cutoff]
    return {
        "runs": len(rows),
        "steps_per_second": round(sum(r[1] for r in rows) / sum(r[2] for r in rows), 3) if rows else None,
        "mean_first_step_ms": round(1000 * sum(r[3] for r in rows) / len(rows)) if rows else None,
    }
