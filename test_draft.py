import unittest
from unittest.mock import patch
from pathlib import Path
from agents import draft
import core


def clip(*lines):
    return dict(duration=30, segments=[
        dict(start=i*2, end=i*2+1.9, text=line) for i, line in enumerate(lines)
    ], frames=[])


class DraftTests(unittest.TestCase):
    def test_split_negative_preserves_words_and_timing(self):
        obs = clip("Abhi cheeni", "mat daalna")
        steps = core.validate(draft.build(obs, Path(".")), obs)["steps"]
        self.assertEqual([s["instruction"] for s in steps], ["Abhi cheeni mat daalna"])
        self.assertEqual([e["at"] for e in steps[0]["evidence"]], [0, 2])
        self.assertIn("stop or avoid", steps[0]["cue"])
        self.assertIsNone(draft._spoken_action("Abhi mix mat karo"))
        self.assertEqual(draft._spoken_action("Ab milao"), "mix")

    def test_lentils_are_not_a_verb(self):
        with self.assertRaises(draft.NoDirections):
            draft.extract_steps(clip("dal"))

    def test_sequence_preserves_condition_and_stop(self):
        obs = clip("gud daalne se pehle", "aanch band kar dena")
        steps = core.validate(draft.build(obs, Path(".")), obs)["steps"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["instruction"], "gud daalne se pehle aanch band kar dena")
        self.assertIn("stop or avoid", steps[0]["cue"])
        self.assertEqual(len(steps[0]["evidence"]), 2)

    def test_spanning_quotes_and_cutoff(self):
        obs = clip("Measure two cups of", "flour. Combine them.", "Add more...")
        notes = core.validate(draft.build(obs, Path(".")), obs)
        self.assertEqual([s["instruction"] for s in notes["steps"]], ["Measure two cups of flour.", "Combine them."])
        self.assertEqual(len(notes["steps"][0]["evidence"]), 2)
        self.assertEqual(notes["draft"], "speech")

    def test_languages(self):
        for line in ("Ab thoda sa ghee daal do.", "अब थोड़ा घी डालें।"):
            self.assertIn("question", draft.extract_steps(clip(line))[0])

    def test_no_cooking(self):
        for obs in [clip(), clip("Thank you."), clip("Here is my kitchen."), clip("It's a mix of different grains.")]:
            with self.assertRaises(draft.NoDirections):
                draft.build(obs, Path("."))

    def test_repeated_ratio(self):
        obs = clip("Use equal parts of both flours.", "We want equal parts here.", "Mix well.")
        self.assertEqual(len(draft.extract_steps(obs)), 2)

    def test_failed_vision(self):
        obs = clip("Combine them.")
        obs["frames"] = [dict(at=1.0, path="frame.jpg")]
        with patch("agents.engine.load_frames", side_effect=RuntimeError("timeout")):
            recipe = draft.build(obs, Path("."))
        self.assertEqual(recipe["draft"], "vision-unavailable")
        self.assertEqual([e["source"] for e in recipe["steps"][0]["evidence"]], ["speech"])
