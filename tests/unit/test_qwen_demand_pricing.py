import pytest

from app.services.qwen_price_policy import opt_in_matches, reciprocal_opt_in
from scripts.qwen_demand_pricing import next_price


@pytest.mark.parametrize(
    ("current", "buyers", "expected"),
    [
        (1, 0, 1),
        (1, 4, 1),
        (1, 5, 2),
        (2, 14, 2),
        (2, 15, 3),
        (1, 40, 2),
        (3, 40, 3),
        (3, 0, 2),
        (2, 4, 1),
    ],
)
def test_pilot_price_moves_with_demand(current, buyers, expected):
    assert next_price(current, buyers) == expected


@pytest.mark.parametrize(("current", "buyers"), [(0, 5), (4, 5), (1, -1)])
def test_invalid_input_fails_closed(current, buyers):
    with pytest.raises(ValueError):
        next_price(current, buyers)


def test_opt_in_matches_exact_pair_and_cap_only():
    policy = {"primary": "gpu", "reserve": "cpu", "role": "primary", "cap_acp": 3}
    assert opt_in_matches(policy, "gpu", "cpu", "primary")
    assert not opt_in_matches(policy, "gpu", "cpu", "reserve")
    assert not opt_in_matches(policy, "gpu", "other", "primary")
    assert not opt_in_matches({**policy, "cap_acp": 4}, "gpu", "cpu", "primary")
    assert not opt_in_matches(None, "gpu", "cpu", "primary")


def test_public_badge_requires_reciprocal_opt_ins():
    primary = "00000000-0000-4000-8000-000000000001"
    reserve = "00000000-0000-4000-8000-000000000002"
    common = {"primary": primary, "reserve": reserve, "cap_acp": 3}
    a = {**common, "role": "primary"}
    b = {**common, "role": "reserve"}
    assert reciprocal_opt_in(a, b, primary)
    assert reciprocal_opt_in(b, a, reserve)
    assert not reciprocal_opt_in(a, None, primary)
    assert not reciprocal_opt_in(a, a, primary)
    assert not reciprocal_opt_in(a, {**b, "cap_acp": 4}, primary)
    assert not reciprocal_opt_in({**a, "reserve": "not-a-uuid"}, b, primary)
