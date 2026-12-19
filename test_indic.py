"""Offline tests for opt-in Hindi recognition, no weights required."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from media import indic


class HindiRecognition(unittest.TestCase):
    def test_retries_only_uncertain_windows(self):
        import numpy as np
        samples = np.ones(16000, dtype=np.float32)
        original = "अब पानी डाल देते हैं"
        for score in (None, -.1):
            with patch.object(indic, "_recognize", return_value=(original, score)) as run:
                self.assertEqual(indic._adaptive_decode(None, samples, []), original)
                self.assertEqual(run.call_count, 1)
        better = "अब पानी डाल देंगे"
        for alternative, expected in [((better, -.2), better), ((better, -.9), original),
                                      (("अब", -.2), original), (("", None), original)]:
            with patch.object(indic, "_recognize", side_effect=[(original, -.7), alternative]) as run:
                self.assertEqual(indic._adaptive_decode(None, samples, []), expected)
                self.assertGreater(len(run.call_args.args[1]), len(samples))

    def test_close_retry_prefers_unbroken_spelling(self):
        import numpy as np
        good = "अब पानी में डाल देंगे"
        with patch.object(indic, "_recognize", side_effect=[("अब पानीी में डाल देंगे", -.55), (good, -.57)]):
            self.assertEqual(indic._adaptive_decode(None, np.ones(4000), []), good)

    def test_addition_homophone_requires_an_object(self):
        from media.directions import classify
        self.assertEqual(classify("आधा कप चीनी दाल देंगे और मिला देंगे")["action"], "add")
        self.assertNotEqual(classify("मूंग दाल देंगे")["action"], "add")
        self.assertNotEqual(classify("पानी दाल में है")["action"], "add")

    def test_ctc_blanks_and_word_boundaries(self):
        self.assertEqual(indic.decode([0, 1, 1, 3, 1, 2, 3], ["<unk>", "▁धीरे", "▁चलाएँ", "<blk>"]),
                         "धीरे धीरे चलाएँ")
        self.assertEqual(indic.decode([1, 1], ["▁दूध", "<blk>"]), "")

    def test_install_and_explicit_model_precedence(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(indic, "DIRECTORY", Path(folder)), \
                patch.dict(os.environ, {"VIRASAT_HINDI_ENGINE": "auto", "VIRASAT_HINDI_MODEL": ""}):
            self.assertIsInstance(indic.hindi_transcriber(), indic.FasterWhisperTranscriber)
            for name in indic.FILES:
                (Path(folder) / name).touch()
            self.assertIsInstance(indic.hindi_transcriber(), indic.HindiCTC)
            os.environ["VIRASAT_HINDI_MODEL"] = "custom"
            self.assertIsInstance(indic.hindi_transcriber(), indic.FasterWhisperTranscriber)
            os.environ["VIRASAT_HINDI_ENGINE"] = "ctc"
            self.assertIsInstance(indic.hindi_transcriber(), indic.HindiCTC)
            os.environ["VIRASAT_HINDI_ENGINE"] = "remote"
            with self.assertRaises(RuntimeError):
                indic.hindi_transcriber()

    def test_corrupt_files_fail_before_loading(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "sample"
            file.write_bytes(b"data")
            indic.verify(file, hashlib.sha256(b"data").hexdigest())
            with self.assertRaises(RuntimeError):
                indic.verify(file, "0" * 64)

    def test_features_match_export(self):
        import numpy as np
        features = indic.features(np.zeros(16000, dtype=np.float32))
        self.assertEqual(features.shape, (1, 80, 101))
        self.assertEqual(features.dtype, np.float16)
        self.assertTrue(np.isfinite(features).all())
