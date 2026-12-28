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
