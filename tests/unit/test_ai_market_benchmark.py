import pytest
from scripts.ai_market_benchmark import CASES, compare, prompt, score


def correct(case):
    return [
        {"field": field, "value": value, "sources": sources}
        for field, (value, sources) in case["expected"].items()
    ]


@pytest.mark.parametrize("name", sorted(CASES))
def test_reference_answers_and_no_prompt_key(name):
    case = CASES[name]
    values = correct(case)
    assert score(case, values)["pass"]
    assert '"expected"' not in prompt(case)
    assert score(case, values[:-1])["missing"] == 1


def test_hallucinated_delivery_and_old_version_fail():
    case = CASES["shop_repeat"]
    answer = correct(case)
    answer[-1] = {"field": "delivery_date", "value": "tomorrow", "sources": ["B"]}
    report = score(case, answer)
    assert not report["pass"] and report["wrong"] == 1
    assert not score(case, correct(CASES["shop"]))["pass"]


def test_wrong_attribution_and_duplicate_claims_fail():
    case = CASES["web3"]
    answer = correct(case)
    answer[0] = {**answer[0], "sources": ["A", "B"]}
    report = score(case, answer + [answer[0]])
    assert not report["pass"]
    assert report["wrong"] == report["unsupported_or_extra"] == 1


def test_team_cannot_hide_missing_fact_and_synthesis_can_be_scored():
    case = CASES["shop"]
    answer = correct(case)
    result = compare(case, {"single": [answer[:-1]],
                            "team": [answer[:-1], answer[-1:]],
                            "synthesis": [answer]})
    assert not result["single"][0]["pass"]
    assert not any(row["pass"] for row in result["team"])
    assert result["synthesis"][0]["pass"]
    assert not score(case, "not json")["valid_json_schema"]
    with pytest.raises(ValueError):
        compare(case, {"single": [answer], "team": [answer], "synthesis": [answer]})
