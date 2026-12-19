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
    def test_andaaza_preserves_spoken_amounts(self):
        for line in ("Bas itni si cheeni.", "बस इतनी सी चीनी।", "Itna sa ghee.",
                     "Ab isme thoda sa ghee daal do.", "थोड़ा सा गुड़।", "Bas itni si chini."):
            with self.subTest(line=line):
                obs = clip(line)
                step, = core.validate(draft.build(obs, Path(".")), obs)["steps"]
                self.assertEqual(step["instruction"], line)
                self.assertEqual(step["evidence"], [dict(source="speech", at=0, text=line)])
                self.assertIn("How much", step["question"])
        for line in ("Bas itni si baat.", "Itna sa.", "Thodi der.", "Itna sa ghee?"):
            with self.assertRaises(draft.NoDirections):
                draft.extract_steps(clip(line))

    def test_long_hindi_group_keeps_each_recorded_action(self):
        first = "सूखे आटे में " * 14 + "बेल लें"
        second = "थोड़ा सा " * 18 + "नमक डालें"
        refs = [dict(source="speech", at=at, text=line)
                for at, line in [(0, first), (10, second)]]
        with patch.object(draft, "_sentences", return_value=[refs]):
            steps = draft.extract_steps(clip(first, second))
            self.assertEqual([s["evidence"] for s in steps], [[refs[0]], [refs[1]]])
            for tail in (" मत डालें", " नहीं", "?"):
                refs[1]["text"] = second + tail
                with self.assertRaises(draft.NoDirections):
                    draft.extract_steps(clip(first, second + tail))

    def test_devanagari_loanwords_require_an_action(self):
        for text in ("मसाला रोस्ट करें", "दाल मैश करें", "तेल ऐड करें", "मसाला ग्राइंड करें"):
            self.assertEqual(draft.extract_steps(clip(text))[0]["instruction"], text)
        with self.assertRaises(draft.NoDirections):
            draft.extract_steps(clip("रोस्ट"))

    def test_conditional_inside_one_complete_window_keeps_its_warning(self):
        first = "मसाला डालें " + "और अच्छी तरह मिलाएँ " * 9
        second = "अगर आप प्याज़ नहीं खाते तो मत डालिए " + "धनिया डालें " * 12
        refs = [dict(source="speech", at=at, text=line)
                for at, line in [(0, first), (10, "नमक डालें " + second)]]
        with patch.object(draft, "_sentences", return_value=[refs]):
            result = draft.extract_steps(clip(first, second))
            self.assertEqual(result[-1]["instruction"], refs[1]["text"])
            self.assertIn("मत डालिए", result[-1]["instruction"])
            refs[0]["text"] = "जब तक " + first
            with self.assertRaises(draft.NoDirections):
                draft.extract_steps(clip(first, second))

    def test_sealing_context_does_not_mask_rolling(self):
        self.assertEqual(draft._kind("आटे को सील करेंगे फिर इसे बेलेंगे"), "roll")

    def test_after_reduction(self):
        for line, cue in (
            ("Doodh sookhne ke baad hi cheeni daalna.", "Doodh sookhne ke baad hi"),
            ("दूध सूखने के बाद ही चीनी डालना।", "दूध सूखने के बाद ही"),
            ("Jab doodh sookh jaaye tab cheeni daal dena.", "Jab doodh sookh jaaye"),
        ):
            with self.subTest(line=line):
                self.assertEqual(draft.extract_steps(clip(line))[0]["cue"], cue)
        self.assertIsNone(draft.spoken_cue("Do minute ke baad cheeni daalna."))

    def test_specific_quantity_needs_no_question(self):
        for line in ("Add two cups of milk.", "Do cup doodh daalo.", "दो कप दूध डालो।"):
            self.assertNotIn("question", draft.extract_steps(clip(line))[0])
        for line in ("Add two cups.", "Two cups of each.", "Add two cups of milk and some sugar."):
            self.assertIn("question", draft.extract_steps(clip(line))[0])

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
