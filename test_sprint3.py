import json
from pathlib import Path
import unittest
from unittest.mock import patch

from check_rescue import mismatch_detected
from agents.rescue import parse_answer
from score_clip import compare
from agents import draft
from test_draft import clip
from test_evaluation import pasta
import core


class CookingNotes(unittest.TestCase):
    def test_realistic_hindi_conditions(self):
        for line, cue in [
            ("गाजर थोड़ी सॉफ्ट होने पर दूध डालें।", "गाजर थोड़ी सॉफ्ट होने पर"),
            ("दूध सूखने पर चीनी डालें।", "दूध सूखने पर"),
            ("Gajar naram hone par doodh daal do", "Gajar naram hone par"),
        ]:
            with self.subTest(line=line):
                obs = clip(line)
                step = core.validate(draft.build(obs, Path(".")), obs)["steps"][0]
                self.assertEqual(step["cue"], cue)
                self.assertIn(cue, step["evidence"][0]["text"])
                self.assertNotEqual(step.get("question"), "How much did the cook mean here?")

    def test_visual_match_keeps_spoken_cue(self):
        from agents.tests.helpers import photo
        obs = clip("Stir until the halwa leaves the sides of the kadhai")
        obs["frames"] = [{"at": 1, "path": "pan.jpg"}]
        with patch("agents.engine.load_frames", return_value=[{"bytes": photo()}]), \
             patch("agents.strands_provider.StrandsProvider") as provider:
            provider.return_value.return_value = {"frames": [{"quality": "limited", "visible": "stirring"}]}
            result = draft.build(obs, Path("."))
        self.assertEqual(result["draft"], "matched")
        self.assertEqual(result["steps"][0]["cue"], "until the halwa leaves the sides of the kadhai")

    def test_full_limits_model_and_validation_to_selected_frame(self):
        obs = pasta()
        with patch("media.pipeline.extract", return_value=obs), patch("core.local_provider") as local:
            build = local.return_value.build_recipe
            recipe = core.fixture("pasta")
            recipe["steps"][-1]["evidence"][-1]["at"] = obs["frames"][0]["at"]
            build.return_value = recipe
            result = core.analyze(None, Path("."), mode="full")
            self.assertEqual(result["draft"], "vision-unavailable")
            self.assertEqual([f["at"] for f in build.call_args.args[0]["frames"]], [68.5])
            self.assertEqual(len(obs["frames"]), 6)


class Benchmarks(unittest.TestCase):
    def test_incomplete_response_is_not_a_dish_rejection(self):
        for response in ("", "VIEW: clear", "MATCH: no\nMATCH: yes"):
            self.assertFalse(mismatch_detected(parse_answer(response)))
        self.assertTrue(mismatch_detected(parse_answer("MATCH: no")))

    @patch("media.pipeline.extract")
    def test_language_comparison(self, extract):
        ref = [dict(start=0, end=2, text="Abhi do chammach cheeni mat daalna")]
        bad = [dict(start=0, end=2, text="Abhi cheeni daalna")]
        extract.side_effect = [{"segments": bad}, {"segments": ref}]
        result = compare(Path("example.mp4"), ref)
        self.assertEqual([c.kwargs["transcriber"].config.language
                          for c in extract.call_args_list], [None, "hi"])
        self.assertEqual(result["auto"]["missed_negations"], 1)
        self.assertEqual(result["auto"]["missed_measurements"], 1)
        self.assertEqual(result["hi"]["wer"], 0)
        self.assertNotIn("cheeni", json.dumps(result))

    @patch("media.pipeline.extract")
    def test_missing_reference_skips_models(self, extract):
        with self.assertRaises(ValueError):
            compare(Path("example.mp4"), [])
        extract.assert_not_called()
