"""Sprint 2 recipe reliability: identifiers, empty and truncated output, unsupported steps."""
import copy
import tempfile
import unittest
from pathlib import Path

import core
from agents import brief, engine
from agents.tests.helpers import COMPOSE, OBSERVE, VERIFY, FakeProvider, jpeg, observations, write_frames


class Identifiers(unittest.TestCase):
    def test_norm_id(self):
        for raw in ("S2", "s2", "S02", "S-2", "segment 2", " Segment #2 "):
            self.assertEqual(engine.norm_id(raw, "S"), "S2")
        for raw in ("F1", "f01", "frame 1"):
            self.assertEqual(engine.norm_id(raw, "F"), "F1")
        for raw in ("S2a", "2", "F1", None, 2, "S 1 2", "S12345"):
            self.assertIsNone(engine.norm_id(raw, "S"))


class RecipeReliability(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workdir = Path(self.tmp.name)
        self.obs = observations()
        write_frames(self.workdir, self.obs)

    def build(self, **replies):
        return engine.build_recipe_with(self.obs, self.workdir, FakeProvider(**replies))

    def test_id_variants_still_need_real_targets_and_verbatim_quotes(self):
        compose = copy.deepcopy(COMPOSE)
        compose["steps"][0]["speech"][0]["segment_id"] = "s01"
        compose["steps"][1]["visual"] = ["frame 1", "F9"]
        compose["steps"][2]["speech"][0]["segment_id"] = "segment 9"  # does not exist
        observe = copy.deepcopy(OBSERVE)
        observe["frames"][0]["frame_id"] = "f1"
        recipe = self.build(compose=compose, observe=observe, verify={"steps": VERIFY["steps"][:2]})
        core.validate(recipe, self.obs)
        self.assertEqual([[e["at"] for e in s["evidence"]] for s in recipe["steps"]], [[3], [18, 22]])

    def test_empty_responses(self):
        for role in ("observe", "compose", "verify"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                self.build(**{role: {}})
        with self.assertRaises(ValueError):
            self.build(compose={"title": "x", "steps": []})

    def test_wrong_container_types(self):
        for replies in ({"compose": {"steps": {"0": {}}}}, {"verify": {"steps": "supported"}},
                        {"observe": {"frames": "F1", "alignments": []}}):
            with self.subTest(replies=replies), self.assertRaises(ValueError):
                self.build(**replies)

    def test_truncated_provider_output_fails_closed(self):
        with self.assertRaises(ValueError):
            self.build(compose=ValueError("compose: model did not return valid structured output"))

    def test_positive_verdict_is_still_required(self):
        verify = {"steps": [{"step": 1, "verdict": "supported", "unsupported_claims": ""},
                            {"step": 2}, {"step": 3, "verdict": "Supported"}]}
        recipe = self.build(verify=verify)
        self.assertEqual(len(recipe["steps"]), 1)
        verify = {"steps": [{"step": 1, "verdict": "supported", "unsupported_claims": "adds ghee amount"}]}
        with self.assertRaises(ValueError):
            self.build(verify=verify)

    def test_duplicate_steps_are_collapsed(self):
        compose = copy.deepcopy(COMPOSE)
        compose["steps"].insert(1, copy.deepcopy(compose["steps"][0]))
        compose["steps"][1]["instruction"] = compose["steps"][1]["instruction"].upper()
        recipe = self.build(compose=compose)
        self.assertEqual(len(recipe["steps"]), 3)

    def test_unseen_visual_notes_cannot_be_cited(self):
        for visible in ("Unclear, steam covers the pan.", "I can't see the food.", "Too dark to tell."):
            observe = copy.deepcopy(OBSERVE)
            observe["frames"][0]["visible"] = visible
            with self.subTest(visible=visible):
                recipe = self.build(observe=observe)
                self.assertNotIn("visual", [e["source"] for s in recipe["steps"] for e in s["evidence"]])

    def test_conflicting_notes_for_one_frame_are_not_cited(self):
        observe = copy.deepcopy(OBSERVE)
        other = dict(observe["frames"][0], visible="Milk pools around the carrots.")
        observe["frames"].append(other)
        recipe = self.build(observe=observe)
        self.assertNotIn("visual", [e["source"] for s in recipe["steps"] for e in s["evidence"]])


class FakeStreamModel:
    """Minimal Strands-like model with update_config and stream."""

    def __init__(self, pieces):
        self.pieces, self.config = pieces, {}

    def update_config(self, **kw):
        self.config.update(kw)

    async def stream(self, messages, system_prompt=None, **kw):
        self.messages = messages
        for piece in self.pieces:
            yield {"contentBlockDelta": {"delta": {"text": piece}}}


@unittest.skipUnless(__import__("importlib").util.find_spec("pydantic"), "pydantic not installed")
class BriefObservation(unittest.TestCase):
    image = [{"image": {"format": "jpeg", "source": {"bytes": jpeg()}}}]

    def observe(self, *pieces):
        model = FakeStreamModel(pieces)
        result = brief.generate(model, "observe", "", self.image)
        return model, result["frames"][0]

    def test_tokens_are_capped_and_reasoning_stripped(self):
        model, note = self.observe("<think>long reasoning", " about it</think>", "The cook is stirring carrots.")
        self.assertEqual(model.config["max_tokens"], brief.BRIEF_TOKENS)
        self.assertEqual(note["visible"], "The cook is stirring carrots.")
        self.assertEqual(note["quality"], "limited")
        self.assertEqual(brief.action(note["visible"]), "mix")

    def test_unsure_answers_are_unusable(self):
        for text in ("Unclear.", "I can't tell what is happening.", "The image is blurry."):
            with self.subTest(text=text):
                self.assertEqual(self.observe(text)[1]["quality"], "unusable")

    def test_negated_action_is_not_an_action(self):
        self.assertIsNone(brief.action(self.observe("Nobody is stirring; the spoon is not moving.")[1]["visible"]))

    def test_empty_and_runaway_answers(self):
        with self.assertRaises(ValueError):
            self.observe("", "  ")
        _, note = self.observe(*["stirring " * 20] * 10)
        self.assertLessEqual(len(note["visible"]), brief.BRIEF_CHARS)

    def test_requires_exactly_one_frame(self):
        with self.assertRaises(ValueError):
            brief.generate(FakeStreamModel(["x"]), "observe", "", self.image * 2)


if __name__ == "__main__":
    unittest.main()
