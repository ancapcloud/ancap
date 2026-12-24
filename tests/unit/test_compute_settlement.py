"""Stage 5 settlement rules: pay only after completed useful work."""

from decimal import Decimal

from app.services.compute_settlement import (
    COMPUTE_FEE_BPS,
    PRESENCE_PAYS_ACP,
    RESERVE_WAIT_PAYS_ACP,
    ROUTE_CHOICE_PAYS_ACP,
    accounting_rate,
    completed_useful_work,
    eur_charge_acp,
)
from app.services.marketplace_quote import QuoteLine, allocate


def test_rate_and_compute_split_stay_fixed():
    view = accounting_rate()
    assert view["label"] == "1 EUR = 100 ACP"
    assert eur_charge_acp("0.01") == Decimal("1.00")
    assert COMPUTE_FEE_BPS == 500
    (share,) = allocate([QuoteLine("owner", "compute", 100)])
    assert share.payout == 95
    assert share.platform_fee == 5
    (market,) = allocate([QuoteLine("seller", "ai", 100)])
    assert market.payout == 90
    assert market.platform_fee == 10


def test_presence_reserve_and_route_choice_do_not_pay():
    assert PRESENCE_PAYS_ACP is False
    assert RESERVE_WAIT_PAYS_ACP is False
    assert ROUTE_CHOICE_PAYS_ACP is False
    assert completed_useful_work("queued") is False
    assert completed_useful_work("running") is False
    assert completed_useful_work("verified") is True
    assert completed_useful_work("paid") is True
