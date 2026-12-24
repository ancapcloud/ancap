"""ACP settlement after completed useful work. Presence and reserve wait pay nothing."""

from decimal import Decimal

from app.config import get_settings
from app.services.eur_pricing import eur_to_acp
from app.services.marketplace_quote import BASE_BPS

PRESENCE_PAYS_ACP = False
RESERVE_WAIT_PAYS_ACP = False
ROUTE_CHOICE_PAYS_ACP = False
COMPUTE_FEE_BPS = BASE_BPS["compute"]
MARKETPLACE_AI_FEE_BPS = BASE_BPS["ai"]


def accounting_rate() -> dict:
    rate = get_settings().acp_per_eur
    return {
        "eur_to_acp": str(rate),
        "label": f"1 EUR = {int(rate)} ACP",
        "presence_pays_acp": PRESENCE_PAYS_ACP,
        "reserve_wait_pays_acp": RESERVE_WAIT_PAYS_ACP,
        "route_choice_pays_acp": ROUTE_CHOICE_PAYS_ACP,
        "compute_owner_share": "95%",
        "compute_fee_share": "5%",
        "marketplace_seller_paid_after_answer": True,
    }


def eur_charge_acp(price_eur) -> Decimal:
    return eur_to_acp(price_eur)


def completed_useful_work(status: str | None) -> bool:
    return status in {"verified", "paid", "submitted", "review"}
