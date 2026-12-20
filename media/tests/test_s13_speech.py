"""Sprint 13 offline checks: spoken quantities, OCR labels and Hindi windows.

All inputs are invented sentences, synthetic arrays and fake decoders. No
model, network, media file or recording is used. Passing these checks says
nothing about real recognition accuracy.

    .\\local.ps1 -m unittest -v media.tests.test_s13_speech
"""
import copy
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from media.directions import amount_fragment, classify, group_segments, named_measurement, tokens
from media.measurements import confirmed, parse_label


def segs(texts, gaps=None):
    out, t = [], 0.0
    for i, text in enumerate(texts):
        t += (gaps or [0.3] * len(texts))[i]
        out.append({"start": t, "end": t + 2.0, "text": text})
        t += 2.0
    return out


def grouped(texts, gaps=None):
    return [[s["text"] for s in g] for g in group_segments(segs(texts, gaps))]


class SpokenQuantity(unittest.TestCase):
    """Quantity value and unit recognition in one utterance."""

    def test_digits_are_not_folded_as_spelling(self):
        # Spelling folding collapsed doubled letters and also doubled digits,
        # so 200 became 20 and 1½ became 1/2.
        self.assertIn("200", tokens("200 gram paneer"))
        self.assertIn("200", tokens("२०० ग्राम पनीर"))
        self.assertIn("11", tokens("11 kaju"))
        self.assertEqual(tokens("1½ कप दूध")[:2], ["1", "1/2"])
        self.assertEqual(tokens("½ कप")[0], "1/2")

    def test_exact_amounts_stay_exact(self):
        for text in ("½ कप दूध डालें", "1½ कप दूध डालें", "1 1/2 cup milk", "१ १/२ कप दूध",
                     "आधा कप चीनी डालें", "डेढ़ कप पानी डालें", "dedh cup paani", "ढाई कप आटा",
                     "एक चम्मच घी डालें", "ek chammach ghee daalo", "do tbsp oil daalo",
                     "aadha teaspoon haldi", "200 gram paneer", "२०० ग्राम पनीर",
                     "सौ ग्राम पनीर", "ढाई सौ ग्राम पनीर", "do sau gram paneer", "बारह काजू"):
            with self.subTest(text=text):
                info = classify(text)
                self.assertTrue(info["measurement"])
                self.assertFalse(info["vague"])

    def test_ranges_are_kept_as_ranges(self):
        for text in ("150-200 ग्राम पनीर", "2½-3 कप पानी", "८–१० काजू डालें", "8-10 kaju daal do",
                     "दस से बारह काजू", "10 se 12 kaju", "8 से 10 काजू", "डेढ़ से दो कप पानी",
                     "2 se 3 chammach", "एक-दो चम्मच"):
            with self.subTest(text=text):
                info = classify(text)
                self.assertTrue(info["vague"])
                self.assertTrue(info["measurement"])

    def test_duration_is_not_quantity(self):
        for text in ("5 minute pakao", "पांच मिनट पकाएं", "10-15 minute pakao", "दो से तीन मिनट",
                     "दो सीटी आने दें", "बारह मिनट पकाएं", "thodi der pakao"):
            with self.subTest(text=text):
                info = classify(text)
                self.assertFalse(info["measurement"])
                self.assertFalse(info["vague"])

    def test_vague_amount_is_not_exact(self):
        for text in ("thoda sa namak daalo", "थोड़ा सा नमक", "namak swaad anusaar"):
            with self.subTest(text=text):
                info = classify(text)
                self.assertTrue(info["vague"])
                self.assertFalse(info["measurement"])
        # A vague and an exact amount in one quote: both facts survive.
        info = classify("थोड़ा सा घी और एक चम्मच तेल")
        self.assertTrue(info["vague"] and info["measurement"])
        self.assertTrue(amount_fragment("थोड़ा सा नमक"))
        self.assertFalse(amount_fragment("एक चम्मच नमक"))

    def test_add_verb_and_lentil_noun(self):
        self.assertEqual(classify("मूंग दाल डालें")["action"], "add")
        self.assertTrue(classify("दो कप दाल डालें")["measurement"])
        self.assertEqual(classify("ek chammach daal do")["action"], "add")


