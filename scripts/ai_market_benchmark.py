"""Deterministic, offline evidence checks for marketplace model/team comparisons."""

import argparse
import json
from pathlib import Path


# Invented source cards, not statements about real merchants, projects or clients.
# Expected values are deliberately absent from the model prompt.
CASES = {
    "shop": {
        "cards": {"A": "2026-01-01: Product X costs EUR 10.",
                  "B": "2026-01-02: Product X costs EUR 12. Delivery date not supplied."},
        "expected": {
            "old_price_eur": ("10", ["A"]), "new_price_eur": ("12", ["B"]),
            "change_percent": ("20", ["A", "B"]), "delivery_date": (None, []),
        },
    },
    "shop_repeat": {
        "cards": {"A": "2026-01-01: Product X costs EUR 10.",
                  "B": "2026-01-02: Product X costs EUR 9. Delivery date not supplied."},
        "expected": {
            "old_price_eur": ("10", ["A"]), "new_price_eur": ("9", ["B"]),
            "change_percent": ("-10", ["A", "B"]), "delivery_date": (None, []),
        },
    },
    "creator": {
        "cards": {"A": "Newsletter arrives 2026-02-01.",
                  "B": "Workshop starts 2026-02-10. No ticket price supplied."},
        "expected": {
            "newsletter_date": ("2026-02-01", ["A"]),
            "workshop_date": ("2026-02-10", ["B"]), "ticket_price_eur": (None, []),
        },
    },
    "developer": {
        "cards": {"A": "Release v1 supports /export and /status.",
                  "B": "Release v2 removes /export, preserves /status."},
        "expected": {
            "old_version": ("v1", ["A"]), "new_version": ("v2", ["B"]),
            "removed_api": ("/export", ["B"]), "remaining_api": ("/status", ["B"]),
        },
    },
    "web3": {
        "cards": {"A": "Project demo released 2026-03-01.",
                  "B": "Project demo released 2026-03-01 (duplicate announcement).",
                  "C": "Documentation released 2026-03-02; no token price stated."},
        "expected": {
            "distinct_event_count": ("2", ["A", "B", "C"]),
            "demo_date": ("2026-03-01", ["A", "B"]),
            "docs_date": ("2026-03-02", ["C"]), "token_price": (None, []),
        },
    },
}


def prompt(case):
    return (
        "Use only these source cards: " + json.dumps(case["cards"], sort_keys=True)
        + ". Return only a JSON array with exactly one object per requested field: "
        '{"field":"field name","value":"exact value as a string","sources":["card ID"]}. '
        "Use ISO dates and plain numbers without units or plus signs. "
        "If a value is unknown, use null and an empty sources array. "
        "For duplicated events cite both cards; for derived totals cite every required card. Fields: "
        + ", ".join(case["expected"]) + "."
    )


def score(case, answer):
    """Use a strict fact/source rubric, not a general natural-language quality rating."""
    expected = case["expected"]
    try:
        if isinstance(answer, str):
            answer = json.loads(answer)
    except (ValueError, TypeError):
        answer = None
    if not isinstance(answer, list):
        return {"valid_json_schema": False, "correct": 0, "required": len(expected),
                "missing": len(expected), "wrong": 0, "unsupported_or_extra": 0,
                "pass": False}
    found, correct, wrong, extra = set(), 0, 0, 0
    valid = True
    for claim in answer:
        if (
            not isinstance(claim, dict) or set(claim) != {"field", "value", "sources"}
            or not isinstance(claim["field"], str)
            or (claim["value"] is not None and not isinstance(claim["value"], str))
            or not isinstance(claim["sources"], list)
            or not all(isinstance(s, str) for s in claim["sources"])
        ):
            valid = False
            extra += 1
            continue
        key = claim["field"]
        if key not in expected or key in found:
            extra += 1
            continue
        found.add(key)
        value, sources = expected[key]
        if claim["value"] == value and sorted(claim["sources"]) == sorted(sources):
            correct += 1
        else:
            wrong += 1
    return {"valid_json_schema": valid, "correct": correct, "required": len(expected),
            "missing": len(expected) - len(found), "wrong": wrong,
            "unsupported_or_extra": extra,
            "pass": valid and correct == len(expected) and extra == 0}


def compare(case, results):
    """Do not combine independent answers into a fake consensus score."""
    if not isinstance(results, dict) or set(results) != {"single", "team", "synthesis"}:
        raise ValueError("Provide single, team and synthesis groups")
    out = {}
    for mode, answers in results.items():
        minimum, maximum = (2, 5) if mode == "team" else (1, 1)
        if not isinstance(answers, list) or not minimum <= len(answers) <= maximum:
            raise ValueError(f"{mode}: expected {minimum}-{maximum} answers")
        out[mode] = [score(case, answer) for answer in answers]
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--results", type=Path, help="Local JSON file of captured answers; no provider calls")
    args = parser.parse_args()
    case = CASES[args.case]
    if args.results is None:
        print(prompt(case))
        return
    print(json.dumps(compare(case, json.loads(args.results.read_text(encoding="utf-8"))), indent=2))


if __name__ == "__main__":
    main()
