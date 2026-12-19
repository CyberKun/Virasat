from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import core
from agents import draft
from agents.hindi_notes import clarify
from agents.ollama_local import LocalModels, settings
from media.pipeline import _label_picks


class MotionNotes(TestCase):
    def setUp(self):
        self.label = dict(at=2, confirmedAt=2.7, ingredient="Milk", amount="2", unit="cups")
        self.obs = dict(duration=10, measurements=[self.label],
                        segments=[dict(start=0, end=8, text="Add milk.")],
                        frames=[dict(at=t, path="frame.jpg") for t in (2, 4, 6)])

    def test_reserve_later_frame_and_match_only_the_action(self):
        import numpy as np
        sampler = SimpleNamespace(times=[2, 4, 6], eligible=[True]*3,
                                  thumbs=[np.full((20, 20, 3), i) for i in (0, 30, 60)])
        self.assertEqual(_label_picks(sampler, [self.label], [SimpleNamespace(index=0)],
                                      1, self.obs["segments"]), [1])
        with patch.object(draft, "_observe", return_value=dict(quality="limited", visible="Pouring")):
            recipe = core.validate(draft.build(self.obs, Path(".")), self.obs)
            self.assertEqual(recipe["steps"][0]["evidence"][-1],
                             dict(source="visual", at=4, text="Pouring"))
            self.obs["segments"][0]["text"] = "Do not add milk."
            self.assertFalse(draft._moments(self.obs, draft.extract_steps(self.obs), 1))

    def test_local_motion_is_constrained_and_preflighted(self):
        from agents.brief import generate
        cfg = dict(settings(), model_id="qwen3-vl:2b", motion_only=True, think=False)
        with patch("agents.ollama_local.preflight") as check, patch("httpx.Client") as client:
            model = LocalModels(cfg)("observe")
            check.assert_called_once()
            post = client.return_value.__enter__.return_value.post
            result = post.return_value.json
            result.return_value = dict(done=True, response='"unclear"')
            frame = generate(model, "observe", "", [dict(image=dict(source=dict(bytes=b"image")))])["frames"][0]
            self.assertEqual(frame["quality"], "unusable")
            self.assertFalse(client.call_args.kwargs["trust_env"])
            self.assertFalse(client.call_args.kwargs["follow_redirects"])
            for invalid in ('"pouring two cups"', '"maybe"', 'garbage'):
                result.return_value = dict(done=True, response=invalid)
                with self.assertRaises(ValueError):
                    model.classify(b"image")

    def test_one_label_per_spoken_window_before_repeats(self):
        import numpy as np
        sampler = SimpleNamespace(times=list(range(16)), eligible=[True]*16,
                                  thumbs=[np.full((20, 20, 3), i*8) for i in range(16)])
        labels = [dict(at=t, confirmedAt=t+.5) for t in (1, 4, 9)]
        segments = [dict(start=t, end=t+7, text="Add milk.") for t in (0, 8)]
        self.assertEqual(_label_picks(sampler, labels, [], 4, segments), [3, 11])
        sampler.thumbs = [sampler.thumbs[0]] * 16
        self.assertEqual(_label_picks(sampler, labels, [], 4, segments), [])

    def test_hindi_display_preserves_quotes_and_negation(self):
        for phrase, positive in [("चीनी डाल देंगे", True), ("चीनी मत डालें", False),
                                 ("चीनी डाल देंगे ऐसा नहीं है", False)]:
            text = "अब पैन में हम " + phrase + " और इसके बाद हम आपको अगला चरण दिखाएँगे।"
            quote = dict(source="speech", at=0, text=text)
            step = dict(instruction=text, evidence=[quote.copy()], cue=draft.REPLAY)
            clarify(dict(steps=[step]), dict(segments=[dict(start=0, end=5, text=text)]))
            self.assertEqual(step["instruction"] == "चीनी डालें।", positive)
            self.assertEqual(step["evidence"], [quote])