class IngredientLink(unittest.TestCase):
    """named_measurement: every amount has an ingredient, never a guessed one."""

    def test_named_after_household_size_or_modifier(self):
        for text in ("एक बड़ा चम्मच घी डालें", "aadha chhota chammach haldi",
                     "ek chammach lal mirch powder", "दो चम्मच लाल मिर्च पाउडर",
                     "1 chammach shahad optional hai", "do chammach malai",
                     "half teaspoon turmeric", "agar chahe to ek chammach shahad"):
            with self.subTest(text=text):
                self.assertTrue(named_measurement(text))

    def test_named_before_the_amount(self):
        for text in ("चीनी एक कप डालें", "namak ek chammach daalo", "पानी दो कप, चीनी एक कप",
                     "मूंग दाल एक कप"):
            with self.subTest(text=text):
                self.assertTrue(named_measurement(text))

    def test_unpaired_amounts_stay_unresolved(self):
        for text in ("Add two cups of rice and one spoon.", "दो कप दूध एक चम्मच डालें",
                     "एक चम्मच तेल डालें, फिर दो चम्मच", "नमक डालें, फिर दो चम्मच",
                     "do chammach", "एक कप", "100 gram",
                     # डाल heard or written as दाल is a verb here, not lentils.
                     "ek chammach daal do", "एक चम्मच दाल देंगे", "ek chammach daal dena"):
            with self.subTest(text=text):
                self.assertFalse(named_measurement(text))

    def test_lentils_named_by_amount_stay_lentils(self):
        for text in ("do cup daal", "ek cup dal daal do", "दो कप दाल डालें", "एक कप मूंग दाल"):
            with self.subTest(text=text):
                self.assertTrue(named_measurement(text))


class AdjacentSegments(unittest.TestCase):
    """Grouping keeps the caller's segments, timing and order."""

    def test_split_amount_joins_its_ingredient(self):
        for texts in (["एक चम्मच", "घी डालें"], ["आधा", "कप चीनी डालें"], ["डेढ़", "कप पानी डालें"],
                      ["8 से 10", "काजू डालें"], ["ek", "chammach ghee"],
                      ["agar chahe to", "ek chammach shahad daal sakte hain"]):
            with self.subTest(texts=texts):
                self.assertEqual(grouped(texts), [texts])

    def test_separate_additions_stay_separate(self):
        cases = [
            (["एक चम्मच तेल डालें", "एक चम्मच तेल और डालें"], None),
            (["एक चम्मच तेल डालें", "एक चम्मच तेल डालें"], [0.3, 3.0]),
            (["दो कप पानी डालें", "आधा कप दूध डालें"], None),
            (["1 चम्मच तेल", "फिर 2 चम्मच घी डालें"], None),
            (["ek chammach namak", "do chammach cheeni"], [0.3, 2.5]),
        ]
        for texts, gaps in cases:
            with self.subTest(texts=texts):
                self.assertEqual(grouped(texts, gaps), [[t] for t in texts])

    def test_closed_sentence_leaves_trailing_amount_unresolved(self):
        groups = grouped(["घी डालें।", "एक चम्मच"])
        self.assertEqual(groups, [["घी डालें।"], ["एक चम्मच"]])
        self.assertFalse(named_measurement(groups[1][0]))

    def test_transcript_and_timing_are_immutable(self):
        rows = segs(["ek", "chammach ghee", "1½ कप दूध", "150-200 ग्राम पनीर", "8–10 काजू"])
        before = copy.deepcopy(rows)
        groups = group_segments(rows)
        for row in rows:
            classify(row["text"])
            named_measurement(row["text"])
        self.assertEqual(rows, before)
        self.assertEqual([s for g in groups for s in g], rows)
        self.assertTrue(all(a is b for a, b in zip([s for g in groups for s in g], rows)))


