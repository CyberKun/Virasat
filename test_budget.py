import unittest
from unittest.mock import Mock, patch

from agents.local_pipeline import _shared_budget


class RecipeBudget(unittest.TestCase):
    @patch("agents.local_pipeline.time.monotonic", side_effect=[0, 1, 5, 7, 8, 12])
    def test_remaining_time_is_shared(self, clock):
        model = Mock(return_value={"ok": True})
        call = _shared_budget(model, 10)
        self.assertEqual(call("observe", "", []), {"ok": True})
        self.assertEqual(model.deadline, 9)
        call("compose", "", [])
        self.assertEqual(model.deadline, 3)
        with self.assertRaises(RuntimeError):
            call("verify", "", [])
        self.assertEqual(model.call_count, 2)

    @patch("agents.local_pipeline.time.monotonic", side_effect=[0, 1, 12])
    def test_late_result_is_rejected(self, clock):
        with self.assertRaises(RuntimeError):
            _shared_budget(Mock(), 10)("observe", "", [])
