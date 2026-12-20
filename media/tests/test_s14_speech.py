"""Sprint 14 offline checks: Hindi retry selection and split quantities.

All inputs are invented sentences, synthetic arrays and fake decoders. No
model, network, media file or recording is used. Passing these checks says
nothing about real recognition accuracy.

    .\\local.ps1 -m unittest -v media.tests.test_s14_speech
"""
import copy
import unittest
from unittest.mock import patch

from media.directions import classify, group_segments, named_measurement


def segs(texts, gaps=None):
    out, t = [], 0.0
    for i, text in enumerate(texts):
        t += (gaps or [0.3] * len(texts))[i]
        out.append({"start": t, "end": t + 2.0, "text": text})
        t += 2.0
    return out


def grouped(texts, gaps=None):
    return [[s["text"] for s in g] for g in group_segments(segs(texts, gaps))]


def resolved(groups):
    return [named_measurement(" ".join(g)) for g in groups]


class RetrySelection(unittest.TestCase):
    """indic._adaptive_decode with a fake recognizer: at most one retry."""

    def run_pair(self, first, retry):
        import numpy as np
        from media import indic
        replies = [first, retry]
        with patch.object(indic, "_recognize", side_effect=replies) as rec:
            text = indic._adaptive_decode(None, np.ones(16000, dtype=np.float32), [])
        return text, rec.call_count

    def test_retry_must_not_drop_a_negation(self):
        for first, retry in (
                ("दो चम्मच घी मत डालें अभी", "दो चम्मच घी डालें अभी अब"),
                ("अभी नमक नहीं डालना है जी", "अभी नमक डालना है जी अब")):
            with self.subTest(first=first):
                text, calls = self.run_pair((first, -.6), (retry, -.3))
                self.assertEqual(text, first)
                self.assertEqual(calls, 2)

    def test_retry_must_not_change_a_number_or_unit(self):
        for first, retry in (
                ("दो चम्मच घी डालें अब", "तीन चम्मच घी डालें अब"),
                ("एक कप दूध डालें अब", "एक चम्मच दूध डालें अब"),
                ("पांच मिनट तक पकाएं जी", "छह मिनट तक पकाएं जी")):
            with self.subTest(first=first):
                text, _ = self.run_pair((first, -.6), (retry, -.3))
                self.assertEqual(text, first)

    def test_retry_that_keeps_or_adds_facts_is_still_used(self):
        cases = (
            # Fixes broken vowel signs and keeps the amount.
            ("दो चम्मच घ ी डा लें", "दो चम्मच घी डालें", -.6, -.62),
            # Higher confidence, same amount, different filler word.
            ("दो चम्मच घी डालो अब", "दो चम्मच घी डालें अब", -.6, -.3),
            # Recovers an amount the first pass did not contain.
            ("काजू डालें फिर से मिलाएं", "आठ काजू डालें फिर मिलाएं", -.6, -.3),
            # Adds a prohibition: never silently removed, may be added.
            ("अभी नमक डालना है जी", "अभी नमक मत डालना है जी", -.6, -.3),
            # "दो" after a verb is "give", not a number.
            ("नमक डाल दो फिर मिलाओ", "नमक डालदो फिर मिलाओ जी", -.6, -.3),
        )
        for first, retry, a, b in cases:
            with self.subTest(first=first):
                text, _ = self.run_pair((first, a), (retry, b))
                self.assertEqual(text, retry)

    def test_confident_or_short_first_pass_is_not_retried(self):
        for first in (("दो चम्मच घी डालें", -.2), ("घी डालें", -.9), ("", None)):
            with self.subTest(first=first):
                text, calls = self.run_pair(first, ("तीन कप दूध", -.1))
                self.assertEqual((text, calls), (first[0], 1))

    def test_lower_confidence_retry_is_ignored(self):
        text, calls = self.run_pair(("दो चम्मच घी डालें अब", -.6), ("तीन कप घी डालें अब", -.8))
        self.assertEqual((text, calls), ("दो चम्मच घी डालें अब", 2))


class Windows(unittest.TestCase):
    """_windows keeps every sample once and cuts in the quietest part."""

    def test_cut_lands_in_silence_and_covers_audio(self):
        import numpy as np
        from media.transcribe import SAMPLE_RATE, _windows
        audio = np.full(SAMPLE_RATE * 31, .5, dtype=np.float32)
        quiet = int(10.2 * SAMPLE_RATE)
        audio[quiet:quiet + 1600] = 0
        bounds = list(_windows(audio))
        self.assertEqual(bounds[0][0], 0)
        self.assertEqual(bounds[-1][1], len(audio))
        self.assertTrue(all(a[1] == b[0] for a, b in zip(bounds, bounds[1:])))
        self.assertTrue(quiet <= bounds[0][1] <= quiet + 1600)
        self.assertEqual(len(set(bounds)), len(bounds))            # no duplicate window

    def test_short_audio_is_one_window(self):
        import numpy as np
        from media.transcribe import SAMPLE_RATE, _windows
        audio = np.ones(SAMPLE_RATE * 14, dtype=np.float32)
        self.assertEqual(list(_windows(audio)), [(0, len(audio))])


