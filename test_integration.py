"""Offline contract smoke test. Video decoding is real; model answers are fixtures."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import core
import os
from agents.tests.helpers import FakeProvider


@unittest.skipUnless(find_spec("av") and find_spec("numpy"), "requires media dependencies")
class Integration(unittest.TestCase):
    @patch.dict(os.environ, VIRASAT_MAX_FRAMES="24", VIRASAT_OLLAMA_MAX_FRAMES="6")
    def test_video_to_recipe(self):
        from media.tests.synth import texture, write_video
        from agents import local_pipeline
        from media import pipeline
        provider = FakeProvider()
        segments = core.fixture("observations")["segments"]
        with TemporaryDirectory() as d:
            folder = Path(d)
            video = folder / "input.video"
            write_video(video, lambda i, t: texture(seed=i//4), 35, fps=2, audio="tone")
            with patch.object(pipeline, "extract", wraps=pipeline.extract) as extracted, \
                 patch("media.transcribe.default_transcriber", return_value=lambda audio: segments), \
                 patch.object(local_pipeline, "_setup", return_value=(provider, 6)):
                recipe = core.analyze(video, folder)
            self.assertEqual(extracted.call_args.kwargs["config"].selection.budget(), 6)
            self.assertEqual(provider.roles(), ["observe", "compose", "verify"])
            self.assertFalse(recipe["sample"])
            self.assertTrue(any(ev["source"] == "visual" for step in recipe["steps"]
                                for ev in step["evidence"]))
