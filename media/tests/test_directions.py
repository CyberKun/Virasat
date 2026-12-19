"""Offline tests for media/directions.py (pure Python, no model, no media).

    media\\.venv\\Scripts\\python.exe -m unittest media.tests.test_directions -v

Fixture results describe behaviour on synthetic sentences only. They are
not a measure of real-world accuracy.
"""
import copy
import json
from pathlib import Path
import time
import unicodedata
import unittest

from media.directions import ACTIONS, classify, group_segments

FIXTURES = Path(__file__).resolve().parent / "fixtures"
KEYS = ("action", "vague", "negated", "measurement")
LABEL_SETS = ("directions_core", "directions_holdout", "directions_challenge",
              "directions_blind", "directions_final")


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["cases"]


def all_cases():
    return [c for name in LABEL_SETS for c in load(name)]


def segs(rows):
    return [{"start": a, "end": b, "text": t} for a, b, t in rows]


class FixtureLabels(unittest.TestCase):
    def test_fixture_size_and_coverage(self):
        cases = all_cases()
        self.assertGreaterEqual(len(cases), 20)
        tags = {t for c in cases for t in c["tags"]}
        for needed in ("romanised", "devanagari", "english", "mixed", "negative",
                       "hard-negative", "vague", "range", "conditional", "lentil",
                       "household-unit", "verbless", "until-not"):
            self.assertIn(needed, tags)
        texts = [c["text"] for c in cases]
        self.assertEqual(len(texts), len(set(texts)), "duplicate fixture text")

    def test_labels(self):
        for name in LABEL_SETS:
            for case in load(name):
                expected = {k: case[k] for k in KEYS}
                with self.subTest(set=name, text=case["text"]):
                    self.assertEqual(classify(case["text"]), expected)

    def test_sequence_main_action(self):
        for text in ("Gud daalne se pahle gas band kar do", "गुड़ डालने से पहले आंच बंद कर दो",
                     "Doodh daalne ke baad gas band kar do"):
            with self.subTest(text=text):
                result = classify(text)
                self.assertEqual(result["action"], "heat")
                self.assertTrue(result["negated"])

    def test_result_shape(self):
        for case in all_cases():
            result = classify(case["text"])
            self.assertEqual(tuple(result), KEYS)
            self.assertTrue(result["action"] is None or result["action"] in ACTIONS)
            for k in KEYS[1:]:
                self.assertIs(type(result[k]), bool)


class NegationSafety(unittest.TestCase):
    """A negative instruction must never come out as a positive one."""

    def test_negatives_survive_surrounding_positive_clauses(self):
        negatives = [c["text"] for c in all_cases() if c["negated"]]
        self.assertGreaterEqual(len(negatives), 15)
        for text in negatives:
            for variant in (f"Pyaz daalo, {text}", f"{text}. Phir chalate raho",
                            f"Ok {text} theek hai", text.upper(), text.rstrip(".।") + "।"):
                with self.subTest(variant=variant):
                    self.assertTrue(classify(variant)["negated"])

    def test_until_not_is_not_a_negative_instruction(self):
        for text in ("Jab tak doodh sukh nahi jaata tab tak chalao",
                     "जब तक दूध सूख न जाए तब तक चलाते रहें",
                     "Chalate raho jab tak ghee alag na ho jaye",
                     "Stir so that it does not stick",
                     "Chalate raho nahi to jal jayega",
                     "Don't stop stirring"):
            with self.subTest(text=text):
                self.assertFalse(classify(text)["negated"])

    def test_stop_instructions_are_negated(self):
        for text in ("Gas band kar do", "आंच बंद कर दीजिए", "Stop stirring now",
                     "Switch off the flame", "ab mixer rok do"):
            with self.subTest(text=text):
                self.assertTrue(classify(text)["negated"])

    def test_emphatic_na_is_not_negation(self):
        self.assertFalse(classify("Daal do na thoda sa")["negated"])
        self.assertTrue(classify("Cheeni na daalein")["negated"])


class LentilVersusAdd(unittest.TestCase):
    def test_pairs(self):
        cases = {
            "dal ko achhe se dho lo": "other", "moong dal bhigo do": "other",
            "dal mein namak daal do": "add", "daal do": "add", "dal do": "add",
            "dal dijiye ghee": "add", "दाल को धो लें": "other", "घी डाल दें": "add",
            "chana dal": None, "dal makhani banayenge": None,
        }
        for text, action in cases.items():
            with self.subTest(text=text):
                self.assertEqual(classify(text)["action"], action)


