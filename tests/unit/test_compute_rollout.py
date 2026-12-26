import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from pydantic import ValidationError

from app.schemas.compute_chat import ChatCompletionRequest
from app.services import compute_model_pool as pool, pc_provider
from app.services.compute_reporting import totals, grant_totals
from scripts.benchmark_shards import measure


class RolloutTests(unittest.TestCase):
    def test_exact_amounts_and_empty_denominator(self):
        self.assertIsNone(totals(0, 0, None, None, 0, 0)["paid_pct"])
        data = totals(2, 1, 123, 10, 1, 1)
        self.assertEqual(data["provider_acp"], "1.23")
        self.assertEqual(data["paid_pct"], 50)
        self.assertEqual(grant_totals(100000, None, None)["funded_acp"], "0")

    def test_chat_subset(self):
        body = dict(model="ancap-auto", messages=[{"role":"user", "content":"hello"}])
        self.assertEqual(ChatCompletionRequest(**body).messages[0].content, "hello")
        self.assertTrue(ChatCompletionRequest(**body, stream=True).stream)
        for extra in ({"stream":"true"}, {"model":"unknown"}, {"tools":[]}, {"messages":[]}):
            with self.assertRaises(ValidationError):
                ChatCompletionRequest(**(body | extra))

    def test_token_bounds(self):
        for value, expected in [("bad",12), ("90",48), ("0",1), ("32",32)]:
            with patch.dict("os.environ", ANCAP_SHARD_TOKENS=value):
                self.assertEqual(pool.token_budget(), expected)

    def test_tiny_equivalence(self):
        for count in (2, 4):
            self.assertTrue(asyncio.run(measure("ancap-tiny", count, 4, "shard-check"))["local_only"])

    def test_single_retry_excludes_failed_node_and_counts_once(self):
        a,b = SimpleNamespace(id="a"), SimpleNamespace(id="b")
        with (
            patch.object(pool,"plan",AsyncMock(return_value={"mode":"single","nodes":[a]})),
            patch.object(pool,"eligible_contributors",AsyncMock(return_value=[a,b])),
            patch.object(pool,"workers_for",side_effect=lambda nodes, model: nodes),
            patch.object(pool,"plan_from_nodes",return_value={"mode":"single","nodes":[b]}) as plan,
            patch.object(pc_provider,"generate",AsyncMock(side_effect=[TimeoutError(), "ok"])),
            patch.object(pool,"consume_job_slot") as slot,
            patch.object(pool,"mark_assigned") as mark,
        ):
            self.assertEqual(asyncio.run(pool.run_prompt(None,"qwen2.5:3b","test")), "ok")
            plan.assert_called_once_with([b],"qwen2.5:3b")
            slot.assert_called_once_with(b)
            mark.assert_called_once_with(b)

    def test_device_metrics(self):
        from app.schemas.compute import Metrics
        from scripts.compute_agent import gpu_readings, sample_cpu_us
        gpu = gpu_readings(["20, 2000", "10, 1000"])
        self.assertEqual(gpu["vram_free_mb"], 3000)
        self.assertEqual(gpu["gpu_percent"], 15)
        self.assertNotIn("vram_free_mb", gpu_readings(["30"]))
        self.assertEqual(sample_cpu_us(), sample_cpu_us())
        common = dict(cpu_count=1, cpu_percent=1., ram_total_mb=2048, ram_used_mb=100)
        self.assertEqual(Metrics(**common, **gpu).vram_free_mb, 3000)
        with self.assertRaises(ValidationError):
            Metrics(**common, vram_free_mb=1)

    def test_metrics_expire(self):
        from collections import deque
        from app.services import compute_reporting as report
        with patch.object(report, "_recent", deque(maxlen=256)):
            with patch.object(report, "monotonic", return_value=1000):
                report.record_run(4, 2, 0.5)
                self.assertEqual(report.recent_runs()["steps_per_second"], 2)
            with patch.object(report, "monotonic", return_value=1301):
                self.assertIsNone(report.recent_runs()["steps_per_second"])

    def test_only_measured_pressure_triggers_extra_eviction(self):
        from scripts import compute_shard as runtime
        with patch.dict("sys.modules", {"psutil": None}):
            self.assertFalse(runtime._memory_pressure())
        probe = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(available=1024))
        with patch.dict("sys.modules", {"psutil": probe}):
            self.assertTrue(runtime._memory_pressure())