class OcrLabels(unittest.TestCase):

    def test_ranges_with_units(self):
        for line, amount in (("Sugar - 1-2 tbsp", "1-2"), ("1–2 tsp sugar", "1-2"),
                             ("Add 1 - 2 tsp sugar", "1-2"), ("8-10 cashews", "8-10")):
            with self.subTest(line=line):
                self.assertEqual(parse_label(line)["amount"], amount)
        for line in ("2-1 tsp sugar", "1-1 tsp sugar", "5-7 minutes", "Cook for 5-7 minutes",
                     "1-2 tsp sugar or salt"):
            with self.subTest(line=line):
                self.assertIsNone(parse_label(line))

    def test_mixed_fraction(self):
        for line in ("1½ tsp ghee", "Ghee - 1 ½ tbsp", "Ghee - 1½ tbsp"):
            with self.subTest(line=line):
                self.assertEqual(parse_label(line)["amount"], "1½")
        self.assertEqual(parse_label("Ghee – 1 1/2 tbsp")["amount"], "1 1/2")

    def test_optional_label_is_kept(self):
        for line in ("Honey - 1 tsp (optional)", "Honey - 1 tsp optional", "1 tsp honey (optional)",
                     "Honey (optional) - 1 tsp"):
            with self.subTest(line=line):
                label = parse_label(line)
                self.assertEqual((label["amount"], label["unit"]), ("1", "tsp"))
                self.assertIn("(optional)", label["ingredient"].casefold())

    def test_negated_or_conditional_labels_are_not_ingredients(self):
        for text in ("1 tbsp no sugar", "1 tsp do not add salt", "Skip oil - 1 tsp",
                     "2 tbsp cream if needed", "1 cup milk without sugar"):
            with self.subTest(text=text):
                self.assertIsNone(parse_label(text))

    def test_unrelated_numeric_overlays(self):
        for line in ("Protein - 20 g", "Fat - 10 g", "Calories - 250 g", "Subscribe - 100 g",
                     "Total - 500 g", "Episode - 2 cups", "Price - 200 g", "Net wt - 200 g",
                     "Day - 2 cups", "Carbs: 30 g", "Serves 4", "1080 g"):
            with self.subTest(line=line):
                self.assertIsNone(parse_label(line))
        for line in ("Kashmiri red chilli - 1 tsp", "Paneer - 200 grams", "Sugar - 1/2 cup",
                     "Red chilli powder - 1/2 tsp", "2 tbsp butter"):
            with self.subTest(line=line):
                self.assertIsNotNone(parse_label(line))

    def test_confirmation_needs_two_timestamps(self):
        # Several crops of one frame share a timestamp and never confirm.
        self.assertEqual(confirmed([(4, "Sugar - 1-2 tbsp"), (4, "Sugar - 1–2 tbsp"),
                                    (4, "1-2 tbsp sugar")]), [])
        label, = confirmed([(4, "Sugar - 1-2 tbsp"), (4.5, "Sugar - 1–2 tbsp")])
        self.assertEqual((label["at"], label["confirmedAt"], label["amount"]), (4, 4.5, "1-2"))

    def test_separate_additions_and_disagreement(self):
        rows = [(6.1, "Oil - 1 tsp"), (6.6, "Oil - 1 tsp"), (8, "Oil - 1 tsp"),
                (125.6, "Oil - 1 tsp"), (126.1, "Add 1 tsp oil"),
                (130, "Honey - 1 tsp (optional)"), (130.5, "Honey - 1 tsp (optional)"),
                (140, "Ghee - 1 tbsp"), (140.5, "Ghee - 1 tsp")]
        labels = confirmed(rows)
        self.assertEqual([(l["at"], l["amount"], l["unit"]) for l in labels],
                         [(6.1, "1", "tsp"), (125.6, "1", "tsp"), (130, "1", "tsp")])
        self.assertIn("optional", labels[-1]["ingredient"].casefold())


