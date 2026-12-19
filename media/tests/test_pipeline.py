"""Simulated tests: generated video, injected transcript stubs, no model.

Run from the repository root:
    media\\.venv\\Scripts\\python.exe -m unittest discover -s media/tests -t . -v
"""
import builtins
import json
import math
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

try:
    import av  # noqa: F401
    import numpy as np
    from PIL import Image
except ImportError as exc:  # root virtualenv without media dependencies
    raise unittest.SkipTest(f"media dependencies not installed: {exc}")

import core
from media import pipeline, transcribe
from media.pipeline import ExtractConfig, extract, normalize_segments
from media.selection import SelectionConfig, select
from media.tests import synth


class Stub:
    """Injected transcriber that records the audio it receives."""

    def __init__(self, segments):
        self.segments, self.calls = segments, []

    def __call__(self, audio):
        self.calls.append(audio)
        return self.segments


def never(audio):
    raise AssertionError("transcriber must not be called")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.video = self.dir / "input.video"

    def run_extract(self, transcriber=never, config=None):
        result = extract(self.video, self.dir, transcriber=transcriber, config=config)
        json.dumps(result, allow_nan=False)
        return result

    def assertClean(self):
        """Only the input and returned frames may remain in the workdir."""
        self.assertEqual([p for p in self.dir.iterdir() if p.name.startswith(".media-")], [])

    def frame_rgb(self, frame):
        with Image.open(self.dir / frame["path"]) as img:
            return np.asarray(img.convert("RGB"), np.float32)


