"""Noncommercial offline P4 probe checks; no device registration or APIs."""
import math
import unittest
from unittest.mock import patch

from scripts import transformer_split_probe as probe


class TransformerSplitProbeTests(unittest.TestCase):
    def test_exact_split_and_real_second_process_failure(self):
        result = probe.trial()
        self.assertTrue(result["verified"])
        self.assertLessEqual(result["max_abs_error"], probe.TOLERANCE)
        self.assertGreater(result["activation_bytes"], 0)
        self.assertGreater(result["local_seconds"], 0)
        self.assertGreater(result["split_seconds"], 0)
        failed = probe.trial(fail_second=True)
        self.assertFalse(failed["verified"])
        self.assertEqual(failed["status"], "failed")
        self.assertNotIn("reference_sha256", failed)

    def test_causal_block_does_not_read_future_positions(self):
        original = probe.matrix(probe.TOKENS, probe.WIDTH, 17)
        changed = [row[:] for row in original]
        changed[-1][0] += 5
        a, b = probe.block(original, 1), probe.block(changed, 1)
        self.assertEqual(a[:-1], b[:-1])
        self.assertNotEqual(a[-1], b[-1])

    def test_stage_two_depends_on_actual_activation(self):
        activation = probe.first_stage()
        modified = [row[:] for row in activation]
        modified[0][0] += 1
        self.assertGreater(probe.compare(probe.second_stage(activation),
                                         probe.second_stage(modified)), probe.TOLERANCE)

    def test_invalid_activation_rejected(self):
        original = probe.first_stage()
        for value in ([], original[:-1], [[0] * (probe.WIDTH - 1)] * probe.TOKENS):
            with self.assertRaises(ValueError):
                probe.validate_tensor(value, probe.WIDTH)
        for value in ("1", True, math.nan, math.inf, 1e7):
            changed = [row[:] for row in original]
            changed[0][0] = value
            with self.assertRaises(ValueError):
                probe.validate_tensor(changed, probe.WIDTH)

    def test_valid_shape_incorrect_result_not_verified(self):
        reference = probe.second_stage(probe.first_stage())
        reference[0][0] += 0.1
        with patch.object(probe, "stage_process", side_effect=[
                (probe.first_stage(), 0.01), (reference, 0.01)]):
            result = probe.trial()
            self.assertEqual(result["status"], "mismatch")
            self.assertFalse(result["verified"])
            self.assertNotIn("reference_sha256", result)


if __name__ == "__main__":
    unittest.main()
