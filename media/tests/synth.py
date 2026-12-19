"""Generate small synthetic test videos with PyAV. No recorded media is used."""
from __future__ import annotations

from fractions import Fraction
from pathlib import Path

import av
import numpy as np

AUDIO_RATE = 48000


def texture(w=160, h=120, seed=0, tint=(120, 110, 90)):
    """A fixed textured background so frames are not 'blank'."""
    rng = np.random.default_rng(seed)
    base = np.empty((h, w, 3), np.uint8)
    base[:] = tint
    blocks = rng.integers(-40, 40, size=(h // 8 + 1, w // 8 + 1, 1))
    noise = np.kron(blocks, np.ones((8, 8, 1)))[:h, :w]
    return np.clip(base.astype(int) + noise, 0, 255).astype(np.uint8)


def tone(seconds, freq=440.0, amp=0.2, rate=AUDIO_RATE):
    t = np.arange(int(seconds * rate)) / rate
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def write_video(path: Path, frame_fn, seconds: float, *, fps=10, size=(160, 120),
                audio=None, audio_offset=0.0, codec="mpeg4", fmt="mp4", video=True):
    """Write a clip. frame_fn(i, t) -> HxWx3 uint8. audio: mono float32 at 48 kHz,
    "silence", "tone" or None (no audio stream)."""
    path = Path(path)
    if isinstance(audio, str):
        audio = np.zeros(int(seconds * AUDIO_RATE), np.float32) if audio == "silence" \
            else tone(seconds)
    with av.open(str(path), "w", format=fmt) as out:
        vs = None
        if video:
            vs = out.add_stream(codec, rate=fps)
            vs.codec_context.width, vs.codec_context.height = size
            vs.codec_context.pix_fmt = "yuv420p"
            vs.codec_context.bit_rate = 3_000_000
        a_s = None
        if audio is not None:
            a_s = out.add_stream("aac" if fmt == "mp4" else "libopus", rate=AUDIO_RATE)
            a_s.codec_context.layout = "mono"
        if vs is not None:
            for i in range(int(round(seconds * fps))):
                frame = av.VideoFrame.from_ndarray(frame_fn(i, i / fps), format="rgb24")
                for p in vs.encode(frame):
                    out.mux(p)
            for p in vs.encode():
                out.mux(p)
        if a_s is not None:
            step = 1024
            start = int(round(audio_offset * AUDIO_RATE))
            for k in range(0, len(audio), step):
                chunk = audio[k:k + step]
                if len(chunk) < step:
                    chunk = np.pad(chunk, (0, step - len(chunk)))
                frame = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="fltp",
                                                   layout="mono")
                frame.sample_rate = AUDIO_RATE
                frame.pts = start + k
                frame.time_base = Fraction(1, AUDIO_RATE)
                for p in a_s.encode(frame):
                    out.mux(p)
            for p in a_s.encode():
                out.mux(p)
    return path


def static(seed=0, size=(160, 120)):
    img = texture(*size, seed=seed)
    return lambda i, t: img


def two_scenes(cut, size=(160, 120)):
    a = texture(*size, seed=1, tint=(200, 190, 170))
    b = texture(*size, seed=2, tint=(150, 60, 20))
    return lambda i, t: a if t < cut else b


def moving_square(active, size=(160, 120), seed=3):
    """Static background; a dark square moves while lo <= t < hi for (lo, hi) in active."""
    base = texture(*size, seed=seed)
    w, h = size

    def fn(i, t):
        img = base.copy()
        for lo, hi in active:
            if lo <= t < hi:
                side = h // 4
                x = int((t - lo) / (hi - lo) * (w - side))
                img[h // 3:h // 3 + side, x:x + side] = (20, 20, 200)
        return img
    return fn


def time_bar(size=(160, 120), seconds=8.0):
    """A bright vertical bar whose x position encodes time."""
    base = texture(*size, seed=4, tint=(70, 70, 70))
    w, _ = size

    def fn(i, t):
        img = base.copy()
        x = int(t / seconds * (w - 8))
        img[:, x:x + 8] = 255
        return img
    return fn


def bar_time(jpeg_path: Path, seconds=8.0, size=(160, 120)) -> float:
    """Read back the time encoded by `time_bar` from an extracted JPEG."""
    from PIL import Image
    with Image.open(jpeg_path) as im:
        img = np.asarray(im.convert("L").resize(size), dtype=np.float32)
    cols = img.mean(axis=0)
    x = float(np.flatnonzero(cols > 200).mean()) - 3.5
    return x / (size[0] - 8) * seconds
