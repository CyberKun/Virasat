from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import core
from agents.completeness import enrich
from media.measurements import confirmed_captions, cooking_caption


class CookingStages(TestCase):
    def setUp(self):
        self.segs = [dict(start=0, end=5, text="बीच में चलाते रहें।"),
                     dict(start=5, end=10, text="दूध भी अब ड्राई हो गया है।")]
        self.obs = dict(duration=20, segments=self.segs, frames=[])
        self.step = dict(id="s1", instruction="चलाते रहें।", cue="Replay",
                         evidence=[dict(source="speech", at=s["start"], text=s["text"]) for s in self.segs])
        self.recipe = dict(title="Cooking notes", sample=False, steps=[self.step])

    def test_time_ranges_and_repeated_stages(self):
        label = "Cook it for 8-10 mins"
        rows = [(t, label) for t in (1, 1, 2, 3, 15, 16)]
        self.assertEqual([c["at"] for c in confirmed_captions(rows)], [1, 15])
        self.assertFalse(confirmed_captions([(0, label), (0, label), (4, label)]))
        for invalid in ("Cook for 15-5 mins", "Cook for 0 mins", "Cook for 10",
                        "Don't add almonds", "Do not turn off the flame", "Ready to serve"):
            self.assertIsNone(cooking_caption(invalid))

    def test_recovery_preserves_the_original_speech_and_early_label(self):
        self.segs.append(dict(start=12, end=18, text="गाजर को भून लें ताकि गाजर नरम हो जाए।"))
        self.obs["captions"] = confirmed_captions([(11, "Cook for 5 mins"), (12, "Cook for 5 mins")])
        enrich(self.recipe, self.obs, hindi=True)
        core.validate(self.recipe, self.obs)
        self.assertEqual(self.step["questionAt"], 5)
        self.assertEqual(self.step["questionKind"], "texture")
        new = self.recipe["steps"][1]
        self.assertEqual(new["evidence"][0]["text"], self.segs[-1]["text"])
        self.assertEqual(new["captions"][0]["at"], 11)
        new["captions"] = [dict(new["captions"][0], text="Cook for 35 mins")]
        with self.assertRaises(ValueError):
            core.validate(self.recipe, self.obs)

    def test_no_reversed_warning_or_fabricated_nut_quantity(self):
        self.segs.append(dict(start=12, end=18, text="गाजर को मत भूनें, वह पहले ही नरम है।"))
        self.obs["captions"] = confirmed_captions([(1, "Add almonds"), (2, "Add almonds")])
        self.step["evidence"] = self.step["evidence"][:1]
        enrich(self.recipe, self.obs, hindi=True)
        self.assertEqual(len(self.recipe["steps"]), 1)
        self.assertEqual(self.step["questionKind"], "amount")
        self.assertIn("बादाम", self.step["question"])
        self.assertNotRegex(self.step["instruction"], r"\d")
        self.step["questionAt"] = 15
        with self.assertRaises(ValueError):
            core.validate(self.recipe, self.obs)

    def test_exact_spoken_endpoint_takes_precedence(self):
        self.step["evidence"][1]["text"] = "दूध सूखने के बाद ही चीनी डालना।"
        self.step["cue"] = "दूध सूखने के बाद ही"
        enrich(self.recipe, self.obs, hindi=True)
        self.assertEqual(self.step["cue"], "दूध सूखने के बाद ही")
        self.assertNotIn("questionAt", self.step)


class OtherRecipes(TestCase):
    def analyze(self, *lines, hindi=False):
        segments = [dict(start=i*3, end=i*3+2.9, text=line) for i, line in enumerate(lines)]
        obs = dict(duration=len(lines)*3, segments=segments, frames=[])
        with patch("media.pipeline.extract", return_value=obs):
            return core.analyze(None, Path("."), mode="speech", hindi=hindi)["steps"][0]

    def test_local_questions_on_short_and_unseen_instructions(self):
        for line, kind, prompt in (
            ("थोड़ा नमक डालें।", "amount", "दादी"),
            ("तेल गरम करें।", "heat", "आँच"),
            ("थोड़ी देर पकाएं।", "timing", "कितनी देर"),
            ("thoda paani daalo", "amount", "kitna"),
            ("Reduce the sauce.", "texture", "next step"),
            ("Heat the oil.", "heat", "what heat"),
            ("Add chopped tomatoes.", "amount", "how much"),
        ):
            with self.subTest(line=line):
                step = self.analyze(line, hindi=line.endswith("।"))
                self.assertEqual(step["questionKind"], kind)
                self.assertIn(prompt, step["question"])
                self.assertEqual(step["questionAt"], 0)
                self.assertEqual(step["evidence"][0]["text"], line)
                if line.endswith("।"):
                    self.assertNotIn("Replay", step["cue"])

    def test_explicit_or_negative_instructions_do_not_prompt(self):
        for line in ("दो कप दही डालें।", "थोड़ा नमक मत डालें।", "Heat on low flame.",
                     "Add two cups of rice and one spoon of salt.", "Turn off the heat."):
            with self.subTest(line=line):
                self.assertNotIn("question", self.analyze(line, hindi=line.endswith("।")))

    def test_later_unnamed_amount_requires_confirmation(self):
        for line in ("Add two cups of rice and one spoon.", "एक कप पानी और दो चम्मच डालें।"):
            with self.subTest(line=line):
                self.assertEqual(self.analyze(line)["questionKind"], "amount")

    def test_no_extra_question_for_label_or_replay_note(self):
        for text, instruction, labels in (
            ("Add milk.", "Add milk.", [{"at": 1}]),
            ("इस रेसिपी में तेल गरम करें।", "रेसिपी के बारे में रसोइए की बात सुनें।", []),
        ):
            step = dict(id="s", cue="Replay", instruction=instruction,
                        evidence=[dict(source="speech", at=0, text=text)])
            obs = dict(segments=[dict(start=0, end=3, text=text)], measurements=labels)
            enrich(dict(steps=[step]), obs, hindi=True)
            self.assertNotIn("question", step)

    def test_anchor_points_to_vague_words(self):
        segments = [dict(start=0, end=2, text="Stir well."), dict(start=2, end=4, text="Add some salt.")]
        step = dict(id="salt", cue="Replay", instruction="Stir well. Add some salt.",
                    evidence=[dict(source="speech", at=s["start"], text=s["text"]) for s in segments])
        enrich(dict(steps=[step]), dict(segments=segments), hindi=False)
        self.assertEqual(step["questionAt"], 2)
