"""Real-model tests. Opt-in only; they never download anything.

    set VIRASAT_REAL_MODEL_TEST=1
    (optional) set VIRASAT_WHISPER_MODEL=<model dir or cached name>
    (optional) set VIRASAT_REAL_VIDEO=<path to a local clip you own>
    media\\.venv\\Scripts\\python.exe -m unittest media.tests.test_real_model -v

They load the configured faster-whisper model on the CPU. Assertions check
structure and plumbing, not transcription quality.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

try:
    import av  # noqa: F401
    import numpy as np
except ImportError as exc:
    raise unittest.SkipTest(f"media dependencies not installed: {exc}")

from media.pipeline import extract
from media.tests import synth
from media.transcribe import FasterWhisperTranscriber, WhisperConfig

ENABLED = os.environ.get("VIRASAT_REAL_MODEL_TEST") == "1"


def windows_tts(text: str, wav: Path) -> bool:
    """Synthesize speech with the offline Windows voice, if present."""
    if sys.platform != "win32" or not shutil.which("powershell"):
        return False
    script = ("Add-Type -AssemblyName System.Speech;"
              "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
              f"$s.SetOutputToWaveFile('{wav}');$s.Speak($env:VIRASAT_TTS_TEXT);$s.Dispose()")
    env = dict(os.environ, VIRASAT_TTS_TEXT=text)
    run = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env,
                         capture_output=True, timeout=60)
    return run.returncode == 0 and wav.is_file() and wav.stat().st_size > 1000


def read_wav_48k(wav: Path) -> np.ndarray:
    with av.open(str(wav)) as c:
        rs = av.AudioResampler(format="flt", layout="mono", rate=synth.AUDIO_RATE)
        parts = [f.to_ndarray().reshape(-1) for fr in c.decode(audio=0) for f in rs.resample(fr)]
        parts += [f.to_ndarray().reshape(-1) for f in rs.resample(None)]
    return np.concatenate(parts).astype(np.float32)


@unittest.skipUnless(ENABLED, "set VIRASAT_REAL_MODEL_TEST=1 to run real-model tests")
class RealModel(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.transcriber = FasterWhisperTranscriber(WhisperConfig.from_env())

    def test_tone_only_gives_few_or_no_segments(self):
        video = synth.write_video(self.dir / "input.video", synth.static(), 6, audio="tone")
        obs = extract(video, self.dir, transcriber=self.transcriber)
        print("\n[tone] segments:", obs["segments"])
        self.assertLessEqual(len(obs["segments"]), 2)

    def test_synthetic_english_speech(self):
        wav = self.dir / "speech.wav"
        sentence = "Add two spoons of ghee. Then wait until the milk dries."
        if not windows_tts(sentence, wav):
            self.skipTest("offline Windows speech synthesizer not available")
        speech = read_wav_48k(wav)
        audio = np.concatenate([np.zeros(2 * synth.AUDIO_RATE, np.float32), speech,
                                np.zeros(synth.AUDIO_RATE, np.float32)])
        seconds = len(audio) / synth.AUDIO_RATE
        video = synth.write_video(self.dir / "input.video", synth.moving_square([(3, 5)]),
                                  seconds, audio=audio)
        obs = extract(video, self.dir, transcriber=self.transcriber)
        print("\n[tts] segments:", obs["segments"])
        text = " ".join(s["text"] for s in obs["segments"]).lower()
        self.assertIn("ghee", text)
        self.assertGreaterEqual(obs["segments"][0]["start"], 1.5)

    def test_user_supplied_clip(self):
        path = os.environ.get("VIRASAT_REAL_VIDEO")
        if not path:
            self.skipTest("set VIRASAT_REAL_VIDEO to a local clip to run")
        shutil.copyfile(path, self.dir / "input.video")
        obs = extract(self.dir / "input.video", self.dir, transcriber=self.transcriber)
        from agents.engine import check_observations, load_frames
        check_observations(obs)
        self.assertEqual(len(load_frames(obs, self.dir, 24)), len(obs["frames"]))
        print(f"\n[clip] duration {obs['duration']}, {len(obs['segments'])} segments, "
              f"{len(obs['frames'])} frames at {[f['at'] for f in obs['frames']]}")
        self.assertLessEqual(len(obs["frames"]), 24)


if __name__ == "__main__":
    unittest.main()