class ValidExtraction(Case):
    def test_shape_and_files(self):
        fn = synth.moving_square([(4, 6)])
        synth.write_video(self.video, fn, 12, audio="tone")
        stub = Stub([{"start": 1.0, "end": 3.0, "text": " Thoda sa ghee daalo. "},
                     {"start": 7.0, "end": 9.5, "text": "अब चीनी डालो"}])
        obs = self.run_extract(stub)

        self.assertEqual(set(obs), {"duration", "segments", "frames"})
        self.assertAlmostEqual(obs["duration"], 12.0, delta=0.15)
        self.assertEqual(obs["segments"], [
            {"start": 1.0, "end": 3.0, "text": "Thoda sa ghee daalo."},
            {"start": 7.0, "end": 9.5, "text": "अब चीनी डालो"}])
        audio = stub.calls[0]
        self.assertEqual(audio.dtype, np.float32)
        self.assertEqual(audio.ndim, 1)
        self.assertAlmostEqual(len(audio) / 16000, 12.0, delta=0.2)

        frames = obs["frames"]
        self.assertTrue(1 <= len(frames) <= 24)
        ats = [f["at"] for f in frames]
        self.assertEqual(ats, sorted(set(ats)))
        names = {p.name for p in self.dir.iterdir()}
        self.assertEqual(names, {"input.video"} | {f["path"] for f in frames})
        for f in frames:
            self.assertEqual(set(f), {"at", "path"})
            self.assertEqual(Path(f["path"]).name, f["path"])
            self.assertTrue(f["path"].endswith(".jpg"))
            self.assertTrue(0 <= f["at"] <= obs["duration"])
            data = (self.dir / f["path"]).read_bytes()
            self.assertTrue(data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"))
            with Image.open(self.dir / f["path"]) as img:
                self.assertLessEqual(max(img.size), 768)
        self.assertClean()

        # The observations must support a recipe that passes the shared validator.
        recipe = {"title": "Test", "sample": False, "steps": [{
            "id": "a", "instruction": "x", "cue": "y", "evidence": [
                {"source": "speech", "at": 1.0, "text": "ghee daalo"},
                {"source": "visual", "at": frames[0]["at"], "text": "pan"}]}]}
        core.validate(recipe, obs)

    def test_webm_vp9_opus(self):
        synth.write_video(self.video, synth.moving_square([(1, 3)]), 4, audio="tone",
                          codec="libvpx-vp9", fmt="webm")
        obs = self.run_extract(Stub([{"start": 0.5, "end": 1.5, "text": "haan"}]))
        self.assertAlmostEqual(obs["duration"], 4.0, delta=0.15)
        self.assertEqual(obs["segments"][0]["text"], "haan")
        self.assertGreaterEqual(len(obs["frames"]), 1)


class InvalidInput(Case):
    def expect_invalid(self):
        with self.assertRaises(ValueError):
            self.run_extract()
        self.assertClean()

    def test_missing_file(self):
        self.expect_invalid()

    def test_empty_file(self):
        self.video.write_bytes(b"")
        self.expect_invalid()

    def test_random_bytes(self):
        self.video.write_bytes(os.urandom(4096))
        self.expect_invalid()

    def test_playlist_text_is_not_probed(self):
        self.video.write_text("#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n")
        self.expect_invalid()

    def test_truncated_mp4(self):
        synth.write_video(self.video, synth.static(), 3, audio="tone")
        self.video.write_bytes(self.video.read_bytes()[:1500])
        self.expect_invalid()

    def test_corrupted_payload(self):
        synth.write_video(self.video, synth.moving_square([(0, 3)]), 3)
        data = bytearray(self.video.read_bytes())
        start = data.find(b"mdat") + 8
        for k in range(start, min(len(data), start + 4000)):
            data[k] = 0
        self.video.write_bytes(bytes(data))
        try:
            obs = self.run_extract()
        except ValueError:
            pass  # rejected as undecodable
        else:      # FFmpeg concealed the damage; output must still be well formed
            self.assertTrue(0 < obs["duration"] <= 300 and len(obs["frames"]) <= 24)
        self.assertClean()

    def test_audio_only(self):
        synth.write_video(self.video, None, 2, audio="tone", video=False)
        self.expect_invalid()

    def test_longer_than_300_seconds(self):
        synth.write_video(self.video, synth.static(size=(32, 32)), 301, fps=1, size=(32, 32))
        self.expect_invalid()

    def test_300_seconds_with_audio_padding_is_accepted(self):
        synth.write_video(self.video, synth.static(size=(32, 32)), 300, fps=1, size=(32, 32),
                          audio=synth.tone(300.3))
        obs = self.run_extract(Stub([{"start": 299.0, "end": 300.3, "text": "bas"}]))
        self.assertEqual(obs["duration"], 300.0)
        self.assertEqual(obs["segments"][0]["end"], 300.0)

    def test_too_small(self):
        synth.write_video(self.video, lambda i, t: np.zeros((8, 8, 3), np.uint8), 1, size=(8, 8))
        self.expect_invalid()

    def test_bad_workdir(self):
        synth.write_video(self.video, synth.static(), 1)
        with self.assertRaises(ValueError):
            extract(self.video, self.dir / "missing", transcriber=never)


class AudioCases(Case):
    def test_missing_audio_stream(self):
        synth.write_video(self.video, synth.moving_square([(1, 2)]), 4, audio=None)
        obs = self.run_extract(never)
        self.assertEqual(obs["segments"], [])
        self.assertGreaterEqual(len(obs["frames"]), 1)

    def test_silent_audio_needs_no_model(self):
        synth.write_video(self.video, synth.moving_square([(1, 2)]), 4, audio="silence")
        obs = self.run_extract(never)
        self.assertEqual(obs["segments"], [])
        # Default transcriber with a missing model is never loaded for silence.
        with mock.patch.dict(os.environ, {"VIRASAT_WHISPER_MODEL": str(self.dir / "nope")}):
            obs = extract(self.video, self.dir)
        self.assertEqual(obs["segments"], [])

    def test_stub_reports_no_speech(self):
        synth.write_video(self.video, synth.static(), 3, audio="tone")
        self.assertEqual(self.run_extract(Stub([]))["segments"], [])


class FrameSelection(Case):
    def test_duplicate_frames_removed(self):
        synth.write_video(self.video, synth.static(), 20, audio="tone")
        stub = Stub([{"start": 2, "end": 4, "text": "a"}, {"start": 10, "end": 12, "text": "b"}])
        obs = self.run_extract(stub)
        self.assertEqual(len(obs["frames"]), 1)

    def test_significant_change_detected(self):
        synth.write_video(self.video, synth.two_scenes(7.0), 14)
        frames = self.run_extract()["frames"]
        means = [(f["at"], self.frame_rgb(f).mean(axis=(0, 1))) for f in frames]
        # Scene A is pale, scene B is dark orange: red >> blue.
        is_b = [m[0] - m[2] > 80 for _, m in means]
        self.assertTrue(any(not b for b in is_b))
        self.assertTrue(any(b and 7.0 <= at <= 9.1 for (at, _), b in zip(means, is_b)),
                        [(at, b) for (at, _), b in zip(means, is_b)])

    def test_silent_action_preserved(self):
        synth.write_video(self.video, synth.moving_square([(19, 21)]), 40, audio="tone")
        stub = Stub([{"start": 0, "end": 12, "text": "pehle"}, {"start": 28, "end": 40, "text": "phir"}])
        frames = self.run_extract(stub)["frames"]
        self.assertTrue(any(19 <= f["at"] <= 21.5 for f in frames), frames)

    def test_action_after_speech(self):
        synth.write_video(self.video, synth.moving_square([(7, 8)]), 15, audio="tone")
        stub = Stub([{"start": 2, "end": 4, "text": "thoda sa ghee"}])
        frames = self.run_extract(stub)["frames"]
        self.assertTrue(any(7 <= f["at"] <= 8.5 for f in frames), frames)

    def test_frame_limit(self):
        rng = np.random.default_rng(0)
        synth.write_video(self.video, lambda i, t: rng.integers(0, 256, (120, 160, 3), np.uint8),
                          60, fps=5, audio="tone")
        stub = Stub([{"start": k * 2.0, "end": k * 2.0 + 1.5, "text": f"s{k}"} for k in range(30)])
        self.assertLessEqual(len(self.run_extract(stub)["frames"]), 24)
        self.assertEqual(len(self.run_extract(
            stub, ExtractConfig(selection=SelectionConfig(max_frames=5)))["frames"]), 5)
        with mock.patch.dict(os.environ, {"VIRASAT_MAX_FRAMES": "500"}):
            self.assertLessEqual(ExtractConfig.from_env().selection.budget(), 24)


class TimestampAlignment(Case):
    def test_frame_content_matches_timestamp(self):
        synth.write_video(self.video, synth.time_bar(), 8)
        frames = self.run_extract()["frames"]
        self.assertGreater(len(frames), 3)
        for f in frames:
            self.assertAlmostEqual(synth.bar_time(self.dir / f["path"]), f["at"], delta=0.12)

    def test_audio_timeline_matches_video(self):
        audio = np.zeros(6 * synth.AUDIO_RATE, np.float32)
        audio[2 * synth.AUDIO_RATE:int(2.5 * synth.AUDIO_RATE)] = synth.tone(0.5, amp=0.5)
        synth.write_video(self.video, synth.static(), 6, audio=audio)
        stub = Stub([])
        self.run_extract(stub)
        onset = np.flatnonzero(np.abs(stub.calls[0]) > 0.1)[0] / 16000
        self.assertAlmostEqual(onset, 2.0, delta=0.06)

    def test_delayed_audio_stream(self):
        audio = np.zeros(3 * synth.AUDIO_RATE, np.float32)
        audio[int(0.5 * synth.AUDIO_RATE):synth.AUDIO_RATE] = synth.tone(0.5, amp=0.5)
        synth.write_video(self.video, synth.static(), 5, audio=audio, audio_offset=1.0)
        stub = Stub([])
        self.run_extract(stub)
        onset = np.flatnonzero(np.abs(stub.calls[0]) > 0.1)[0] / 16000
        self.assertAlmostEqual(onset, 1.5, delta=0.06)


class Dependencies(Case):
    def setUp(self):
        super().setUp()
        synth.write_video(self.video, synth.static(), 2, audio="tone")
        transcribe._models.clear()

    def block(self, name):
        real = builtins.__import__

        def fake(mod, *a, **k):
            if mod == name or mod.startswith(name + "."):
                raise ImportError(name)
            return real(mod, *a, **k)
        return mock.patch("builtins.__import__", fake)

    def test_faster_whisper_missing(self):
        model = self.dir / "model"
        model.mkdir()
        (model / "model.bin").write_bytes(b"")
        cfg = transcribe.WhisperConfig(model=str(model))
        with self.block("faster_whisper"), self.assertRaisesRegex(RuntimeError, "faster-whisper"):
            self.run_extract(transcribe.FasterWhisperTranscriber(cfg))
        self.assertClean()

    def test_model_directory_missing(self):
        with mock.patch.dict(os.environ, {"VIRASAT_WHISPER_MODEL": str(self.dir / "absent")}):
            with self.assertRaisesRegex(RuntimeError, "model not found"):
                extract(self.video, self.dir)
        self.assertClean()

    def test_uncached_model_name_never_downloads(self):
        # A model name (not a path) goes through the Hugging Face cache lookup.
        # The hub function is replaced, so no network is reached either way.
        from huggingface_hub.errors import LocalEntryNotFoundError
        for name in ("tiny", "Systran/faster-whisper-tiny"):
            transcribe._models.clear()
            with mock.patch.dict(os.environ, {"VIRASAT_WHISPER_MODEL": name}), \
                    mock.patch("huggingface_hub.snapshot_download",
                               side_effect=LocalEntryNotFoundError("not cached")) as dl:
                with self.assertRaisesRegex(RuntimeError, "Could not load Whisper model"):
                    extract(self.video, self.dir)
            self.assertTrue(dl.call_args_list)
            for call in dl.call_args_list:
                self.assertIs(call.kwargs.get("local_files_only"), True, call)
            self.assertClean()

    def test_pyav_missing(self):
        with self.block("av"), self.assertRaises(RuntimeError):
            self.run_extract()

    def test_transcriber_failure_is_not_hidden(self):
        def broken(audio):
            raise OSError("decoder crashed")
        with self.assertRaises(RuntimeError):
            self.run_extract(broken)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["input.video"])

    def test_malformed_transcript(self):
        for bad in ([{"start": math.nan, "end": 1, "text": "x"}],
                    [{"start": 2, "end": 1, "text": "x"}], [{"text": "x"}]):
            with self.assertRaises(RuntimeError):
                self.run_extract(Stub(bad))


