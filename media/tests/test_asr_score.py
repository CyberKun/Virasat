"""Deterministic offline tests for media/asr_score.py.

    .\\.venv\\Scripts\\python.exe -m unittest media.tests.test_asr_score

All transcripts here are short synthetic examples. The numbers they produce
test the arithmetic, not ASR accuracy.
"""
import copy
import json
import unicodedata
import unittest

from media.asr_score import align, quantities, score_transcript, word_key


def seg(start, end, text):
    return {"start": start, "end": end, "text": text}


class WordCounts(unittest.TestCase):
    def test_identical_ignoring_case_and_punctuation(self):
        ref = [seg(0, 3, "Ghee garam karo. Jeera daalo!")]
        obs = [seg(0.1, 3.2, "ghee, garam karo jeera daalo")]
        r = score_transcript(ref, obs)
        self.assertEqual((r["status"], r["wer"], r["reference_words"]), ("scored", 0.0, 5))
        self.assertEqual((r["substitutions"], r["deletions"], r["insertions"]), (0, 0, 0))

    def test_split_speech_and_shifted_boundaries(self):
        ref = [seg(10.0, 14.5, "Jab tak doodh sukh nahi jaata, tab tak chalate rehna.")]
        obs = [seg(9.6, 11.0, "jab tak doodh"), seg(11.0, 12.9, "Sukh nahi jaata tab"),
               seg(12.9, 15.0, "tak chalate rehna")]
        r = score_transcript(ref, obs)
        self.assertEqual(r["wer"], 0.0)
        self.assertEqual(r["reference_units"], 1)
        self.assertEqual(r["action_matches"], 1)
        self.assertEqual(r["missed_negations"], 0)
        self.assertEqual(r["added_negations"], 0)

    def test_merged_segments_and_unsorted_input(self):
        ref = [seg(4, 6, "phir cheeni daalo"), seg(0, 2, "ghee garam karo")]
        obs = [seg(0, 6, "Ghee garam karo phir cheeni daalo")]
        r = score_transcript(ref, obs)
        self.assertEqual(r["wer"], 0.0)
        self.assertEqual(r["reference_actions"], 2)
        self.assertEqual(r["action_matches"], 2)

    def test_list_order_is_not_used(self):
        ref = [seg(0, 2, "ghee garam karo"), seg(3, 5, "cheeni daalo")]
        obs = [seg(3, 5, "cheeni daalo"), seg(0, 2, "ghee garam karo")]
        self.assertEqual(score_transcript(ref, obs)["wer"], 0.0)

    def test_substitution_deletion_insertion_counts(self):
        ref = [seg(0, 4, "ek katori doodh daalo")]
        obs = [seg(0, 4, "ek kaatori doodh daalo na")]
        r = score_transcript(ref, obs)
        self.assertEqual((r["substitutions"], r["deletions"], r["insertions"]), (1, 0, 1))
        self.assertEqual(r["wer"], 0.5)
        self.assertEqual(r["correct"], 3)

    def test_alignment_is_deterministic(self):
        a = align(["x", "y", "x"], ["x"])
        self.assertEqual(a, align(["x", "y", "x"], ["x"]))
        self.assertEqual([op for op, _, _ in a].count("del"), 2)


