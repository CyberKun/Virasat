"""Offline tests for CPU recipe generation and photo output validation."""
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch

from agents import engine, local_compact as compact, ollama_local, rescue


class CompactTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock()
        self.cfg = ollama_local.settings()
        self.model = compact.CompactLocal(self.runner, self.cfg)

    def test_review_uses_fixed_speech_ids_and_requires_explicit_support(self):
        segments = [dict(start=1, end=2, text="Stir the onions."),
                    dict(start=3, end=5, text="Pour the oil."),
                    dict(start=6, end=7, text="Add the peas.")]
        replies = [dict(title="Vegetables", S1="Stir the onions", S2="Pour the oil", S3="Add 7 peas"),
                   dict(S1="yes", S2="no")]
        with patch.object(self.model, "_ask", side_effect=replies) as ask:
            recipe = engine.build_recipe_with(dict(duration=10, segments=segments, frames=[]), Path("."), self.model)
        self.assertEqual([c.args[0] for c in ask.call_args_list], ["compose", "verify"])
        self.assertEqual(len(recipe["steps"]), 1)
        self.assertEqual(recipe["steps"][0]["evidence"],
                         [dict(source="speech", text="Stir the onions.", at=1)])

    def test_partial_quantity_does_not_turn_chatter_into_an_instruction(self):
        from agents.s12_grounding import REVIEW
        lines = ["This is delicious. Use two cups of", "Stir the onions.",
                 "Mix the spices and then..."]
        obs = dict(duration=8, frames=[], segments=[
            dict(start=i*2, end=i*2+1, text=line) for i, line in enumerate(lines)])
        replies = [dict(title="Vegetables", S1="This is delicious", S2="Stir the onions",
                        S3="Mix the spices and then fry them"), dict(S1="yes", S2="yes", S3="yes")]
        with patch.object(self.model, "_ask", side_effect=replies):
            recipe = engine.build_recipe_with(obs, Path("."), self.model)
        self.assertEqual([s["instruction"] for s in recipe["steps"]], ["Stir the onions", lines[2]])
        self.assertEqual(recipe["steps"][-1]["question"], REVIEW["en"])
        self.assertEqual(recipe["steps"][-1]["evidence"][0]["text"], lines[2])

    def test_duplicate_or_missing_values_cannot_be_accepted(self):
        for raw in ('{}', '{"S1":"no","S1":"yes"}', '{"S1":true}', '{"S1":"maybe"}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                compact._decode(raw, {"S1": compact._choice(["yes", "no"])})

    def test_hindi_uses_original_ingredient_and_preserves_negation(self):
        text = "प्याज डालें और आलू अभी मत डालना"
        obs = dict(duration=3, segments=[dict(start=1, end=2, text=text)], frames=[])
        replies = [dict(title="सब्ज़ी", S1="amount"), dict(S1="yes")]
        with patch.object(self.model, "_ask", side_effect=replies):
            recipe = engine.build_recipe_with(obs, Path("."), self.model)
        step = recipe["steps"][0]
        self.assertEqual(step["instruction"], text)
        self.assertEqual(step["evidence"], [dict(source="speech", at=1, text=text)])
        self.assertNotIn("question", step)

    def test_checkpoint_respects_qualifications(self):
        self.assertIn("Bubbling", compact._checkpoint("चाय में उबाल आने देंगे", "amount")[0])
        for text in ("अगर उबाल आने देंगे", "उबाल आने देंगे या फिर नहीं"):
            self.assertNotIn("Bubbling", compact._checkpoint(text, "heat")[0])

    def test_full_and_fallback_retain_confirmed_screen_measurements(self):
        import core
        line = "Stir the onions."
        readings = [dict(ingredient="Onion", amount="1", unit="cup", at=1, confirmedAt=2)]
        obs = dict(duration=3, segments=[dict(start=1, end=2, text=line)], frames=[], measurements=readings)
        step = dict(id="s1", instruction=line, cue="Soft", evidence=[dict(source="speech", at=1, text=line)])
        for fallback in (False, True):
            recipe = dict(title="Onions", sample=False, steps=[step])
            with self.subTest(fallback=fallback), patch("core.local_provider") as provider, \
                    patch("media.pipeline.extract", return_value=obs), \
                    patch("agents.draft.build", return_value=recipe):
                build = provider.return_value.build_recipe
                if fallback:
                    build.side_effect = RuntimeError("Offline")
                else:
                    build.return_value = recipe
                result = core.analyze(Path("clip"), Path("."), mode="full")
                self.assertEqual(result["measurements"], readings)
                self.assertEqual(bool(result.get("draft")), fallback)

    def test_question_cannot_authorize_moving_on(self):
        step = dict(instruction="Stir the lentils.", cue=compact.ASK)
        row = dict(view="clear", vessel="pan", match="yes", liquid="none", look="moist",
                   cue="yes", problem="none", ingredient="lentils", appearance="Smooth")
        with patch.object(self.model, "_ask", return_value=row), \
                patch.object(rescue, "prepare_photo", return_value=(b"jpeg", None)):
            result = rescue.rescue_with(step, b"jpeg", self.model)
        self.assertEqual(result["decision"], "uncertain")
        self.assertIn("no confirmed visual", result["reason"])

    def test_missing_evidence_review_cannot_make_a_recipe(self):
        obs = dict(duration=3, segments=[dict(start=1, end=2, text="Stir the onions.")], frames=[])
        replies = [dict(title="Onions", S1="Stir the onions."), dict(S1="no")]
        with patch.object(self.model, "_ask", side_effect=replies), self.assertRaises(ValueError):
            engine.build_recipe_with(obs, Path("."), self.model)

    def test_truncation_is_rejected_even_if_json_looks_valid(self):
        self.runner.client.post.return_value.json.return_value = {
            "choices": [{"finish_reason": "length", "message": {"content": '{"S1":"yes"}'}}]}
        with self.assertRaises(ValueError):
            self.model._ask("verify", "", {"S1": compact._choice(["yes", "no"])}, 20)

    def test_photo_description_must_identify_the_food(self):
        step = dict(instruction="Stir the lentils in the pot.", cue="The lentils look smooth.")
        for food, vessel, decision in [("dough", "pan", "uncertain"),
                                       ("lentils", "pot", "proceed"),
                                       ("lentils", "other", "uncertain"),
                                       ("No lentils, just dough", "pan", "uncertain")]:
            row = dict(view="clear", vessel=vessel, match="yes", liquid="none", look="moist",
                       cue="yes", problem="none", ingredient=food, appearance="Smooth yellow")
            with self.subTest(food=food, vessel=vessel), patch.object(self.model, "_ask", return_value=row), \
                    patch.object(rescue, "prepare_photo", return_value=(b"jpeg", None)):
                result = rescue.rescue_with(step, b"jpeg", self.model)
                self.assertEqual(result["decision"], decision)

    def test_unverified_model_never_launches(self):
        with ExitStack() as stack, patch.object(ollama_local, "preflight") as gate:
            self.assertIsNone(compact.open_model(dict(self.cfg, model_id="different"), stack))
            gate.assert_not_called()

    def test_short_food_names_are_checked_separately_from_colour(self):
        for name in ("tea", "चाय", "oil", "तेल"):
            step = dict(instruction=f"Stir the {name} in a saucepan", cue="Golden")
            with self.subTest(name=name):
                self.assertFalse(compact._description_matches(step, "Golden onions in a saucepan."))
                self.assertTrue(compact._description_matches(step, f"Golden {name} in a saucepan."))

    def test_runner_closed_on_failed_start_and_after_request(self):
        import os
        cfg = dict(self.cfg, host=ollama_local.DEFAULT_HOST, model_id=ollama_local.DEFAULT_MODEL,
                   think=False, mode="native", timeout=60, num_ctx=8192)
        for started in (True, False):
            runner = Mock()
            runner.start.return_value = started
            with self.subTest(started=started), patch.object(os, "name", "nt"), \
                    patch.dict(os.environ, VIRASAT_COMPACT_VISION="1", VIRASAT_BRIEF="0"), \
                    patch.object(ollama_local, "preflight", return_value={}), \
                    patch.object(compact, "installation", return_value=("exe", "model")), \
                    patch.object(compact, "CompactVision", return_value=runner):
                with ExitStack() as stack:
                    model = compact.open_model(cfg, stack)
                    self.assertEqual(model is not None, started)
                    if started:
                        runner.close.assert_not_called()
                runner.close.assert_called_once()
