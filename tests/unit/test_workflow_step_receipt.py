import unittest

from app.services.workflow_step_receipt import retain_step_offers, step_receipts


A = "b21354ec-667f-418c-92b8-d2b627cbc446"
B = "b21354ec-667f-418c-92b8-d2b627cbc447"
C = "b21354ec-667f-418c-92b8-d2b627cbc448"


def route(**kwargs):
    return {
        "steps": [{"choices": [A, B]}, {"choices": [C]}],
        "offers": {A: {"model": "primary", "seller": "secret-seller"},
                   B: {"model": "backup"}, C: {"model": "other"}},
        "attempts": [{"step": 0, "offer": A}],
        "executed": [],
        **kwargs,
    }


class WorkflowStepReceiptTest(unittest.TestCase):
    def test_planned_and_attempted_are_not_recorded_responses(self):
        rows = step_receipts(route())
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {"position": 1, "planned_offer_id": A,
                                   "planned_model": "primary", "recorded_offer_id": None,
                                   "recorded_model": None})
        self.assertIsNone(rows[1]["recorded_offer_id"])

    def test_sequential_backup_and_pending_step(self):
        rows = step_receipts(route(executed=[B]))
        self.assertEqual(rows[0]["recorded_offer_id"], B)
        self.assertEqual(rows[0]["recorded_model"], "backup")
        self.assertEqual(rows[0]["planned_model"], "primary")
        self.assertIsNone(rows[1]["recorded_offer_id"])

    def test_parallel_out_of_order_survives_cleanup_without_answers(self):
        initial = route(branches={"1": {"offer": C, "answer": "sealed-sensitive-output"}})
        rows = step_receipts(initial)
        self.assertIsNone(rows[0]["recorded_offer_id"])
        self.assertEqual(rows[1]["recorded_offer_id"], C)
        compact = retain_step_offers(initial)
        del compact["branches"]
        self.assertEqual(compact["completed_step_offers"], {"0": None, "1": C})
        self.assertEqual(step_receipts(compact), rows)
        self.assertNotIn("sealed-sensitive-output", str(compact))
        self.assertNotIn("secret-seller", str(rows))

    def test_synthesis_retained_and_full_execution_agree(self):
        initial = route(executed=[B, C], branches={"0": {"offer": B, "answer": "sealed"}})
        compact = retain_step_offers(initial)
        self.assertEqual(compact["completed_step_offers"], {"0": B, "1": C})
        self.assertEqual(step_receipts(compact)[1]["recorded_model"], "other")

    def test_conflicting_unapproved_and_malformed_evidence_is_unknown(self):
        rows = step_receipts(route(executed=[A],
                                   completed_step_offers={"0": B, "1": A},
                                   branches={"1": {"offer": C}}))
        self.assertTrue(all(row["recorded_offer_id"] is None for row in rows))
        compact = retain_step_offers(route(executed=[A], branches={"0":{"offer":B,"answer":"sealed"}}))
        del compact["branches"]
        self.assertIsNone(step_receipts(compact)[0]["recorded_offer_id"])
        self.assertEqual(step_receipts(route(steps=[{"choices": ["unknown"]}, {"choices":[C]}])), [])
        self.assertEqual(step_receipts({}), [])

    def test_legacy_partial_without_evidence_remains_unknown(self):
        self.assertIsNone(step_receipts(route(executed=[]))[0]["recorded_model"])