class Semantics(unittest.TestCase):
    def test_missing_mat_is_a_missed_negation(self):
        ref = [seg(30, 32, "Abhi cheeni mat daalna.")]
        obs = [seg(30, 32, "Abhi cheeni daalna.")]
        r = score_transcript(ref, obs)
        self.assertEqual(r["deletions"], 1)
        self.assertEqual(r["wer"], 0.25)
        self.assertEqual((r["reference_negations"], r["missed_negations"]), (1, 1))
        self.assertEqual(r["negation_miss_rate"], 1.0)
        self.assertEqual(r["action_matches"], 1)        # still "add": that is the danger
        self.assertEqual(r["units"][0]["negated"], [True, False])

    def test_negation_split_from_its_verb_across_segments(self):
        ref = [seg(30, 31, "Abhi cheeni"), seg(31.1, 32, "mat daalna")]
        obs = [seg(30, 32, "abhi cheeni mat daalna")]
        r = score_transcript(ref, obs)
        self.assertEqual((r["reference_units"], r["reference_negations"], r["missed_negations"]),
                         (1, 1, 0))

    def test_added_negation_is_counted_separately(self):
        r = score_transcript([seg(0, 2, "cheeni daalo")], [seg(0, 2, "cheeni mat daalo")])
        self.assertEqual((r["missed_negations"], r["added_negations"]), (0, 1))
        self.assertIsNone(r["negation_miss_rate"])

    def test_changed_quantity(self):
        ref = [seg(0, 3, "do chammach ghee daalo")]
        obs = [seg(0, 3, "das chammach ghee daalo")]
        r = score_transcript(ref, obs)
        self.assertEqual(r["substitutions"], 1)
        self.assertEqual((r["reference_measurements"], r["changed_measurements"],
                          r["missed_measurements"]), (1, 1, 0))
        self.assertEqual(r["units"][0]["measurement"], "changed")

    def test_changed_unit_and_missed_quantity(self):
        r = score_transcript([seg(0, 3, "ek katori cheeni")], [seg(0, 3, "ek chammach cheeni")])
        self.assertEqual(r["changed_measurements"], 1)
        r = score_transcript([seg(0, 3, "ek chutki elaichi daalo")], [seg(0, 3, "elaichi daalo")])
        self.assertEqual((r["missed_measurements"], r["changed_measurements"]), (1, 0))

    def test_quantity_extraction(self):
        self.assertEqual(quantities("do chammach ghee daal do"), [((2.0,), "chamach")])
        self.assertEqual(quantities("ek dedh katori cheeni"), [((1.0, 1.5), "katori")])
        self.assertEqual(quantities("Add 2 cups of milk"), [((2.0,), "cup")])
        self.assertEqual(quantities("ghee daal do"), [])
        self.assertEqual(quantities("5 minute pakao"), [])

    def test_repeated_actions(self):
        ref = [seg(0, 1, "chalate raho."), seg(5, 6, "chalate raho."), seg(10, 11, "chalate raho.")]
        obs = [seg(0, 1, "chalate raho"), seg(10, 11, "chalate raho")]
        r = score_transcript(ref, obs)
        self.assertEqual((r["reference_units"], r["reference_actions"]), (3, 3))
        self.assertEqual((r["deletions"], r["action_matches"], r["action_mismatches"]), (2, 2, 1))
        self.assertEqual([u["action"][1] for u in r["units"]].count(None), 1)

    def test_wrong_action(self):
        r = score_transcript([seg(0, 2, "aata goondh lo")], [seg(0, 2, "aata bhoon lo")])
        self.assertEqual((r["action_matches"], r["action_mismatches"]), (0, 1))
        self.assertEqual(r["units"][0]["action"], ["knead", "heat"])