class HindiWindows(unittest.TestCase):

    def test_punctuation_and_spacing_runs_are_not_repetition(self):
        from media.transcribe import _bad_window
        for text in ("दूध डालें....", "दूध    डालें", "दूध डालें!!!!", "Mix well....", "1000 ग्राम पनीर"):
            with self.subTest(text=text):
                self.assertFalse(_bad_window(text, None))
        for text in ("चम्मच " * 12, "...", "", "1000", "दूध, घी, चीनी"):
            with self.subTest(text=text):
                self.assertTrue(_bad_window(text, "भारतीय व्यंजन। दूध, घी, चीनी, मेवे, कप, चम्मच।"))

    def test_ctc_unknown_tokens_do_not_drop_a_window(self):
        from media import indic
        from media.transcribe import _bad_window
        tokens_ = ["▁दूध", "<unk>", "▁", "▁डालें", "<blk>"]
        text = indic.decode([0, 1, 4, 2, 1, 4, 2, 3], tokens_)
        self.assertIn("दूध", text)
        self.assertFalse(_bad_window(text, None))

    def test_whisper_hindi_windows_are_contiguous_and_bounded(self):
        import numpy as np
        from media.transcribe import SAMPLE_RATE, WhisperConfig, _hindi
        def reply(text):
            return [SimpleNamespace(text=text, no_speech_prob=.01, avg_logprob=-.2)], None
        model = Mock()
        # Window 1 echoes the prompt, then speaks. Window 2 is bad twice.
        # Window 3 ends with an ellipsis and must be kept unchanged.
        model.transcribe.side_effect = [reply("दूध, घी, चीनी"), reply("1½ कप दूध डालें"),
                                        reply("चम्मच " * 12), reply(""),
                                        reply("8–10 काजू डालें....")]
        audio = np.ones(SAMPLE_RATE * 30, dtype=np.float32)
        audio[10 * SAMPLE_RATE:10 * SAMPLE_RATE + 800] = 0
        audio[20 * SAMPLE_RATE:20 * SAMPLE_RATE + 800] = 0
        out = _hindi(model, audio, WhisperConfig())
        self.assertEqual([s["text"] for s in out], ["1½ कप दूध डालें", "8–10 काजू डालें...."])
        self.assertEqual(model.transcribe.call_count, 5)       # at most two tries per window
        self.assertEqual(out[0]["start"], 0)
        self.assertEqual(out[-1]["end"], 30)
        self.assertLess(out[0]["end"], out[1]["start"])         # dropped window leaves a gap

    def test_ctc_windows_cover_audio_once(self):
        import numpy as np
        from media import indic
        from media.transcribe import SAMPLE_RATE, WhisperConfig
        fake_ort = ModuleType("onnxruntime")
        fake_ort.SessionOptions = lambda: SimpleNamespace()
        fake_ort.InferenceSession = lambda *a, **k: object()
        texts = iter(["अब घी  डालें", "1½ कप    दूध डालें", "चम्मच " * 12])
        seen = []

        def decode(session, chunk, tokens_):
            seen.append(len(chunk))
            return next(texts)

        audio = np.ones(SAMPLE_RATE * 30, dtype=np.float32)
        with TemporaryDirectory() as folder, patch.object(indic, "DIRECTORY", Path(folder)), \
                patch.object(indic, "verify") as verify, patch.object(indic, "_adaptive_decode", decode), \
                patch.dict(sys.modules, {"onnxruntime": fake_ort}):
            (Path(folder) / "tokens.txt").write_text("▁दूध 0\n<blk> 1\n", encoding="utf8")
            out = indic.HindiCTC(WhisperConfig(cpu_threads=1))(audio)
        self.assertEqual(verify.call_count, len(indic.FILES))
        self.assertEqual(sum(seen), len(audio))                 # every sample decoded exactly once
        self.assertEqual([s["text"] for s in out], ["अब घी  डालें", "1½ कप    दूध डालें"])
        self.assertEqual(out[0]["end"], out[1]["start"])

    def test_integrity_failure_stops_before_decoding(self):
        import numpy as np
        from media import indic
        from media.transcribe import WhisperConfig
        fake_ort = ModuleType("onnxruntime")
        with patch.object(indic, "verify", side_effect=RuntimeError("Unexpected")), \
                patch.object(indic, "_adaptive_decode") as decode, \
                patch.dict(sys.modules, {"onnxruntime": fake_ort}):
            with self.assertRaises(RuntimeError):
                indic.HindiCTC(WhisperConfig(cpu_threads=1))(np.ones(16000, dtype=np.float32))
            decode.assert_not_called()


if __name__ == "__main__":
    unittest.main()
