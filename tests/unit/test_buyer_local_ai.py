"""No inference, cloud call, payment or actual network in these tests."""
import io
import json
import unittest
from unittest.mock import patch, call, Mock

from scripts import buyer_local_ai as local

MODEL = "qwen2.5:3b"
PROMPT = "synthetic input"
STATUS = {"cloud": {"disabled": True}}
TAGS = {"models": [{"name": MODEL, "size": 2097152}]}
SHOW = {"model_info": {"general.architecture": "qwen2"}}
ANSWER = {"model": MODEL, "done": True, "done_reason": "stop", "response": "ok"}


class TestBuyerLocalAI(unittest.TestCase):
    def test_only_local_path(self):
        with patch.object(local, "_request", side_effect=[STATUS, TAGS, SHOW, STATUS, ANSWER]) as r:
            self.assertEqual(local.run(MODEL, PROMPT), "ok")
            self.assertEqual(r.call_args_list, [
                call("/api/status"), call("/api/tags"),
                call("/api/show", {"model": MODEL}), call("/api/status"),
                call("/api/generate", {"model": MODEL, "prompt": PROMPT,
                                       "stream": False, "options": {"num_predict": 512}}),
            ])

    def test_no_prompt_on_missing_unsafe_status(self):
        for status in ({}, {"cloud": {}}, {"cloud": {"disabled": False}},
                       {"cloud": {"disabled": "true"}}, {"cloud": None}):
            with self.subTest(status=status), patch.object(local, "_request", return_value=status) as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(MODEL, PROMPT)
                r.assert_called_once_with("/api/status")

    def test_disallowed_model_and_input(self):
        for model in ("qwen:cloud", "qwen-cloud:latest", "http://example.test/a",
                      "a/b:latest", "qwen", "qwen:"):
            with self.subTest(model=model), patch.object(local, "_request") as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(model, PROMPT)
                r.assert_not_called()
        for prompt in ("", " ", "x" * 8001):
            with patch.object(local, "_request") as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(MODEL, prompt)
                r.assert_not_called()

    def test_missing_or_remote_model(self):
        for tags in ({}, {"models": []}, {"models": [{"name": MODEL, "size": 0}]},
                     {"models": [{"name": MODEL, "size": 123, "remote_host": "example.test"}]}):
            with self.subTest(tags=tags), patch.object(local, "_request", side_effect=[STATUS, tags]) as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(MODEL, PROMPT)
                self.assertEqual(r.call_count, 2)
        for show in ({}, {**SHOW, "remote_model": "remote"},
                     {**SHOW, "remote_host": "example.test"}):
            with self.subTest(show=show), patch.object(local, "_request", side_effect=[STATUS, TAGS, show]) as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(MODEL, PROMPT)
                self.assertEqual(r.call_count, 3)

    def test_cloud_status_drift_and_no_retry_on_provider_error(self):
        with patch.object(local, "_request", side_effect=[STATUS, TAGS, SHOW, {"cloud": {"disabled": False}}]) as r:
            with self.assertRaises(local.LocalUnavailable):
                local.run(MODEL, PROMPT)
            self.assertEqual(r.call_count, 4)
        with patch.object(local, "_request", side_effect=[STATUS, TAGS, SHOW, STATUS, local.LocalUnavailable("stop")]) as r:
            with self.assertRaises(local.LocalUnavailable):
                local.run(MODEL, PROMPT)
            self.assertEqual(r.call_count, 5)

    def test_incomplete_or_remote_result_fails_without_retry(self):
        for result in ({**ANSWER, "done": False}, {**ANSWER, "done_reason": "length"},
                       {**ANSWER, "model": "other:latest"}, {**ANSWER, "response": " "},
                       {**ANSWER, "remote_model": "remote"}):
            with self.subTest(result=result), patch.object(local, "_request", side_effect=[STATUS, TAGS, SHOW, STATUS, result]) as r:
                with self.assertRaises(local.LocalUnavailable):
                    local.run(MODEL, PROMPT)
                self.assertEqual(r.call_count, 5)

    def test_literal_loopback_and_redirect_refused(self):
        response = Mock(status=302)
        with patch.object(local.http.client, "HTTPConnection") as ctor:
            conn = ctor.return_value
            conn.getresponse.return_value = response
            with self.assertRaises(local.LocalUnavailable):
                local._request("/api/status")
            ctor.assert_called_once_with("127.0.0.1", 11434, timeout=120)
            conn.request.assert_called_once_with("GET", "/api/status")
            response.read.assert_not_called()
            conn.close.assert_called_once()
        with patch.object(local.http.client, "HTTPConnection") as ctor:
            conn = ctor.return_value
            conn.getresponse.return_value = Mock(status=200, read=Mock(return_value=json.dumps(STATUS).encode()))
            self.assertEqual(local._request("/api/status"), STATUS)
            conn.close.assert_called_once()

    def test_entry_point_prints_only_answer_or_safe_error(self):
        with patch("sys.argv", ["local", "--model", MODEL]), patch("sys.stdin", io.StringIO(PROMPT)), patch("sys.stdout", new_callable=io.StringIO) as out, patch.object(local, "run", return_value="ok") as run:
            self.assertEqual(local.main(), 0)
            self.assertEqual(out.getvalue(), "ok\n")
            run.assert_called_once_with(MODEL, PROMPT)
        with patch("sys.argv", ["local", "--model", MODEL]), patch("sys.stdin", io.StringIO(PROMPT)), patch("sys.stdout", new_callable=io.StringIO) as out, patch("sys.stderr", new_callable=io.StringIO) as err, patch.object(local, "run", side_effect=local.LocalUnavailable("stopped")):
            self.assertEqual(local.main(), 1)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(err.getvalue(), "stopped\n")


if __name__ == "__main__":
    unittest.main()
