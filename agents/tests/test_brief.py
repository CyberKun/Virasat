import unittest
from agents.brief import compose


class BriefTests(unittest.TestCase):
    def test_sources(self):
        segments = [{"id": "S2", "start": 2, "end": 4, "text": "Combine them."}]
        notes = [{"id": "F1", "at": 3, "quality": "limited", "visible": "stirring"}]
        result = compose(segments, notes)
        self.assertEqual(len(result["steps"]), 1)
        step = result["steps"][0]
        self.assertEqual(step["visual"], ["F1"])
        self.assertEqual(step["speech"][0]["quote"], "Combine them.")
        notes[0]["at"] = 5
        self.assertFalse(compose(segments, notes)["steps"])
        notes[0].update(at=3, visible="not stirring")
        self.assertFalse(compose(segments, notes)["steps"])
