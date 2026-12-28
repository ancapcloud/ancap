"""Offline, deterministic acceptance samples for ANCAP's four pilot audiences.

Only synthetic inputs. This module never calls a model, network, database,
wallet, or marketplace. Scores measure the requested structured facts, not
general usefulness, real source authenticity, or paid customer demand.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import stat
import re
from statistics import median
from dataclasses import dataclass
from pathlib import Path

SUITE_VERSION = "marketplace-acceptance-v1"
MAX_ANSWER_BYTES = 32768
MEASUREMENT_VERSION = "marketplace-observations-v1"
MAX_MEASUREMENT_BYTES = 16384
MAX_DURATION_MS = 86_400_000
MAX_COST_MINOR = 10**12


@dataclass(frozen=True)
class Claim:
    value: str | int
    sources: tuple[str, ...]


@dataclass(frozen=True)
class Case:
    sources: tuple[tuple[str, str], ...]
    task: str
    expected: dict[str, Claim]


def _shop(new_price: int) -> Case:
    return Case(
        (("shop-old", "2026-01-10: product A, EUR 10."),
         ("shop-new", f"2026-01-17: product A, EUR {new_price}.")),
        "Compare product A. Return product (string), old_date and new_date (ISO date strings), old_eur and new_eur (integer EUR), and change_percent (signed integer percent relative to the old price). Cite each date and price to its snapshot, and product and percentage to both snapshots.",
        {"product": Claim("A", ("shop-old", "shop-new")),
         "old_date": Claim("2026-01-10", ("shop-old",)),
         "new_date": Claim("2026-01-17", ("shop-new",)),
         "old_eur": Claim(10, ("shop-old",)),
         "new_eur": Claim(new_price, ("shop-new",)),
         "change_percent": Claim(10 * (new_price - 10), ("shop-old", "shop-new"))},
    )


def _creator(second_topic: str) -> Case:
    # Each synthetic announcement has an explicit topic for the factual part
    # of a draft; editorial quality is a separate, human-reviewed criterion.
    return Case(
        (("creator-one", "2026-02-01: Studio North announces a new guide."),
         ("creator-two", f"2026-02-04: Studio East announces a new {second_topic}.")),
        "Prepare the factual skeleton of two unpublished announcement drafts. Return first_author, first_date, first_topic, second_author, second_date, second_topic as strings, with ISO dates and topic as the single noun after 'new'. Cite each announcement separately.",
        {"first_author": Claim("Studio North", ("creator-one",)),
         "first_date": Claim("2026-02-01", ("creator-one",)),
         "first_topic": Claim("guide", ("creator-one",)),
         "second_author": Claim("Studio East", ("creator-two",)),
         "second_date": Claim("2026-02-04", ("creator-two",)),
         "second_topic": Claim(second_topic, ("creator-two",))},
    )


def _developer(restored: bool) -> Case:
    sources = (("dev-v1", "Release v1: GET /reports/export is available."),
               ("dev-v2", "Release v2: GET /reports/export is removed."))
    if restored:
        sources += (("dev-v3", "Release v3: GET /reports/export is restored."),)
    latest = "v3" if restored else "v2"
    return Case(
        sources,
        "Summarize the API change. Return endpoint (method and path string), first_version and latest_version (version strings), current_status (string available or removed). Cite the original version for first_version, last version for latest_version and current_status, and original and latest versions for endpoint.",
        {"endpoint": Claim("GET /reports/export", ("dev-v1", f"dev-{latest}")),
         "first_version": Claim("v1", ("dev-v1",)),
         "latest_version": Claim(latest, (f"dev-{latest}",)),
         "current_status": Claim("available" if restored else "removed", (f"dev-{latest}",))},
    )


def _web3(extra: bool) -> Case:
    sources = (("web-release", "2026-03-01: event release: public testnet launched."),
               ("web-update", "2026-03-02: event audit: audit report published."),
               ("web-copy", "2026-03-02: event audit: audit report published."))
    expected = {"release": Claim("2026-03-01: public testnet launched", ("web-release",)),
                "audit": Claim("2026-03-02: audit report published", ("web-update", "web-copy"))}
    if extra:
        sources += (("web-extra", "2026-03-05: event docs: user guide updated."),)
        expected["docs"] = Claim("2026-03-05: user guide updated", ("web-extra",))
    return Case(
        sources,
        "Return exactly one claim per distinct event ID, using the event ID as the claim key. Its value is the ISO date, colon and space, then the event description without the final period. Include all source IDs covering that event, even duplicate reports. Do not invent events.",
        expected,
    )


CASES = {
    "shop-before": _shop(12), "shop-after": _shop(9),
    "creator-before": _creator("checklist"), "creator-after": _creator("webinar"),
    "developer-before": _developer(False), "developer-after": _developer(True),
    "web3-before": _web3(False), "web3-after": _web3(True),
}
AUDIENCES = ("shop", "creator", "developer", "web3")


def prompt(case_id: str) -> str:
    case = CASES[case_id]
    sources = "\n".join(f"[{key}] {value}" for key, value in case.sources)
    return (
        "Synthetic offline acceptance task. Use only these source records. "
        "Return only a JSON object with one field claims, an array of objects "
        'with exactly key, value, sources. Example shape: {"claims":'
        '[{"key":"example","value":"example","sources":["source-id"]}]}. '
        "Use the requested keys and value types, exact capitalization and source IDs. "
        "No Markdown, extra fields, duplicate claim keys, external actions or speculation.\n"
        f"{case.task}\n\nSources:\n{sources}\n"
    )


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("non-JSON constant")


def score(case_id: str, raw: bytes) -> dict:
    """Return bounded diagnostics without copying untrusted answer text."""
    case = CASES[case_id]
    issues: list[dict] = []
    matched = 0

    def result():
        return {
            "suite": SUITE_VERSION,
            "case": case_id,
            "prompt_sha256": hashlib.sha256(prompt(case_id).encode()).hexdigest(),
            "answer_sha256": hashlib.sha256(raw).hexdigest() if len(raw) <= MAX_ANSWER_BYTES else None,
            "expected_claims": len(case.expected),
            "matched_claims": matched,
            "passed": not issues and matched == len(case.expected),
            "issues": issues,
        }

    if len(raw) > MAX_ANSWER_BYTES:
        issues.append({"code": "answer_too_large"})
        return result()
    try:
        answer = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        issues.append({"code": "invalid_json"})
        return result()
    if type(answer) is not dict or set(answer) != {"claims"} or type(answer["claims"]) is not list:
        issues.append({"code": "invalid_schema"})
        return result()

    if len(answer["claims"]) > len(case.expected) + 1:
        issues.append({"code": "too_many_claims"})
        return result()

    seen = set()
    for item in answer["claims"]:
        if type(item) is not dict or set(item) != {"key", "value", "sources"} or type(item["key"]) is not str:
            issues.append({"code": "invalid_claim"})
            continue
        key = item["key"]
        if key not in case.expected:
            issues.append({"code": "unexpected_claim"})
            continue
        if key in seen:
            issues.append({"code": "duplicate_claim", "key": key})
            continue
        seen.add(key)
        expected = case.expected[key]
        value_ok = type(item["value"]) is type(expected.value) and item["value"] == expected.value
        refs = item["sources"]
        sources_ok = (type(refs) is list and all(type(ref) is str for ref in refs)
                      and len(refs) == len(expected.sources) and set(refs) == set(expected.sources))
        if not value_ok:
            issues.append({"code": "wrong_value", "key": key})
        if not sources_ok:
            issues.append({"code": "wrong_sources", "key": key})
        if value_ok and sources_ok:
            matched += 1
    for key in sorted(case.expected.keys() - seen):
        issues.append({"code": "missing_claim", "key": key})
    return result()


def score_pair(audience: str, before: bytes, after: bytes) -> dict:
    first, repeat = score(f"{audience}-before", before), score(f"{audience}-after", after)
    return {"suite": SUITE_VERSION, "audience": audience,
            "passed": first["passed"] and repeat["passed"], "before": first, "after": repeat}


def _read_answer(path: str) -> bytes:
    # Read at most one byte beyond the limit; never load a huge answer.
    with Path(path).open("rb") as file:
        return file.read(MAX_ANSWER_BYTES + 1)



def report_candidates(directories: list[str]) -> dict:
    """Compare separately supplied answers, using the same fixed suite.

    Candidate numbers follow argument order; paths and answer text are never
    included. Missing/unreadable files are not tested answers. A partial set
    cannot be compared as if it were a completed suite.
    """
    if not 1 <= len(directories) <= 5:
        raise ValueError("provide one to five candidate directories")
    candidates = []
    for index, directory in enumerate(directories, 1):
        cases = {}
        for case_id in CASES:
            path = Path(directory) / f"{case_id}.json"
            try:
                if not stat.S_ISREG(path.stat().st_mode):
                    cases[case_id] = {"status": "unreadable", "result": None}
                    continue
                raw = _read_answer(str(path))
            except FileNotFoundError:
                cases[case_id] = {"status": "missing", "result": None}
            except OSError:
                cases[case_id] = {"status": "unreadable", "result": None}
            else:
                result = score(case_id, raw)
                cases[case_id] = {
                    "status": "passed" if result["passed"] else "failed",
                    "result": result,
                }
        counts = {status: sum(case["status"] == status for case in cases.values())
                  for status in ("passed", "failed", "missing", "unreadable")}
        pairs = {}
        for audience in AUDIENCES:
            statuses = (cases[f"{audience}-before"]["status"],
                        cases[f"{audience}-after"]["status"])
            pairs[audience] = ("incomplete" if any(status in ("missing", "unreadable") for status in statuses)
                               else "passed" if statuses == ("passed", "passed") else "failed")
        complete = counts["missing"] == counts["unreadable"] == 0
        candidates.append({"candidate": index, "complete": complete,
                           "passed": complete and counts["failed"] == 0,
                           "counts": counts, "pairs": pairs, "cases": cases})
    return {"suite": SUITE_VERSION, "case_ids": list(CASES),
            "prompt_sha256": {case: hashlib.sha256(prompt(case).encode()).hexdigest() for case in CASES},
            "complete": all(candidate["complete"] for candidate in candidates),
            "passed": all(candidate["passed"] for candidate in candidates),
            "candidates": candidates}



def measurement_template(directory: str) -> dict:
    """Prepare blank observations bound to explicitly supplied answer files."""
    report = report_candidates([directory])
    cases = report["candidates"][0]["cases"]
    return {"format": MEASUREMENT_VERSION, "suite": SUITE_VERSION, "currency": None,
            "cases": {case_id: {"prompt_sha256": report["prompt_sha256"][case_id],
                               "answer_sha256": (cases[case_id]["result"] or {}).get("answer_sha256"),
                               "duration_ms": None, "cost_minor_units": None}
                      for case_id in CASES}}


def _hash_or_none(value):
    return value is None or (type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None)


def _bounded_integer_or_none(value, maximum):
    return value is None or (type(value) is int and 0 <= value <= maximum)


def _read_measurements(directory: str) -> tuple[str, dict | None]:
    # Only this fixed file is read, and only on explicit --measurements.
    path = Path(directory) / "observations.json"
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            return "unreadable", None
        with path.open("rb") as file:
            raw = file.read(MAX_MEASUREMENT_BYTES + 1)
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "unreadable", None
    if len(raw) > MAX_MEASUREMENT_BYTES:
        return "invalid", None
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError):
        return "invalid", None
    if (type(data) is not dict or set(data) != {"format", "suite", "currency", "cases"}
            or data["format"] != MEASUREMENT_VERSION or data["suite"] != SUITE_VERSION
            or data["currency"] not in (None, "EUR", "ACP") or type(data["cases"]) is not dict
            or set(data["cases"]) != set(CASES)):
        return "invalid", None
    for item in data["cases"].values():
        if (type(item) is not dict or set(item) != {"prompt_sha256", "answer_sha256", "duration_ms", "cost_minor_units"}
                or not _hash_or_none(item["prompt_sha256"]) or not _hash_or_none(item["answer_sha256"])
                or not _bounded_integer_or_none(item["duration_ms"], MAX_DURATION_MS)
                or not _bounded_integer_or_none(item["cost_minor_units"], MAX_COST_MINOR)
                or (data["currency"] is None and item["cost_minor_units"] is not None)):
            return "invalid", None
    return "read", data


def report_with_measurements(directories: list[str]) -> dict:
    """Join candidate answers with user-recorded cost/time, not verified billing.

    A stale hash or unavailable full answer never contributes a measurement.
    Missing values are not zero, and separate currencies are not converted.
    Even a complete report does not verify how an answer was obtained.
    """
    report = report_candidates(directories)
    report["measurement_format"] = MEASUREMENT_VERSION
    report["measurement_source"] = "operator_supplied_unverified"
    for directory, candidate in zip(directories, report["candidates"]):
        status, data = _read_measurements(directory)
        measurements = {}
        durations = []
        costs = []
        for case_id, case in candidate["cases"].items():
            item = data["cases"][case_id] if data is not None else None
            answer_result = case["result"] or {}
            answer_hash = answer_result.get("answer_sha256")
            duration = cost = None
            if item is None:
                case_status = "missing"
            elif (not answer_hash or item["answer_sha256"] is None or item["prompt_sha256"] is None):
                case_status = "unbound"
            elif (item["answer_sha256"] != answer_hash or
                  item["prompt_sha256"] != report["prompt_sha256"][case_id]):
                case_status = "mismatch"
            else:
                case_status = "matched"
                duration, cost = item["duration_ms"], item["cost_minor_units"]
                if duration is not None:
                    durations.append(duration)
                if cost is not None:
                    costs.append(cost)
            measurements[case_id] = {"status": case_status, "duration_ms": duration, "cost_minor_units": cost}
        complete = len(durations) == len(costs) == len(CASES)
        candidate["measurements"] = {"file_status": status, "complete": complete,
            "currency": data["currency"] if data is not None else None,
            "matched_cases": sum(item["status"] == "matched" for item in measurements.values()),
            "timed_cases": len(durations), "costed_cases": len(costs),
            "median_duration_ms": median(durations) if len(durations) == len(CASES) else None,
            "total_cost_minor_units": sum(costs) if len(costs) == len(CASES) else None,
            "known_cost_minor_units": sum(costs) if costs else None,
            "cases": measurements}
    report["measurements_complete"] = all(candidate["measurements"]["complete"] for candidate in report["candidates"])
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list")
    task = sub.add_parser("prompt")
    task.add_argument("case", choices=CASES)
    single = sub.add_parser("score")
    single.add_argument("case", choices=CASES)
    single.add_argument("answer")
    pair = sub.add_parser("pair")
    pair.add_argument("audience", choices=AUDIENCES)
    pair.add_argument("before")
    pair.add_argument("after")
    report = sub.add_parser("report", help="compare local candidate answer directories (1–5)")
    report.add_argument("directories", nargs="+")
    report.add_argument("--measurements", action="store_true", help="read local observations.json and bind measurements to answer hashes")
    template = sub.add_parser("measurement-template", help="print a blank observations.json bound to current local answer hashes")
    template.add_argument("directory")
    args = parser.parse_args(argv)
    if args.command == "list":
        print("\n".join(CASES))
        return 0
    if args.command == "prompt":
        print(prompt(args.case), end="")
        return 0
    if args.command == "measurement-template":
        print(json.dumps(measurement_template(args.directory), indent=2))
        return 0
    if args.command == "report":
        if len(args.directories) > 5:
            parser.error("report accepts at most five candidate directories")
        result = (report_with_measurements(args.directories) if args.measurements
                  else report_candidates(args.directories))
        print(json.dumps(result, indent=2))
        return 2 if not result["complete"] or (args.measurements and not result["measurements_complete"]) else 0 if result["passed"] else 1
    try:
        result = (score(args.case, _read_answer(args.answer)) if args.command == "score"
                  else score_pair(args.audience, _read_answer(args.before), _read_answer(args.after)))
    except OSError:
        parser.exit(2, "Could not read the specified answer file.\n")
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
