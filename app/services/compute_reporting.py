"""Exact public totals. Never count estimates, child invoices or active leases."""
from decimal import Decimal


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