class SplitQuantityJoins(unittest.TestCase):
    """An amount cut across segments joins only its own ingredient."""

    def test_amount_joins_following_ingredient(self):
        for texts in (["one and a half cups of", "flour"],
                      ["Add one and a half cups of", "flour and mix."],
                      ["डेढ़ चम्मच", "घी"], ["डेढ़ चम्मच", "घी डालें"],
                      ["do cup", "doodh"], ["do cup", "doodh daalo"],
                      ["Add two cups of", "flour if you want"]):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [texts])
                self.assertEqual(resolved(groups), [True])

    def test_records_stay_separate_and_unchanged(self):
        rows = segs(["one and a half cups of", "flour", "डेढ़ चम्मच", "घी", "do cup", "doodh"],
                    [0.3, 0.3, 3, 0.3, 3, 0.3])
        before = copy.deepcopy(rows)
        groups = group_segments(rows)
        self.assertEqual(rows, before)
        self.assertEqual(len(groups), 3)
        flat = [s for g in groups for s in g]
        self.assertTrue(all(a is b for a, b in zip(flat, rows)) and len(flat) == len(rows))

    def test_new_action_does_not_complete_an_amount(self):
        for texts in (["Add two cups of", "then stir."], ["Add two cups of", "stir the pot."],
                      ["Add two cups of", "now add the flour."], ["Add the", "stir well"]):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [[t] for t in texts])
                self.assertFalse(named_measurement(groups[0][0]))

    def test_negated_or_optional_instruction_is_separate(self):
        for texts in (["Add two cups of", "don't add flour"],
                      ["Add two cups of", "if you like, add honey"],
                      ["do cup", "agar chahe to doodh daal do"],
                      ["डेढ़ चम्मच", "अगर चाहें तो घी डालें"]):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [[t] for t in texts])
                self.assertFalse(named_measurement(groups[0][0]))
        # The prohibition itself keeps its negation.
        self.assertTrue(classify("don't add flour")["negated"])
        # A verbless amount still joins its own prohibition.
        self.assertEqual(grouped(["Abhi cheeni", "mat daalna"]), [["Abhi cheeni", "mat daalna"]])
        self.assertEqual(grouped(["do cup", "mat daalna"]), [["do cup", "mat daalna"]])

    def test_correction_does_not_complete_the_first_amount(self):
        for texts in (["Add two cups of", "no, three cups of flour"],
                      ["Add two cups of", "sorry, three cups of flour"],
                      ["डेढ़ चम्मच", "नहीं, दो चम्मच घी"],
                      ["do cup", "nahi nahi teen cup doodh"]):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [[t] for t in texts])
                self.assertFalse(named_measurement(groups[0][0]))

    def test_competing_ingredients_leave_amount_unresolved(self):
        for text in ("Add two cups of sugar or flour", "do cup cheeni aur doodh",
                     "डेढ़ चम्मच घी या तेल", "two cups of milk and water",
                     "doodh aur cheeni do cup"):
            with self.subTest(text=text):
                self.assertFalse(named_measurement(text))
        for texts in (["Add two cups of", "sugar or flour"], ["डेढ़ चम्मच", "घी या तेल"]):
            with self.subTest(texts=texts):
                self.assertEqual(resolved(grouped(texts)), [False])
        # Each amount with its own ingredient stays resolved.
        for text in ("do cup doodh aur ek chammach cheeni", "पानी दो कप, चीनी एक कप",
                     "Add two cups of flour and stir", "ek chammach lal mirch powder"):
            with self.subTest(text=text):
                self.assertTrue(named_measurement(text))

    def test_pause_and_terminal_punctuation_block_joins(self):
        self.assertEqual(grouped(["Add two cups of", "flour"], [0.3, 3.0]),
                         [["Add two cups of"], ["flour"]])
        self.assertEqual(grouped(["डेढ़ चम्मच।", "घी"]), [["डेढ़ चम्मच।"], ["घी"]])
        self.assertEqual(resolved([["Add two cups of"]]), [False])

    def test_incomplete_amount_never_borrows_nearest_ingredient(self):
        for texts, pending in ((["Add flour.", "Add two cups of"], 1),
                               (["Add two cups of", "Now add flour"], 0),
                               (["घी डालें।", "दो कप"], 1), (["doodh garam karo.", "do cup"], 1)):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [[t] for t in texts])
                self.assertFalse(named_measurement(groups[pending][0]))

    def test_repeated_additions_stay_separate(self):
        for texts in (["Add two cups of", "flour", "Add two cups of", "flour"],
                      ["डेढ़ चम्मच", "घी डालें", "डेढ़ चम्मच", "घी डालें"],
                      ["do cup", "doodh daalo", "do cup", "doodh daalo"]):
            with self.subTest(texts=texts):
                groups = grouped(texts)
                self.assertEqual(groups, [texts[:2], texts[2:]])
                self.assertEqual(resolved(groups), [True, True])


if __name__ == "__main__":
    unittest.main()
