"""The offline probe compares the actual worker paths without provider jobs."""
import contextlib
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts import compute_shard_probe as probe


class ShardProbeTests(unittest.TestCase):
    def test_tiny_actual_full_split_match(self):
        old_runs, old_cache = probe.runtime.RUNS, probe.runtime.QWEN_CACHE
        for split in (1, 2, 3):
            result = probe.compare_layouts("ancap-tiny", None, split, 4)
            self.assertEqual(result["status"], "match")
            self.assertTrue(result["synthetic"])
            self.assertTrue(result["same_host_only"])
            self.assertEqual(result["full"]["trace_sha256"], result["split"]["trace_sha256"])
            self.assertGreater(result["split"]["relayed_activation_bytes"], 0)
            self.assertEqual(result["full"]["relayed_activation_bytes"], 0)
        self.assertIs(probe.runtime.RUNS, old_runs)
        self.assertIs(probe.runtime.QWEN_CACHE, old_cache)

    def test_terminal_mismatch_and_failed_reply_never_report_match(self):
        actual = probe.runtime.run_job

        def changed(job):
            result = actual(job)
            if job["layer_start"] == 2 and job["layer_end"] == 4:
                result["text"] += "!"
            return result

        with patch.object(probe.runtime, "run_job", changed):
            result = probe.compare_layouts("ancap-tiny", None, 2, 4)
            self.assertEqual(result["status"], "mismatch")
            self.assertEqual(result["first_mismatch_step"], 0)
        old_runs, old_cache = probe.runtime.RUNS, probe.runtime.QWEN_CACHE
        stores = []

        def failed(job):
            stores.append((probe.runtime.RUNS, probe.runtime.QWEN_CACHE))
            if job["layer_start"] == 2:
                raise ValueError("simulated failure")
            return actual(job)

        with patch.object(probe.runtime, "run_job", failed):
            with self.assertRaises(ValueError):
                probe.compare_layouts("ancap-tiny", None, 2, 4)
        self.assertTrue(all(not runs and not cache for runs, cache in stores))
        self.assertIs(probe.runtime.RUNS, old_runs)
        self.assertIs(probe.runtime.QWEN_CACHE, old_cache)

    def test_missing_trained_model_and_explicit_opt_in(self):
        with patch.object(probe.runtime, "manifest_gguf", return_value=None), \
                patch.object(probe.runtime, "run_job") as call, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(probe.main(["--model", "qwen2.5:3b", "--allow-trained"]), 2)
            self.assertEqual(json.loads(out.getvalue())["status"], "failed")
            call.assert_not_called()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            probe.main(["--model", "qwen2.5:3b"])
        self.assertEqual(exc.exception.code, 2)

    def test_preflight_refuses_insufficient_measured_memory_before_hash(self):
        blob = SimpleNamespace(stat=lambda: SimpleNamespace(st_size=1024**3))
        psutil = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(available=1024**3))
        with patch.dict("sys.modules", {"psutil": psutil}), \
                patch.object(probe.runtime, "manifest_gguf", return_value=(blob, "digest")), \
                patch.object(probe.runtime, "numpy_ready", return_value=True), \
                patch.object(probe.runtime, "verified_blob") as verify:
            with self.assertRaisesRegex(probe.PreflightError, "insufficient measured RAM"):
                probe._trained_preflight("qwen2.5:3b")
            verify.assert_not_called()

    def test_cli_mismatch_and_changed_model_identity_exit_nonzero(self):
        with patch.object(probe, "compare_layouts", return_value={"status": "mismatch"}), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(probe.main([]), 1)
            self.assertEqual(json.loads(out.getvalue())["status"], "mismatch")
        with patch.object(probe, "_trained_preflight", return_value=("digest", ("before",))), \
                patch.object(probe, "compare_layouts", return_value={"status": "match"}), \
                patch.object(probe.runtime, "verified_blob", return_value=(None, ("after",))), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(probe.main(["--model", "qwen2.5:3b", "--allow-trained"]), 2)
            self.assertEqual(json.loads(out.getvalue())["status"], "failed")

    def test_reject_invalid_bounds(self):
        for split, limit in ((0, 4), (4, 4), (True, 4), (2, 0), (2, 9), (2, True)):
            with self.assertRaises(ValueError):
                probe.compare_layouts("ancap-tiny", None, split, limit)


if __name__ == "__main__":
    unittest.main()
