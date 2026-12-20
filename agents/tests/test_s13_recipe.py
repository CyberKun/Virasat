"""Sprint 13: recipe completeness, Dadi's Andaaza questions and sensory cues.

Synthetic, invented lines only. No model, network or media calls.
"""
import copy
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import core
from agents import draft
from agents.completeness import enrich
from agents.cues import spoken_cue
from agents.hindi_notes import clarify
from agents.s12_grounding import REVIEW
from media.measurements import confirmed_captions


def clip(*lines, gap=2.0):
    return dict(duration=120, frames=[], segments=[
        dict(start=i * gap, end=i * gap + gap - 0.1, text=line) for i, line in enumerate(lines)])


def label(ingredient, at=0.5, amount="2", unit="cups"):
    return dict(at=at, confirmedAt=at + 1, ingredient=ingredient, amount=amount, unit=unit)


def speech_draft(obs, hindi=False):
    """The speech-draft path of core.analyze without media extraction."""
    recipe = draft.build(obs, Path("."), vision=False)
    if obs.get("measurements"):
        recipe["measurements"] = obs["measurements"]
    if hindi:
        clarify(recipe, obs)
    enrich(recipe, obs, hindi=hindi)
    return core.validate(recipe, obs)


def speech(step):
    return [(e["at"], e["text"]) for e in step["evidence"] if e["source"] == "speech"]


class Completeness(unittest.TestCase):
    def test_steps_follow_the_recording(self):
        obs = dict(duration=60, frames=[], segments=[
            dict(start=10, end=12, text="Add salt."), dict(start=0, end=2, text="Heat the oil.")])
        steps = speech_draft(obs)["steps"]
        self.assertEqual([speech(s) for s in steps], [[(0, "Heat the oil.")], [(10, "Add salt.")]])

    def test_separate_repeated_addition_keeps_its_own_step(self):
        steps = speech_draft(clip("Add salt.", "Now taste it.", "Add salt."))["steps"]
        self.assertEqual([speech(s) for s in steps], [[(0, "Add salt.")], [(4, "Add salt.")]])
        self.assertEqual([s["questionAt"] for s in steps], [0, 4])
        apart = speech_draft(clip("Add salt.", "Hmm.", "Add salt.", gap=6))["steps"]
        self.assertEqual([speech(s)[0][0] for s in apart], [0, 12])

    def test_back_to_back_asr_repeat_is_one_step(self):
        steps = speech_draft(clip("Add salt.", "Add salt."))["steps"]
        self.assertEqual([speech(s) for s in steps], [[(0, "Add salt.")]])

    def test_long_hindi_group_keeps_actions_around_a_short_window(self):
        a = "अब हम इसमें प्याज़ डालेंगे और अच्छे से इसको मिक्स कर लेंगे ताकि सब कुछ बराबर हो जाए और कोई गुठली ना रहे बिल्कुल"
        b = "इसके बाद हम टमाटर डालेंगे और ढक कर पकाएंगे थोड़ी देर तक ताकि टमाटर अच्छे से गल जाएं और मसाला तैयार हो जाए"
        c = "फिर नमक डालें"
        d = "अब हम इसमें हल्दी और लाल मिर्च पाउडर डालेंगे और अच्छी तरह से चलाएंगे जिससे मसाला कच्चा न रह जाए बिल्कुल भी"
        refs = [dict(source="speech", at=at, text=t) for at, t in ((0, a), (9, b), (18, c), (21, d))]
        self.assertGreater(len(" ".join(q["text"] for q in refs)), 320)
        with patch.object(draft, "_sentences", return_value=[copy.deepcopy(refs)]):
            steps = draft.extract_steps(dict(segments=[]))
        # The short window stays joined to both neighbours; nothing is invented.
        self.assertEqual([[e["at"] for e in s["evidence"]] for s in steps], [[0], [9, 18, 21]])
        self.assertEqual(steps[1]["instruction"], " ".join((b, c, d)))
        # A question anywhere in an oversized group still withholds the group.
        changed = copy.deepcopy(refs)
        changed[2]["text"] = c + "?"
        with patch.object(draft, "_sentences", return_value=[changed]):
            with self.assertRaises(draft.NoDirections):
                draft.extract_steps(dict(segments=[]))

    def test_a_qualifier_is_never_split_from_its_neighbours(self):
        long_add = "अब इसमें धनिया डालेंगे और ऊपर से थोड़ा सा गरम मसाला भी डालेंगे और फिर हल्के हाथ से मिलाएंगे सब"
        qualifier = "अगर आप प्याज़ नहीं खाते तो मत डालिए"
        refs = [dict(source="speech", at=at, text=t)
                for at, t in ((0, long_add), (8, long_add + " दोबारा"), (16, qualifier), (19, long_add + " फिर"))]
        with patch.object(draft, "_sentences", return_value=[refs]):
            steps = draft.extract_steps(dict(segments=[]))
        groups = [[e["at"] for e in s["evidence"]] for s in steps]
        self.assertEqual(groups, [[0], [8, 16, 19]])
        self.assertIn("मत डालिए", steps[1]["instruction"])
        self.assertIn("stop or avoid", steps[1]["cue"])

    def test_cut_off_quote_is_flagged_not_completed(self):
        for lines, review in ((("Stir well.", "Now add two cups of"), REVIEW["en"]),
                              (("Stir well.", "Now add the"), REVIEW["en"]),
                              (("प्याज़ डालें।", "अब इसमें नमक डालेंगे और"), REVIEW["hi"])):
            with self.subTest(lines=lines):
                obs = clip(*lines)
                last = speech_draft(obs, hindi=lines[0].endswith("।"))["steps"][-1]
                self.assertEqual(last["instruction"], lines[-1])
                self.assertEqual(speech(last), [(2.0, lines[-1])])
                self.assertEqual(last["question"], review)
                self.assertNotIn("questionKind", last)

    def test_complete_split_quantity_still_joins(self):
        obs = clip("Measure two cups of", "flour. Combine them.")
        steps = speech_draft(obs)["steps"]
        self.assertEqual(steps[0]["instruction"], "Measure two cups of flour.")
        self.assertNotIn("question", steps[0])

    def test_pronoun_step_uses_only_its_own_quote(self):
        steps = speech_draft(clip("Add the flour and sugar.", "Combine them."))["steps"]
        self.assertEqual(speech(steps[-1]), [(2.0, "Combine them.")])
        self.assertTrue(all(e["at"] != 0 for e in steps[-1]["evidence"]))

    def test_later_cue_stays_on_its_own_step(self):
        for lines in (("Add the onions.", "Fry until golden."), ("add the onions", "fry until golden")):
            with self.subTest(lines=lines):
                first, second = speech_draft(clip(*lines))["steps"]
                self.assertEqual(first["cue"], draft.REPLAY)
                self.assertEqual(second["cue"], "until golden")
                self.assertNotEqual(first.get("questionKind"), "texture")


