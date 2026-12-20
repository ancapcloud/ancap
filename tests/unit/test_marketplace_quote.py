import pytest

from app.services.marketplace_quote import QuoteLine, allocate


def test_example_in_acp_cents():
    rows = allocate(
        [
            QuoteLine("author", "workflow", 20000),
            QuoteLine("model", "ai", 50000, 200),
            QuoteLine("node", "compute", 30000),
        ]
    )
    assert sum(r.charge for r in rows) == 99500
    assert sum(r.platform_fee for r in rows) == 8500
    assert [r.payout for r in rows] == [17000, 45500, 28500]


def test_rounding_conserves_balance_and_favors_buyer():
    for amount in range(1, 2001):
        (base,) = allocate([QuoteLine("a", "ai", amount)])
        (row,) = allocate([QuoteLine("a", "ai", amount, 500)])
        assert row.platform_fee + row.payout == row.charge
        assert (amount - row.charge) - (row.payout - base.payout) in (0, 1)


@pytest.mark.parametrize(
    "lines",
    [
        [],
        [QuoteLine("a", "ai", 100)] * 2,
        [QuoteLine("a", "compute", 100, 1)],
        [QuoteLine("a", "ai", -1)],
        [QuoteLine("a", "other", 100)],
        [QuoteLine("a", "ai", 0.1)],
        [QuoteLine("a", "ai", 100, -1)],
    ],
)
def test_bad_quotes(lines):
    with pytest.raises(ValueError):
        allocate(lines)