class Normalisation(unittest.TestCase):
    def test_unicode_variants_classify_the_same(self):
        base = "अंदाज़े से नमक डाल देना"
        for variant in (unicodedata.normalize("NFD", base),
                        base.replace("ज़", "ज"),                # nukta dropped by ASR
                        base.replace(" ", " \u200c"),            # zero-width non-joiner
                        "अँदाज़े से नमक डाल देना"):             # chandrabindu spelling
            with self.subTest(variant=ascii(variant)):
                self.assertEqual(classify(variant), classify(base))

    def test_digits_and_spelling_variants(self):
        self.assertTrue(classify("२ चम्मच घी")["measurement"])
        self.assertTrue(classify("２ chammach ghee")["measurement"])   # full-width digit
        self.assertEqual(classify("CHINI MAT DAALIYE"), classify("cheeni mat daaliye"))
        self.assertEqual(classify("jyada mat dalo"), classify("zyada mat daalo"))

    def test_input_text_is_not_modified(self):
        # U+095C (precomposed ड़) is changed by NFC, so it shows whether the
        # caller's string would have been normalised.
        text = "थो\u095cा सा घी डाल दो"
        self.assertNotEqual(text, unicodedata.normalize("NFC", text))
        before = text
        self.assertEqual(classify(text)["action"], "add")
        self.assertEqual(text, before)
        segment = {"start": 1.0, "end": 2.0, "text": text}
        self.assertIs(group_segments([segment])[0][0]["text"], text)

    def test_degenerate_inputs(self):
        for text in ("", "   ", "...", "।", "123", "🙂🙂", "a" * 100000):
            with self.subTest(text=text[:10]):
                result = classify(text)
                self.assertEqual(result["negated"], False)
        with self.assertRaises(TypeError):
            classify(None)

    def test_measurement_excludes_durations_and_counts_of_whistles(self):
        for text in ("5 minute pakao", "teen seeti aane do", "do baar chalao", "10 mins rest"):
            with self.subTest(text=text):
                self.assertFalse(classify(text)["measurement"])
                self.assertFalse(classify(text)["vague"])

    def test_imperative_do_is_not_the_number_two(self):
        self.assertFalse(classify("ghee daal do")["measurement"])
        self.assertTrue(classify("do chammach ghee daal do")["measurement"])


class Grouping(unittest.TestCase):
    def test_fixture_groups(self):
        for case in load("grouping"):
            seg = segs(case["segments"])
            with self.subTest(case["name"]):
                groups = group_segments(seg)
                got = [[next(i for i, s in enumerate(seg) if s is x) for x in g] for g in groups]
                self.assertEqual(got, case["groups"])

    def test_invariants(self):
        for case in load("grouping"):
            seg = segs(case["segments"])
            snapshot = copy.deepcopy(seg)
            groups = group_segments(seg)
            flat = [s for g in groups for s in g]
            self.assertEqual(len(flat), len(seg))
            self.assertTrue(all(a is b for a, b in zip(flat, seg)), "same objects, same order")
            self.assertEqual(seg, snapshot, "segments must not be modified")
            self.assertTrue(all(g for g in groups))

    def test_empty_and_invalid(self):
        self.assertEqual(group_segments([]), [])
        for bad in (None, [{"start": 0, "end": 1}], [{"start": float("nan"), "end": 1, "text": "x"}],
                    [{"start": 2, "end": 1, "text": "x"}], [{"start": True, "end": 1, "text": "x"}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                group_segments(bad)

    def test_whisper_word_split_segments_regroup(self):
        # A 14 s unpunctuated segment split on word timestamps by the pipeline.
        try:
            from media.pipeline import normalize_segments
        except ImportError as exc:   # environment without the media dependencies
            self.skipTest(f"media pipeline dependencies missing: {exc}")
        words = "jab tak doodh sukh nahi jaata tab tak chalate rehna phir cheeni daal do".split()
        raw = [{"start": 10.0, "end": 24.0, "text": " " + " ".join(words),
                "words": [{"start": 10 + k, "end": 10.9 + k, "word": " " + w}
                          for k, w in enumerate(words)]}]
        pieces = normalize_segments(raw, duration=30)
        self.assertGreater(len(pieces), 1)
        groups = group_segments(pieces)
        self.assertEqual([s for g in groups for s in g], pieces)
        joined = [" ".join(s["text"] for s in g) for g in groups]
        self.assertEqual(" ".join(joined), " ".join(words))
        self.assertTrue(any(g[0]["start"] == 10.0 for g in groups))
        self.assertEqual(classify(joined[-1])["action"], "add")

    def test_pause_threshold_is_configurable(self):
        seg = segs([[0, 1, "ghee daal do aur"], [3.5, 4, "jeera"]])   # 2.5 s pause
        self.assertEqual(len(group_segments(seg)), 2)
        self.assertEqual(len(group_segments(seg, max_pause=3)), 1)


class Speed(unittest.TestCase):
    def test_classify_is_fast_enough_for_300s_transcripts(self):
        texts = [c["text"] for c in all_cases()] * 10
        t0 = time.perf_counter()
        for t in texts:
            classify(t)
        per = (time.perf_counter() - t0) / len(texts)
        self.assertLess(per, 0.01, f"{per * 1000:.2f} ms per instruction")


if __name__ == "__main__":
    unittest.main()