class AndaazaQuestions(unittest.TestCase):
    def step(self, line, hindi=False, labels=()):
        obs = clip(line)
        if labels:
            obs["measurements"] = list(labels)
        return speech_draft(obs, hindi=hindi)["steps"][0]

    def test_label_for_another_food_does_not_suppress(self):
        for line, hindi in (("Add salt.", False), ("नमक डालें।", True), ("namak daalo", False),
                            ("Add some salt.", False), ("थोड़ा नमक डालें।", True)):
            with self.subTest(line=line):
                step = self.step(line, hindi, [label("milk")])
                self.assertEqual(step["questionKind"], "amount")
                self.assertEqual(step["questionAt"], 0)
                self.assertEqual(speech(step), [(0, line)])

    def test_matching_label_already_supports_the_amount(self):
        for line, hindi in (("Add salt.", False), ("Add some salt.", False),
                            ("thoda namak daalo", False), ("नमक डालें।", True)):
            with self.subTest(line=line):
                step = self.step(line, hindi, [label("salt", amount="1", unit="tsp")])
                self.assertNotIn("question", step)
                self.assertEqual(speech(step), [(0, line)])

    def test_amount_label_cannot_resolve_timing_or_other_ingredients(self):
        for line, ingredient, expected in (
                ("Cook the milk for a bit.", "milk", "timing"),
                ("Add some salt to the milk.", "milk", "amount"),
                ("Add salt and a little turmeric.", "salt", "amount"),
                ("Add some salt and sugar.", "salt", "amount")):
            with self.subTest(line=line):
                step = self.step(line, labels=[label(ingredient)])
                self.assertEqual(step.get("questionKind"), expected)

    def test_optional_label_retains_qualifier_and_matches_food(self):
        honey = label("honey (optional)")
        step = self.step("Add some honey.", labels=[honey])
        self.assertNotIn("question", step)
        self.assertEqual(honey["ingredient"], "honey (optional)")

    def test_unnamed_label_or_food_stays_conservative(self):
        self.assertNotIn("question", self.step("Add it now.", labels=[label("salt")]))
        obs = clip("Add milk.")
        obs["measurements"] = [dict(at=1)]
        step = dict(id="s", cue="Replay", instruction="Add milk.", evidence=[dict(source="speech", at=0, text="Add milk.")])
        enrich(dict(steps=[step]), obs, hindi=False)
        self.assertNotIn("question", step)

    def test_unclear_duration_asks_about_time(self):
        for line, hindi, prompt in (("Cook it for a bit.", False, "how long"),
                                    ("ढककर कुछ देर पकाएं।", True, "कितनी देर"),
                                    ("thodi der pakao", False, "kitni der")):
            with self.subTest(line=line):
                step = self.step(line, hindi)
                self.assertEqual(step["questionKind"], "timing")
                self.assertIn(prompt, step["question"])
        # An unclear amount still asks about the amount first.
        self.assertEqual(self.step("Add a bit of salt and cook for a while.")["questionKind"], "amount")

    def test_question_points_to_the_ambiguous_quote(self):
        segments = [dict(start=0, end=2, text="Add the onions."), dict(start=2, end=4, text="Cook it for a bit.")]
        step = dict(id="s", cue="Replay", instruction="Add the onions. Cook it for a bit.",
                    question="How much did the cook mean here?",
                    evidence=[dict(source="speech", at=s["start"], text=s["text"]) for s in segments])
        enrich(dict(steps=[step]), dict(segments=segments), hindi=False)
        self.assertEqual((step["questionKind"], step["questionAt"]), ("timing", 2))
        heat = [dict(start=0, end=2, text="Chop the onions."), dict(start=2, end=4, text="Heat the oil.")]
        step = dict(id="h", cue="Replay", instruction="x",
                    evidence=[dict(source="speech", at=s["start"], text=s["text"]) for s in heat[1:]])
        enrich(dict(steps=[step]), dict(segments=heat), hindi=False)
        self.assertEqual((step["questionKind"], step["questionAt"]), ("heat", 2))

    def test_no_question_for_negation_question_or_explicit_amount(self):
        for line in ("Don't add too much salt.", "thoda namak mat daalo", "Add two cups of milk.",
                     "Heat on low flame.", "दो कप दही डालें।"):
            with self.subTest(line=line):
                self.assertNotIn("question", self.step(line, line.endswith("।")))

    def test_optional_step_keeps_its_wording(self):
        for line, hindi in (("If you like, add some sugar.", False), ("अगर चाहें तो थोड़ी चीनी डालें।", True)):
            with self.subTest(line=line):
                step = self.step(line, hindi)
                self.assertEqual(speech(step), [(0, line)])
                self.assertEqual(step["questionKind"], "amount")
                if not hindi:
                    self.assertEqual(step["instruction"], line)

    def test_conflicting_amounts_stay_visible(self):
        lines = ("Add two cups of milk.", "Actually add three cups of milk.")
        steps = speech_draft(clip(*lines))["steps"]
        self.assertEqual([s["instruction"] for s in steps], list(lines))
        self.assertTrue(all("question" not in s for s in steps))
        obs = clip("Add two cups of milk.")
        obs["measurements"] = [label("milk", amount="3")]
        recipe = speech_draft(obs)
        self.assertEqual(recipe["steps"][0]["instruction"], "Add two cups of milk.")
        self.assertEqual(recipe["measurements"], obs["measurements"])

    def test_enrichment_never_changes_source_evidence(self):
        obs = clip("थोड़ा नमक डालें।", "Cook it for a bit.", "Fry until golden.")
        recipe = dict(title="t", sample=False, steps=draft.extract_steps(obs))
        before = [copy.deepcopy(s["evidence"]) for s in recipe["steps"]]
        clarify(recipe, obs)
        enrich(recipe, obs, hindi=True)
        self.assertEqual([s["evidence"] for s in recipe["steps"]], before)


