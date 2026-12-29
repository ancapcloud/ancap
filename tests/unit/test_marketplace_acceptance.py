"""Independent known answers and deliberate failures for the offline pilot suite."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts import marketplace_acceptance as suite


def answer(*rows):
    return json.dumps({"claims": [
        {"key": key, "value": value, "sources": sources}
        for key, value, sources in rows
    ]}).encode()


def shop(price, change):
    return answer(
        ("change_percent", change, ["shop-new", "shop-old"]),
        ("new_eur", price, ["shop-new"]),
        ("old_eur", 10, ["shop-old"]),
        ("product", "A", ["shop-old", "shop-new"]),
        ("new_date", "2026-01-17", ["shop-new"]),
        ("old_date", "2026-01-10", ["shop-old"]),
    )


def creator(topic):
    return answer(
        ("first_author", "Studio North", ["creator-one"]),
        ("first_date", "2026-02-01", ["creator-one"]),
        ("first_topic", "guide", ["creator-one"]),
        ("second_author", "Studio East", ["creator-two"]),
        ("second_date", "2026-02-04", ["creator-two"]),
        ("second_topic", topic, ["creator-two"]),
    )


def developer(version, status):
    return answer(
        ("endpoint", "GET /reports/export", ["dev-v1", f"dev-{version}"]),
        ("first_version", "v1", ["dev-v1"]),
        ("latest_version", version, [f"dev-{version}"]),
        ("current_status", status, [f"dev-{version}"]),
    )


def web3(extra=False):
    rows = [("release", "2026-03-01: public testnet launched", ["web-release"]),
            ("audit", "2026-03-02: audit report published", ["web-copy", "web-update"])]
    if extra:
        rows.append(("docs", "2026-03-05: user guide updated", ["web-extra"]))
    return answer(*rows)


def alter(raw, change):
    parsed = json.loads(raw)
    change(parsed["claims"])
    return json.dumps(parsed).encode()


class MarketplaceAcceptanceTests(unittest.TestCase):
    def test_browser_reference_cases_match_cli(self):
        path = Path(__file__).resolve().parents[2] / "frontend-app/src/app/ai/models/acceptanceCases.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data, {"suite": suite.SUITE_VERSION, "cases": {
            key: {"prompt": suite.prompt(key),
                  "prompt_sha256": hashlib.sha256(suite.prompt(key).encode()).hexdigest(),
                  "expected": {name: {"value": claim.value, "sources": list(claim.sources)}
                               for name, claim in case.expected.items()}}
            for key, case in suite.CASES.items()
        }})

    def test_independent_answers_pass_each_pair(self):
        for audience, first, second in (
            ("shop", shop(12, 20), shop(9, -10)),
            ("creator", creator("checklist"), creator("webinar")),
            ("developer", developer("v2", "removed"), developer("v3", "available")),
            ("web3", web3(), web3(True)),
        ):
            with self.subTest(audience=audience):
                report = suite.score_pair(audience, first, second)
                self.assertTrue(report["passed"], report)
                self.assertEqual(report["before"]["matched_claims"], report["before"]["expected_claims"])
                self.assertEqual(report["after"]["matched_claims"], report["after"]["expected_claims"])

    def test_repeat_rejects_stale_answers_all_audiences(self):
        for audience, before in (
            ("shop", shop(12, 20)), ("creator", creator("checklist")),
            ("developer", developer("v2", "removed")), ("web3", web3()),
        ):
            with self.subTest(audience=audience):
                result = suite.score_pair(audience, before, before)
                self.assertTrue(result["before"]["passed"])
                self.assertFalse(result["after"]["passed"])
                self.assertFalse(result["passed"])

    def test_wrong_math_and_types_fail_even_with_valid_references(self):
        for wrong in (200, 20.0, True, "20"):
            with self.subTest(wrong=wrong):
                result = suite.score("shop-before", shop(12, wrong))
                self.assertFalse(result["passed"])
                self.assertIn({"code": "wrong_value", "key": "change_percent"}, result["issues"])

    def test_duplicate_event_is_not_a_valid_second_claim(self):
        raw = alter(web3(), lambda rows: rows.append(rows[1].copy()))
        result = suite.score("web3-before", raw)
        self.assertFalse(result["passed"])
        self.assertIn({"code": "duplicate_claim", "key": "audit"}, result["issues"])

    def test_missing_wrong_duplicate_and_fabricated_sources_fail(self):
        for refs in (["shop-old"], ["shop-old", "shop-old"], ["shop-old", "made-up"],
                     [["shop-old"], "shop-new"], "shop-new"):
            with self.subTest(refs=refs):
                raw = alter(shop(12, 20), lambda rows: rows[0].update(sources=refs))
                result = suite.score("shop-before", raw)
                self.assertFalse(result["passed"])
                self.assertIn({"code": "wrong_sources", "key": "change_percent"}, result["issues"])

    def test_extra_and_missing_facts_fail_without_echoing_untrusted_text(self):
        raw = alter(shop(12, 20), lambda rows: rows.append(
            {"key": "private text not to echo", "value": "invented", "sources": ["shop-old"]}))
        report = suite.score("shop-before", raw)
        self.assertFalse(report["passed"])
        self.assertIn({"code": "unexpected_claim"}, report["issues"])
        self.assertNotIn("private text not to echo", json.dumps(report))
        report = suite.score("shop-before", alter(shop(12, 20), lambda rows: rows.pop()))
        self.assertIn({"code": "missing_claim", "key": "old_date"}, report["issues"])

    def test_invalid_json_and_schema_fail_closed(self):
        cases = [
            b'{"claims":[],"claims":[]}', b'{"claims":[{"key":"x","key":"y","value":"x","sources":[]}]}',
            b'{"claims":[NaN]}', b'{"claims":[Infinity]}', b'\xff', b'{}',
            b'{"claims":[],"extra":1}', b'{"claims":{}}',
            b'["claims"]', b'[' * 5000 + b']' * 5000,
            b'\x60\x60\x60json\n{}\n\x60\x60\x60',
        ]
        for raw in cases:
            with self.subTest(raw=raw[:50]):
                self.assertFalse(suite.score("shop-before", raw)["passed"])

    def test_size_limit_and_hashes(self):
        raw = shop(12, 20)
        result = suite.score("shop-before", raw)
        self.assertEqual(result["answer_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(result["prompt_sha256"], hashlib.sha256(suite.prompt("shop-before").encode()).hexdigest())
        self.assertNotEqual(result["prompt_sha256"], suite.score("shop-after", raw)["prompt_sha256"])
        oversize = suite.score("shop-before", b"x" * (suite.MAX_ANSWER_BYTES + 1))
        self.assertEqual(oversize["issues"], [{"code": "answer_too_large"}])
        self.assertIsNone(oversize["answer_sha256"])

    def test_report_compares_full_and_partial_independent_candidates(self):
        independent = {
            "shop-before": shop(12, 20), "shop-after": shop(9, -10),
            "creator-before": creator("checklist"), "creator-after": creator("webinar"),
            "developer-before": developer("v2", "removed"),
            "developer-after": developer("v3", "available"),
            "web3-before": web3(), "web3-after": web3(True),
        }
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "private-first", Path(folder) / "private-second"
            first.mkdir()
            second.mkdir()
            for case, raw in independent.items():
                (first / f"{case}.json").write_bytes(raw)
            (second / "shop-before.json").write_bytes(independent["shop-before"])
            (second / "shop-after.json").write_bytes(independent["shop-before"])
            (second / "creator-before.json").mkdir()  # unreadable as an answer file
            (second / "developer-before.json").write_bytes(b"not-json-private")
            (second / "web3-before.json").write_bytes(b"x" * (suite.MAX_ANSWER_BYTES + 1))
            report = suite.report_candidates([str(first), str(second)])
            self.assertEqual(list(report["prompt_sha256"]), list(independent))
            for case in independent:
                self.assertEqual(report["prompt_sha256"][case], hashlib.sha256(suite.prompt(case).encode()).hexdigest())
            a, b = report["candidates"]
            self.assertTrue(a["passed"])
            self.assertEqual(a["counts"], {"passed": 8, "failed": 0, "missing": 0, "unreadable": 0})
            self.assertEqual(set(a["pairs"].values()), {"passed"})
            self.assertEqual(b["counts"], {"passed": 1, "failed": 3, "missing": 3, "unreadable": 1})
            self.assertEqual(b["pairs"], {"shop": "failed", "creator": "incomplete",
                                        "developer": "incomplete", "web3": "incomplete"})
            self.assertFalse(report["complete"])
            self.assertFalse(report["passed"])
            self.assertIsNone(b["cases"]["creator-before"]["result"])
            self.assertIsNone(b["cases"]["web3-before"]["result"]["answer_sha256"])
            self.assertEqual(b["cases"]["shop-after"]["result"],
                             suite.score("shop-after", independent["shop-before"]))
            serialized = json.dumps(report)
            self.assertNotIn(str(first), serialized)
            self.assertNotIn(str(second), serialized)
            self.assertNotIn("not-json-private", serialized)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["report", str(first)]), 0)
                self.assertEqual(suite.main(["report", str(first), str(second)]), 2)
                (first / "shop-after.json").write_bytes(independent["shop-before"])
                self.assertEqual(suite.main(["report", str(first)]), 1)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as excessive:
                suite.main(["report"] + [str(first)] * 6)
            self.assertEqual(excessive.exception.code, 2)

    def _write_observed_candidate(self, folder, currency="EUR", complete=True):
        path = Path(folder)
        independent = {"shop-before": shop(12, 20), "shop-after": shop(9, -10),
                       "creator-before": creator("checklist"), "creator-after": creator("webinar"),
                       "developer-before": developer("v2", "removed"), "developer-after": developer("v3", "available"),
                       "web3-before": web3(), "web3-after": web3(True)}
        for case, raw in independent.items():
            (path / f"{case}.json").write_bytes(raw)
        template = suite.measurement_template(str(path))
        self.assertEqual(template["format"], suite.MEASUREMENT_VERSION)
        self.assertIsNone(template["currency"])
        self.assertTrue(all(entry["duration_ms"] is None and entry["cost_minor_units"] is None for entry in template["cases"].values()))
        for case, raw in independent.items():
            self.assertEqual(template["cases"][case]["answer_sha256"], hashlib.sha256(raw).hexdigest())
        template["currency"] = currency
        for i, entry in enumerate(template["cases"].values()):
            entry.update(duration_ms=i * 100 + 50, cost_minor_units=i if complete else None)
        (path / "observations.json").write_text(json.dumps(template), encoding="utf-8")
        return template

    def test_observations_explicit_complete_and_currency_separation(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "candidate-one", Path(folder) / "candidate-two"
            a.mkdir(); b.mkdir()
            self._write_observed_candidate(a, "EUR")
            self._write_observed_candidate(b, "ACP")
            ordinary = suite.report_candidates([str(a), str(b)])
            self.assertNotIn("measurements", ordinary["candidates"][0])
            self.assertNotIn("measurement_format", ordinary)
            report = suite.report_with_measurements([str(a), str(b)])
            self.assertTrue(report["passed"])
            self.assertTrue(report["measurements_complete"])
            self.assertEqual(report["measurement_source"], "operator_supplied_unverified")
            for candidate, currency in zip(report["candidates"], ("EUR", "ACP")):
                observed = candidate["measurements"]
                self.assertEqual(observed["currency"], currency)
                self.assertEqual(observed["median_duration_ms"], 400)
                self.assertEqual(observed["total_cost_minor_units"], 28)
                self.assertEqual(observed["known_cost_minor_units"], 28)
                self.assertEqual(observed["costed_cases"], 8)
                self.assertEqual(observed["timed_cases"], 8)
                self.assertEqual(observed["cases"]["shop-before"]["cost_minor_units"], 0)
            self.assertNotIn(folder, json.dumps(report))
            self.assertNotIn("total_cost_minor_units", {key: value for key, value in report.items() if key != "candidates"})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["report", "--measurements", str(a), str(b)]), 0)

    def test_observations_reject_stale_hash_and_exclude_missing_or_oversized_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            observations = self._write_observed_candidate(path)
            observations["cases"]["creator-after"]["prompt_sha256"] = "0" * 64
            (path / "observations.json").write_text(json.dumps(observations), encoding="utf-8")
            (path / "shop-before.json").write_bytes(shop(12, 200))
            (path / "developer-before.json").unlink()
            (path / "web3-after.json").write_bytes(b"x" * (suite.MAX_ANSWER_BYTES + 1))
            report = suite.report_with_measurements([folder]); observed = report["candidates"][0]["measurements"]
            self.assertFalse(report["measurements_complete"])
            self.assertEqual(observed["matched_cases"], 4)
            for case, status in (("shop-before", "mismatch"), ("creator-after", "mismatch"),
                                 ("developer-before", "unbound"), ("web3-after", "unbound")):
                self.assertEqual(observed["cases"][case], {"status": status, "duration_ms": None, "cost_minor_units": None})
            self.assertIsNone(observed["total_cost_minor_units"])
            self.assertIsNone(observed["median_duration_ms"])
            self.assertEqual(observed["known_cost_minor_units"], 1+2+5+6)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["report", "--measurements", folder]), 2)

    def test_observations_partial_timing_without_cost_is_not_zero_cost(self):
        with tempfile.TemporaryDirectory() as folder:
            self._write_observed_candidate(folder, None, complete=False)
            report = suite.report_with_measurements([folder]); observed = report["candidates"][0]["measurements"]
            self.assertTrue(report["passed"])
            self.assertFalse(report["measurements_complete"])
            self.assertEqual(observed["timed_cases"], 8)
            self.assertEqual(observed["median_duration_ms"], 400)
            self.assertEqual(observed["costed_cases"], 0)
            self.assertIsNone(observed["known_cost_minor_units"])
            self.assertIsNone(observed["total_cost_minor_units"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["report", folder]), 0)
                self.assertEqual(suite.main(["report", "--measurements", folder]), 2)

    def test_measured_failed_answer_keeps_its_observed_time_and_cost(self):
        with tempfile.TemporaryDirectory() as folder:
            self._write_observed_candidate(folder)
            path=Path(folder)
            raw=shop(12, 200)
            (path / "shop-before.json").write_bytes(raw)
            observations=json.loads((path / "observations.json").read_text())
            observations["cases"]["shop-before"].update(answer_sha256=hashlib.sha256(raw).hexdigest(), cost_minor_units=25)
            (path / "observations.json").write_text(json.dumps(observations))
            report=suite.report_with_measurements([folder]); observed=report["candidates"][0]["measurements"]
            self.assertFalse(report["passed"])
            self.assertTrue(report["measurements_complete"])
            self.assertEqual(observed["total_cost_minor_units"], 53)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["report", "--measurements", folder]), 1)

    def test_invalid_observations_are_never_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "observations.json"
            valid = self._write_observed_candidate(folder)
            invalid = [b'{"format":"wrong","format":"duplicate"}', b'\xff', b'x' * (suite.MAX_MEASUREMENT_BYTES + 1), b'[' * 5000 + b']' * 5000]
            for field, value in (("duration_ms", True), ("duration_ms", -1), ("duration_ms", 1.5),
                                 ("duration_ms", suite.MAX_DURATION_MS+1), ("cost_minor_units", "0"),
                                 ("cost_minor_units", suite.MAX_COST_MINOR+1), ("cost_minor_units", float("nan")),
                                 ("answer_sha256", "private invalid text")):
                obj=json.loads(json.dumps(valid));obj["cases"]["shop-before"][field]=value
                invalid.append(json.dumps(obj).encode())
            for field,value in (("suite", "wrong"), ("currency", "USD"), ("currency", None), ("cases", {}), ("secret", "private invalid text")):
                obj={**valid,field:value};invalid.append(json.dumps(obj).encode())
            for raw in invalid:
                path.write_bytes(raw)
                report=suite.report_with_measurements([folder]); observed=report["candidates"][0]["measurements"]
                self.assertEqual(observed["file_status"], "invalid")
                self.assertEqual(observed["timed_cases"], 0)
                self.assertIsNone(observed["known_cost_minor_units"])
                self.assertNotIn("private invalid text", json.dumps(report))
            path.unlink()
            self.assertEqual(suite.report_with_measurements([folder])["candidates"][0]["measurements"]["file_status"], "missing")
            path.mkdir()
            self.assertEqual(suite.report_with_measurements([folder])["candidates"][0]["measurements"]["file_status"], "unreadable")

    def test_measurement_template_is_blank_for_missing_files(self):
        with tempfile.TemporaryDirectory() as folder:
            out=io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(suite.main(["measurement-template", folder]), 0)
            template=json.loads(out.getvalue())
            self.assertEqual(set(template["cases"]), set(suite.CASES))
            self.assertTrue(all(entry["answer_sha256"] is None for entry in template["cases"].values()))
            self.assertFalse((Path(folder) / "observations.json").exists())


    def test_cli_pair_and_rejected_file(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "first.json", Path(folder) / "second.json"
            first.write_bytes(shop(12, 20))
            second.write_bytes(shop(9, -10))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(suite.main(["pair", "shop", str(first), str(second)]), 0)
            self.assertTrue(json.loads(out.getvalue())["passed"])
            second.write_bytes(shop(12, 20))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(suite.main(["pair", "shop", str(first), str(second)]), 1)
            second.write_bytes(b"x" * (suite.MAX_ANSWER_BYTES * 2))
            self.assertEqual(len(suite._read_answer(str(second))), suite.MAX_ANSWER_BYTES + 1)
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as missing:
                suite.main(["score", "shop-before", str(second) + ".missing"])
            self.assertEqual(missing.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
