"""Offline regression tests. No external APIs or local model server required."""
import json
from importlib.util import find_spec
import unittest
from pathlib import Path
from unittest.mock import patch

import core
import evaluate


def pasta():
    return json.loads((evaluate.HERE / "pasta-75.json").read_text(encoding="utf8"))


class EvidenceRegression(unittest.TestCase):
    def test_clip_replay(self):
        report = evaluate.run()
        self.assertTrue(report["passed"], report)
        self.assertEqual(len(report["clips"]), 4)

    def test_playback_notes_have_original_evidence(self):
        obs = pasta()
        example = core.validate(core.fixture("pasta"), obs)
        for step in example["steps"]:
            speech = [e for e in step["evidence"] if e["source"] == "speech"]
            self.assertEqual(" ".join(e["text"] for e in speech), step["instruction"])
        mixing = next(s for s in example["steps"] if s["id"] == "s4")
        frame = next(e for e in mixing["evidence"] if e["source"] == "visual")
        self.assertTrue(any(s["start"] <= frame["at"] <= s["end"] and
                            mixing["instruction"] in s["text"] for s in obs["segments"]))

    @unittest.skipUnless(find_spec("numpy"), "requires media dependencies")
    def test_speech_does_not_need_vision_config(self):
        with patch("media.pipeline.extract", return_value=pasta()), \
             patch("agents.ollama_local.settings", side_effect=AssertionError), \
             patch("core.local_provider", side_effect=AssertionError):
            result = core.analyze(None, Path("."), mode="speech")
        self.assertEqual(result["draft"], "speech")
        self.assertEqual(len(result["steps"]), 4)

    @unittest.skipUnless(find_spec("numpy"), "requires media dependencies")
    def test_failed_generation_returns_only_grounded_speech(self):
        with patch("media.pipeline.extract", return_value=pasta()), \
             patch("core.local_provider") as local:
            local.return_value.build_recipe.side_effect = RuntimeError("unavailable")
            result = core.analyze(None, Path("."), mode="full")
        self.assertEqual(result["draft"], "vision-unavailable")
        self.assertTrue(all(e["source"] == "speech" for s in result["steps"] for e in s["evidence"]))

    def test_unrecognised_mode_rejected_before_any_work(self):
        with patch("core.local_provider", side_effect=AssertionError):
            with self.assertRaises(ValueError):
                core.analyze(None, Path("."), mode="cloud")