class SensoryCues(unittest.TestCase):
    def test_languages_negation_and_hypotheticals(self):
        for text, cue in (
            ("जब तक प्याज़ सुनहरा न हो जाए तब तक भूनें।", "जब तक प्याज़ सुनहरा न हो जाए"),
            ("jab tak pyaaz golden na ho jaye tab tak bhuno", "jab tak pyaaz golden na ho jaye"),
            ("मसाला तेल छोड़ने तक भूनें।", "मसाला तेल छोड़ने तक"),
            ("jab ghee chhodne lage to aanch band karo", "jab ghee chhodne lage"),
            ("Don't stir until it turns golden.", "until it turns golden"),
            ("When it is not sticking, add water.", "When it is not sticking"),
            ("You could cook until golden if you want.", "until golden"),
            ("Stir until thick unless it splits.", "until thick"),
            ("Don't add water when it starts bubbling.", None),
            ("If it turns black, throw it away.", None),
            ("अगर घी अलग न हो तो और पकाएं।", None),
            ("Cook until done.", None),
            ("Should I cook until golden?", None),
            ("", None), ("   ", None),
        ):
            with self.subTest(text=text):
                self.assertEqual(spoken_cue(text), cue)
                if cue:
                    self.assertIn(cue, text)

    def test_repeated_enrichment_is_stable(self):
        obs = clip("बीच में चलाते रहें।", "दूध भी अब ड्राई हो गया है।")
        obs["captions"] = confirmed_captions([(1, "Add almonds"), (2, "Add almonds")])
        recipe = dict(title="t", sample=False, steps=draft.extract_steps(obs))
        enrich(recipe, obs, hindi=True)
        once = copy.deepcopy(recipe)
        enrich(recipe, obs, hindi=True)
        self.assertEqual(recipe, once)
        self.assertEqual(sum(len(s.get("captions", [])) for s in recipe["steps"]), 1)
        core.validate(recipe, obs)

    def test_repeated_clarify_does_not_repeat_screen_reading(self):
        line = "इसमें अब बहुत अच्छे से सब्ज़ियाँ मिलाइए और ध्यान रखिए कि सब बराबर हो।"
        obs = clip(line)
        obs["measurements"] = [label("salt", amount="1", unit="tsp")]
        recipe = dict(title="t", sample=False, steps=draft.extract_steps(obs))
        clarify(recipe, obs)
        once = recipe["steps"][0]["instruction"]
        clarify(recipe, obs)
        self.assertEqual(recipe["steps"][0]["instruction"], once)
        self.assertEqual(once.count("स्क्रीन पर"), 1)
        self.assertEqual(speech(recipe["steps"][0]), [(0, line)])

    def test_empty_observations_are_graceful(self):
        with self.assertRaises(draft.NoDirections):
            draft.extract_steps(clip())
        visual = dict(id="v", cue="c", instruction="Stir.", evidence=[dict(source="visual", at=1, text="Stirring")])
        enrich(dict(steps=[visual]), dict(segments=[]), hindi=True)
        self.assertNotIn("question", visual)
        clarify(dict(steps=[visual]), dict(segments=[]))
        self.assertEqual(visual["instruction"], "Stir.")


class FullFallback(unittest.TestCase):
    def analyze(self, obs, error):
        provider = MagicMock()
        provider.build_recipe.side_effect = error
        with patch.object(core, "local_provider", return_value=provider), \
                patch("media.pipeline.extract", return_value=obs):
            return core.analyze(None, Path("."), mode="full")

    def test_rejected_full_recipe_is_marked_as_a_draft(self):
        obs = clip("Heat the oil.", "Add some salt.")
        result = self.analyze(obs, ValueError("Invalid or ungrounded result"))
        self.assertEqual(result["draft"], "vision-unavailable")
        self.assertFalse(result["sample"])
        self.assertTrue(all(e["source"] == "speech" for s in result["steps"] for e in s["evidence"]))

    def test_no_directions_reraises_instead_of_fabricating(self):
        with self.assertRaises(RuntimeError):
            self.analyze(clip("Thank you."), RuntimeError("runner unavailable"))


if __name__ == "__main__":
    unittest.main()