class SegmentNormalization(unittest.TestCase):
    def test_verbatim_trim_clamp_drop(self):
        out = normalize_segments([
            {"start": -0.2, "end": 1.234, "text": "  नमस्ते, thoda sa ghee  "},
            {"start": 2, "end": 3, "text": "   "},
            {"start": 9, "end": 12, "text": "beyond end ok"},
            {"start": 11, "end": 12, "text": "after end"}], duration=10)
        self.assertEqual(out, [{"start": 0.0, "end": 1.24, "text": "नमस्ते, thoda sa ghee"},
                               {"start": 9.0, "end": 10, "text": "beyond end ok"}])

    def test_long_segment_split_on_words(self):
        words = [{"start": float(k), "end": k + 0.8, "word": f" w{k}"} for k in range(20)]
        words[4]["word"] = " ghee."
        text = "".join(w["word"] for w in words)
        out = normalize_segments([{"start": 0, "end": 19.8, "text": text, "words": words}], 30)
        self.assertGreater(len(out), 1)
        self.assertEqual(" ".join(s["text"] for s in out), text.strip())
        self.assertEqual(out[0]["text"], "w0 w1 w2 w3 ghee.")
        for s in out:
            self.assertLessEqual(s["end"] - s["start"], 9.0)


class SelectionUnit(unittest.TestCase):
    """Pure selection logic on synthetic analysis arrays."""

    def arrays(self, n=60, dt=0.5):
        times = np.arange(n) * dt
        thumbs = np.repeat(synth.texture(32, 24)[None], n, axis=0).astype(np.float32)
        return times, thumbs, np.ones(n), np.ones(n, bool)

    def test_identical_samples_give_one_frame(self):
        t, th, sh, el = self.arrays()
        self.assertEqual(len(select(t, th, sh, el, [], 30.0)), 1)

    def test_follow_pick_after_speech(self):
        t, th, sh, el = self.arrays()
        th[14:] += 30   # change at t=7.0
        picks = select(t, th, sh, el, [{"start": 2, "end": 4, "text": "x"}], 30.0)
        self.assertIn(14, [p.index for p in picks])

    def test_budget_and_blank_frames(self):
        rng = np.random.default_rng(1)
        n = 600
        th = rng.uniform(0, 255, (n, 18, 32, 3)).astype(np.float32)
        segs = [{"start": k, "end": k + 1, "text": "x"} for k in range(0, 300, 3)]
        picks = select(np.arange(n) * 0.5, th, np.ones(n), np.ones(n, bool), segs, 300.0)
        self.assertEqual(len(picks), 24)
        el = np.zeros(n, bool)
        el[100] = True
        picks = select(np.arange(n) * 0.5, th, np.ones(n), el, [], 300.0)
        self.assertEqual([p.index for p in picks], [100])


if __name__ == "__main__":
    unittest.main()
