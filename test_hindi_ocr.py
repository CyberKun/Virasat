"""Offline checks for the Hindi upload option and on-screen text evidence."""
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np

import core
from media.measurements import confirmed, parse_label
from media.transcribe import SAMPLE_RATE, WhisperConfig, _hindi, _windows


class LabelTests(unittest.TestCase):
    def test_count_range_preserves_both_ends(self):
        label, = confirmed([(1, "grinding 8 -10 kaju"), (1.6, "grinding 8–10 Kaju")])
        self.assertEqual((label["amount"], label["unit"]), ("8-10", "count"))
        for invalid in ("10-8 kaju", "8-8 almonds", "0-8 dates", "5-7 minutes", "8-10 kaju or dates"):
            self.assertIsNone(parse_label(invalid))

    def test_second_line_still_needs_two_frames(self):
        from media.measurements import scan_large
        samples = [(t, (None, None, None, None, object())) for t in (1, 2)]
        for endings, count in [(["8-10 almonds", "8-12 almonds"], 0), (["8-10 almonds"] * 2, 1)]:
            with patch("media.measurements.read_batch", side_effect=[["soaking", "grinding"], endings]):
                self.assertEqual(len(scan_large("mock", samples)), count)

    def test_bad_ocr_does_not_lose_speech_or_frames(self):
        from media.tests.synth import texture, write_video
        from media.pipeline import extract, ExtractConfig
        with TemporaryDirectory() as folder, patch("media.measurements.executable", return_value="mock"), \
                patch("media.measurements.text_strip", return_value=object()), \
                patch("media.measurements.scan", side_effect=OSError("unavailable")) as scan:
            path = Path(folder) / "short.mp4"
            write_video(path, lambda i, t: texture(), 2, audio="tone")
            obs = extract(path, Path(folder), config=ExtractConfig(read_labels=True),
                          transcriber=lambda a: [dict(start=0, end=1, text="Pour milk.")])
            scan.assert_called_once()
            self.assertNotIn("measurements", obs)
            self.assertTrue(obs["frames"])
            self.assertEqual(obs["segments"][0]["text"], "Pour milk.")

    def test_amount_formats_and_units(self):
        for line, expected in (
            ("Sugar - 1/2 cup |", ("Sugar", "1/2", "cup")),
            ("Add 2 cups of milk", ("milk", "2", "cups")),
            ("Ghee – 1 1/2 tbsp", ("Ghee", "1 1/2", "tbsp")),
            ("Add 1/4 cup of khoya/ mawa", ("khoya/ mawa", "1/4", "cup")),
            ("Flour: 250g", ("Flour", "250", "g")),
        ):
            with self.subTest(line=line):
                self.assertEqual(tuple(parse_label(line).values()), expected)
        for line in ("Boil for 10 minutes", "Milk - 1/0 cup", "Mix well", "Add 0 ml water",
                     "Oil - 3 thsp", "Sugar - 1 tsp?", "Add raisins", "2 cups", "0/2 cup oil", "1 tsp sugar or salt", "2 cups rice and lentils"):
            self.assertIsNone(parse_label(line))

    def test_large_caption_alternates_must_agree_across_frames(self):
        from media.measurements import scan_large
        with patch("media.measurements.read_batch", side_effect=[
                ["200 grams paneer"], ["200 grams paneer"]]):
            self.assertEqual(scan_large("mock", [(1, (None, None))]), [])
        with patch("media.measurements.read_batch", side_effect=[
                ["200 grams paneer", "200 ???"], ["200 grams paneer", "200 grams paneer"]]):
            label, = scan_large("mock", [(1, (None, None)), (2, (None, None))])
            self.assertEqual((label["ingredient"], label["confirmedAt"]), ("paneer", 2))

    def test_counted_food_and_pan_suffix(self):
        self.assertEqual(parse_label("Add 3 chopped tomatoes")["unit"], "count")
        self.assertEqual(parse_label("Add 1 teaspoon oil to the pan")["ingredient"], "oil")
        for line in ["Add 2 chopped minutes", "3 chopped things", "2 tablespoon cream (optional"]:
            self.assertIsNone(parse_label(line))

    def test_two_distinct_frames_and_separate_additions(self):
        readings = confirmed([(1, "Add 4 tbsp ghee"), (1, "Add 4 tbsp ghee"),
                              (2, "Add 2 tbsp ghee"), (6, "Add 4 tbsp ghee"),
                              (7, "Add 4 tbsp ghee"), (8, "Add 4 tbsp ghee"),
                              (35, "Add 2 tbsp ghee"), (36, "Add 2 tbsp ghee")])
        self.assertEqual([(r["amount"], r["at"], r["confirmedAt"]) for r in readings],
                         [("4", 6, 7), ("2", 35, 36)])

    def test_api_keeps_labels_out_of_transcript_and_vision(self):
        labels = confirmed([(1, "Oil - 1 tsp"), (1.5, "Oil - 1 tsp")])
        obs = dict(segments=[dict(start=0, end=2, text="Add some oil.")], frames=[],
                   duration=3, measurements=labels)
        with patch("media.pipeline.extract", return_value=obs) as extract:
            result = core.analyze(None, Path("."), mode="quick", hindi=True)
        self.assertTrue(extract.call_args.kwargs["config"].read_labels)
        self.assertEqual(extract.call_args.kwargs["transcriber"].config.language, "hi")
        self.assertEqual(result["measurements"], labels)
        self.assertEqual(result["steps"][0]["instruction"], "Add some oil.")
        self.assertEqual(result["draft"], "speech")
        with self.assertRaises(ValueError):
            core.validate(dict(result, measurements=[dict(labels[0], amount="3")]), obs)


