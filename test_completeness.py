from unittest import TestCase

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
