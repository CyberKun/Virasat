"""Exercise real ranking and evidence checks without any inference service."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import core
from agents import draft
from test_draft import clip


def observations(*lines):
    obs = clip(*lines)
    obs["frames"] = [dict(at=i*2 + 1, path=f"{i}.jpg") for i in range(len(lines))]
    return obs


def note(text):
    return {"visible": text, "quality": "limited"}


def visuals(recipe):
    return [(s["id"], ev["at"]) for s in recipe["steps"]
            for ev in s["evidence"] if ev["source"] == "visual"]


class AdaptiveTests(TestCase):
    def test_local_mode_passes_separate_images_and_honors_config(self):
        from agents.tests.helpers import photo
        obs = observations("Cheeni daal do.", "Mix well.", "Pour milk.")
        with TemporaryDirectory() as tmp, patch("media.pipeline.extract", return_value=obs), \
             patch("agents.strands_provider.StrandsProvider") as provider, \
             patch.dict("os.environ", VIRASAT_OLLAMA_MAX_FRAMES="2"):
            for f in obs["frames"]:
                (Path(tmp) / f["path"]).write_bytes(photo())
            provider.return_value.side_effect = [{"frames": [note("Adding sugar")]},
                                                  {"frames": [note("Stirring")]}]
            result = core.analyze(None, Path(tmp), mode="detailed")
            self.assertEqual(visuals(result), [("s1", 1), ("s2", 3)])
            calls = provider.return_value.call_args_list
            self.assertEqual(len(calls), 2)
            for call in calls:
                self.assertEqual(call.args[0], "observe")
                self.assertEqual(len(call.args[2]), 1)
            with patch.dict("os.environ", VIRASAT_OLLAMA_MAX_FRAMES="0"):
                self.assertEqual(visuals(core.analyze(None, Path(tmp), mode="detailed")), [])
            self.assertEqual(provider.return_value.call_count, 2)

    def analyze(self, obs, replies, *, detailed=True):
        with patch.object(draft, "_observe", side_effect=replies) as observe:
            result = draft.build(obs, Path("."), detailed=detailed)
        return core.validate(result, obs), observe.call_count

    def test_diverse_actions_and_limit(self):
        obs = observations("Add sugar.", "Add ghee.", "Stir slowly.", "Reduce the milk.")
        obs["frames"].insert(1, dict(at=1.2, path="other.jpg"))
        result, calls = self.analyze(obs, [note("Adding sugar"), note("stirring"), note("Thickening")])
        self.assertEqual(calls, 3)
        self.assertEqual(visuals(result), [("s1", 1), ("s3", 5), ("s4", 7)])
        self.assertEqual(result["draft"], "matched")
        self.assertEqual(self.analyze(obs, [note("Adding sugar")], detailed=False)[1], 1)

    def test_skip_negative_and_keep_previous_match_on_failure(self):
        obs = observations("Don't add sugar.", "Mix well.", "Pour milk.", "Chop onions.")
        result, calls = self.analyze(obs, [note("stirring"), RuntimeError("offline")])
        self.assertEqual(calls, 2)
        self.assertEqual(result["draft"], "matched")
        self.assertEqual(visuals(result), [("s2", 3)])
        self.assertEqual(len(result["steps"]), 4)

    def test_reject_bad_answers_and_continue(self):
        obs = observations("Add sugar.", "Stir slowly.", "Pour milk.")
        result, calls = self.analyze(obs, [ValueError("empty"), note("pouring"), note("Pouring milk")])
        self.assertEqual(calls, 3)
        self.assertEqual(visuals(result), [("s3", 5)])

    def test_ambiguous_and_unusable_frames_do_not_become_evidence(self):
        obs = observations("Add sugar.", "Stir slowly.", "Pour milk.")
        replies = [note("Adding or stirring"), note("Might be stirring"),
                   dict(visible="Pouring", quality="unusable")]
        result, calls = self.analyze(obs, replies)
        self.assertEqual(calls, 3)
        self.assertEqual(visuals(result), [])
        self.assertEqual(result["draft"], "speech")

    def test_gesture_keeps_question_and_never_supplies_a_measurement(self):
        obs = observations("Bas itni si cheeni.")
        for reply, count in [("A hand is pointing.", 1), ("Pointing at two cups of sugar", 0),
                             ("No pointing", 0), ("Mixing", 0)]:
            result, calls = self.analyze(obs, [note(reply)])
            self.assertEqual(calls, 1)
            self.assertEqual(len(visuals(result)), count)
            self.assertIn("question", result["steps"][0])

    def test_stop_before_another_slow_call(self):
        obs = observations("Mix well.", "Pour milk.")
        with patch.dict("os.environ", VIRASAT_OLLAMA_DEADLINE="100"), \
             patch.object(draft, "monotonic", side_effect=[0, 0, 60, 60]):
            result, calls = self.analyze(obs, [note("stirring")])
        self.assertEqual(calls, 1)
        self.assertEqual(visuals(result), [("s1", 1)])

    def test_discard_late_result_and_skip_frames_outside_speech(self):
        obs = observations("Mix well.", "Pour milk.")
        obs["frames"][0]["at"] = 1.95  # in the gap between steps
        with patch.dict("os.environ", VIRASAT_OLLAMA_DEADLINE="30"), \
             patch.object(draft, "monotonic", side_effect=[0, 0, 31]):
            result, calls = self.analyze(obs, [note("Pouring milk")])
        self.assertEqual(calls, 1)
        self.assertEqual(visuals(result), [])
        self.assertEqual(result["draft"], "vision-unavailable")