class HindiTests(unittest.TestCase):
    def test_caption_preserves_spoken_action_and_counts(self):
        from agents.hindi_notes import clarify
        text = "टमाटर गल गए हैं अब इन्हें थोड़ा ठंडा कर लेंगे और फिर इनका पेस्ट बनाएंगे"
        speech = dict(source="speech", at=0, text=text)
        step = dict(instruction=text, evidence=[speech], cue="Replay")
        label = dict(at=1, ingredient="chopped tomatoes", amount="3", unit="count")
        clarify(dict(steps=[step]), dict(segments=[dict(start=0, end=3)], measurements=[label]))
        self.assertIn(text, step["instruction"])
        self.assertIn("3 कटे हुए टमाटर", step["instruction"])
        self.assertEqual(speech["text"], text)

    def test_windows_cover_all_samples_and_respect_pauses(self):
        a = np.ones(SAMPLE_RATE * 32, dtype=np.float32)
        a[9*SAMPLE_RATE:10*SAMPLE_RATE] = 0
        bounds = list(_windows(a))
        self.assertEqual((bounds[0][0], bounds[-1][1]), (0, len(a)))
        self.assertTrue(9*SAMPLE_RATE <= bounds[0][1] <= 10*SAMPLE_RATE)
        for i, (start, end) in enumerate(bounds):
            self.assertLessEqual(end - start, 14*SAMPLE_RATE)
            if i:
                self.assertEqual(start, bounds[i-1][1])

    def test_retry_prompt_echo_preserves_timing(self):
        def reply(text):
            return [SimpleNamespace(text=text, no_speech_prob=.01, avg_logprob=-.2)], None
        model = Mock()
        model.transcribe.side_effect = [reply("दूध, चीनी, घी"), reply("दूध डालें।"), reply("Mix well.")]
        a = np.ones(SAMPLE_RATE * 17, dtype=np.float32)
        segments = _hindi(model, a, WhisperConfig())
        self.assertEqual([s["text"] for s in segments], ["दूध डालें।", "Mix well."])
        self.assertEqual(segments[0]["end"], segments[1]["start"])
        self.assertEqual(segments[-1]["end"], 17)
        self.assertIsNone(model.transcribe.call_args_list[1].kwargs["initial_prompt"])

    def test_abstain_on_repeated_output_and_silence(self):
        model = Mock()
        model.transcribe.return_value = [SimpleNamespace(
            text="चम्मच " * 12, no_speech_prob=.01, avg_logprob=-.2)], None
        self.assertEqual(_hindi(model, np.zeros(SAMPLE_RATE), WhisperConfig()), [])
        model.transcribe.assert_not_called()
        self.assertEqual(_hindi(model, np.ones(SAMPLE_RATE), WhisperConfig()), [])
        self.assertEqual(model.transcribe.call_count, 2)