class EmptyAndUnavailable(unittest.TestCase):
    def test_unavailable_reference(self):
        for ref in (None, []):
            r = score_transcript(ref, [seg(0, 2, "cheeni daalo")])
            self.assertEqual(r["status"], "reference_unavailable")
            self.assertIsNone(r["wer"])
            self.assertEqual(r["insertions"], 2)
            self.assertEqual(r["reference_units"], 0)

    def test_silence_both_empty(self):
        r = score_transcript([], [])
        self.assertEqual(r["status"], "reference_unavailable")
        self.assertIsNone(r["wer"])
        self.assertEqual((r["reference_words"], r["observed_words"]), (0, 0))

    def test_reference_with_no_words(self):
        r = score_transcript([seg(0, 5, "  ...  ")], [seg(1, 2, "Thank you.")])
        self.assertEqual(r["status"], "reference_has_no_words")
        self.assertIsNone(r["wer"])
        self.assertEqual(r["insertions"], 2)

    def test_empty_output_is_not_success(self):
        ref = [seg(0, 3, "Abhi cheeni mat daalna")]
        for obs in (None, [], [seg(0, 3, "   ")], [seg(0, 3, "...")]):
            r = score_transcript(ref, obs)
            self.assertEqual(r["status"], "observed_empty")
            self.assertEqual(r["wer"], 1.0)
            self.assertEqual(r["deletions"], 4)
            self.assertEqual(r["missed_negations"], 1)
            self.assertEqual(r["action_matches"], 0)

    def test_invalid_input(self):
        for bad in ("text", [{"start": 0, "end": 1}], [seg(2, 1, "x")], [seg(float("nan"), 1, "x")],
                    [seg(-1, 1, "x")], [{"start": True, "end": 1, "text": "x"}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                score_transcript(bad, [])
            with self.assertRaises(ValueError):
                score_transcript([seg(0, 1, "x")], bad)

    def test_size_limit(self):
        with self.assertRaises(ValueError):
            score_transcript([seg(0, 300, "a " * 3001)], [])


class ScriptsAndUnicode(unittest.TestCase):
    def test_combining_marks_and_nukta(self):
        ref = [seg(0, 3, "थोड़ा सा घी डाल दो।")]
        variants = (unicodedata.normalize("NFD", ref[0]["text"]),
                    "थो\u095cा सा घी डाल दो",          # precomposed ड़
                    "थोडा सा घी डाल दो",                # nukta dropped
                    "थोड़ा सा घी, डाल दो !")
        for text in variants:
            with self.subTest(text=ascii(text)):
                self.assertEqual(score_transcript(ref, [seg(0, 3, text)])["wer"], 0.0)

    def test_scripts_are_never_transliterated(self):
        ref = [seg(0, 3, "अभी चीनी मत डालना")]
        obs = [seg(0, 3, "abhi cheeni mat daalna")]
        r = score_transcript(ref, obs)
        self.assertEqual(r["wer"], 1.0)                 # no word counted as correct
        self.assertEqual(r["substitutions"], 4)
        self.assertTrue(r["scripts"]["mismatch"])
        self.assertEqual(r["scripts"]["reference"], {"devanagari": 4})
        self.assertEqual(r["scripts"]["observed"], {"latin": 4})
        # The meaning-level checks still work, because classify reads both scripts.
        self.assertEqual((r["missed_negations"], r["action_matches"]), (0, 1))

    def test_spelling_folding_is_opt_in(self):
        ref, obs = [seg(0, 2, "cheeni daalo")], [seg(0, 2, "chini dalo")]
        self.assertEqual(score_transcript(ref, obs)["wer"], 1.0)
        folded = score_transcript(ref, obs, fold_spelling=True)
        self.assertEqual((folded["wer"], folded["fold_spelling"]), (0.0, True))

    def test_word_key(self):
        self.assertEqual(word_key("Daalo!"), "daalo")
        self.assertEqual(word_key("don't"), "dont")
        self.assertEqual(word_key("2-3"), "2-3")
        self.assertEqual(word_key("1/2,"), "1/2")
        self.assertEqual(word_key("।"), "")
        self.assertEqual(word_key("दो।"), "दो")
        self.assertEqual(word_key("“घी”"), "घी")


class Privacy(unittest.TestCase):
    def test_report_has_no_transcript_text_and_is_json_safe(self):
        ref = [seg(0, 3, "Pehle kadhai mein do chammach tel garam karo"),
               seg(3.5, 6, "Abhi cheeni mat daalna"), seg(7, 9, "अंदाज़े से नमक डाल देना")]
        obs = [seg(0, 6, "pehle karahi mein das chamach tel garam karo abhi chini daalna"),
               seg(7, 9, "अंदाजे से नमक डाल देना")]
        snap = copy.deepcopy((ref, obs))
        r = score_transcript(ref, obs)
        self.assertEqual((ref, obs), snap, "inputs must not be modified")
        blob = json.dumps(r, allow_nan=False, ensure_ascii=False)

        def strings(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    yield k
                    yield from strings(v)
            elif isinstance(x, list):
                for v in x:
                    yield from strings(v)
            elif isinstance(x, str):
                yield x
        emitted = set(strings(json.loads(blob)))
        # Only fixed keys and labels may appear; no string carries transcript text.
        allowed_values = {"scored", "latin", "devanagari", "digits", "other", "add", "heat",
                          "mix", "reduce", "pour", "knead", "roll", "chop", "matched",
                          "changed", "missed"}
        values = {s for s in emitted if s not in set(r) | set(r["units"][0]) |
                  set(r["scripts"]) | set(r["scripts"]["reference"])}
        self.assertLessEqual(values, allowed_values)
        transcript = " ".join(s["text"] for s in ref + obs)
        for s in emitted:
            if len(s) > 3 and s not in allowed_values:
                self.assertNotIn(s, transcript)
        self.assertEqual(json.loads(blob)["reference_units"], len(r["units"]))


if __name__ == "__main__":
    unittest.main()
