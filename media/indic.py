"""Offline Hindi IndicConformer CTC. No model downloads during inference."""
import hashlib
import os
import re
from pathlib import Path

from .transcribe import FasterWhisperTranscriber, SAMPLE_RATE, _bad_window, _windows, hindi_config

DIRECTORY = Path(__file__).resolve().parent / "models" / "indic-hi"
FILES = {
    "model.onnx": ("indicconformer_stt_hi_ctc_only_fp16.onnx",
                   "e57ab560c3f7beb9bcb8e8cbc7b3448f79ca0b9483c99215e2545d29ec84e127"),
    "tokens.txt": ("tokens.txt", "ee60967630213f31951817ac8b402b92ec18cce80718a24a49b388e56672dfb2"),
}


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise RuntimeError(f"Unexpected IndicConformer file: {path.name}")


def features(audio):
    """16 kHz mono to normalized 80-channel log mel power, 10 ms stride."""
    import numpy as np
    from faster_whisper.feature_extractor import FeatureExtractor

    x = np.append(audio[:1], audio[1:] - .97 * audio[:-1])
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, 256, mode="reflect"), 512)[::160]
    power = np.abs(np.fft.rfft(frames * np.pad(np.hanning(400), 56))) ** 2
    filters = FeatureExtractor.get_mel_filters(SAMPLE_RATE, 512, n_mels=80)
    y = np.log(filters @ power.T + 2**-24)
    normalized = (y - y.mean(axis=1, keepdims=True)) / (y.std(axis=1, keepdims=True) + 1e-5)
    return normalized[None].astype(np.float16)


def decode(ids, tokens):
    # The export uses one shared vocabulary for 22 languages. Preserve global
    # IDs and CTC blanks, including a repeated symbol separated by a blank.
    parts = []
    previous = None
    for idx in ids:
        if idx != previous and idx != len(tokens) - 1:
            parts.append(tokens[idx])
        previous = idx
    return "".join(parts).replace("▁", " ").replace("<unk>", " ").strip()


def _recognize(session, chunk, tokens):
    import numpy as np
    x = features(chunk)
    scores = session.run(["logprobs"], {"audio_signal": x,
                         "length": np.array([x.shape[-1]], dtype=np.int64)})[0][0]
    ids = scores.argmax(axis=-1)
    voiced = ids != len(tokens) - 1
    confidence = float(scores[voiced].max(axis=1).mean(dtype=np.float32)) if voiced.any() else None
    return decode(ids, tokens), confidence


def _adaptive_decode(session, chunk, tokens):
    """Retry uncertain speech at a lower playback rate inside the same window."""
    import numpy as np
    text, score = _recognize(session, chunk, tokens)
    if score is None or score > -.46 or len(text.split()) < 4:
        return text
    slower = np.interp(np.arange(0, len(chunk), .85), np.arange(len(chunk)), chunk)
    other, quality = _recognize(session, slower.astype(np.float32), tokens)
    if quality is None or _bad_window(other, None) or not .75 <= len(other) / len(text) <= 1.3:
        return text
    # Count orphan marks and incompatible pairs of dependent vowels.
    def broken(value):
        return len(re.findall(r"(?:^|\s)[ा-्]|[ा-ौ][ा-ौ]|[अ-औ]्", value))
    # A higher score is not evidence for a different amount, unit or
    # prohibition. Keep the first reading when the retry would remove one.
    if _facts(text) - _facts(other):
        return text
    if quality > score or (quality >= score - .03 and broken(other) < broken(text)):
        return other
    return text


def _facts(text):
    """Counted numbers, units and negators. "डाल दो" is not the number two."""
    from collections import Counter
    from .directions import NEG_WORDS, UNITS, _is_number, _time_after, _unit_after, tokens
    words = tokens(text)
    return Counter(w for i, w in enumerate(words) if w in UNITS or w in NEG_WORDS or (
        _is_number(words, i) and (w[0].isdigit() or _unit_after(words, i) or _time_after(words, i))))


class HindiCTC:
    def __init__(self, config):
        self.config = config

    def __call__(self, audio):
        import numpy as np
        import onnxruntime as ort

        for name, (_, digest) in FILES.items():
            verify(DIRECTORY / name, digest)
        tokens = [line.split()[0] for line in (DIRECTORY / "tokens.txt").read_text("utf8").splitlines()]
        options = ort.SessionOptions()
        options.intra_op_num_threads = self.config.cpu_threads
        session = ort.InferenceSession(str(DIRECTORY / "model.onnx"), options,
                                       providers=["CPUExecutionProvider"])
        output = []
        for start, end in _windows(audio):
            chunk = audio[start:end]
            if len(chunk) < SAMPLE_RATE // 10 or np.max(np.abs(chunk)) < .001:
                continue
            text = _adaptive_decode(session, chunk, tokens)
            if not _bad_window(text, None):
                output.append(dict(start=start / SAMPLE_RATE, end=end / SAMPLE_RATE, text=text))
        return output


def hindi_transcriber():
    config = hindi_config()
    engine = os.environ.get("VIRASAT_HINDI_ENGINE", "auto")
    if engine not in ("auto", "ctc", "whisper"):
        raise RuntimeError("Choose auto, ctc or whisper for VIRASAT_HINDI_ENGINE")
    installed = all((DIRECTORY / name).is_file() for name in FILES)
    if engine == "ctc" or (engine == "auto" and installed and not os.getenv("VIRASAT_HINDI_MODEL")):
        return HindiCTC(config)
    return FasterWhisperTranscriber(config)
