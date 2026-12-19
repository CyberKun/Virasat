"""Video -> observations for the Virasat recipe builder.

    extract(path, workdir) -> {"duration": float,
                               "segments": [{"start", "end", "text"}],
                               "frames":   [{"at", "path"}]}

The shape matches contracts/observations.json. Times are seconds from the
start of the media, rounded to 0.01 s. Frame paths are JPEG file names
directly inside `workdir`. Segment text is the model's output, only stripped
of surrounding whitespace.

One demux pass decodes audio and video together, so the video is never held
in memory: audio is resampled to 16 kHz mono float32 (at most ~19 MB for
300 s) and video is reduced to a few kilobytes of analysis data per sample
plus one candidate JPEG on disk. After transcription, `selection.select`
picks at most 24 candidates; the rest are deleted.

Errors: ValueError for input that is not an acceptable video; RuntimeError
for missing dependencies, a missing model or a failed transcription.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
import math
import os
from pathlib import Path
import shutil
import subprocess
import uuid

from .selection import HARD_MAX_FRAMES, SelectionConfig, select
from .transcribe import SAMPLE_RATE

log = logging.getLogger(__name__)

MAX_DURATION = 300.0
# Encoders pad the last audio frame, so a 300.0 s recording can report 300.01 s.
# Up to this much overshoot is accepted and the reported duration is clamped.
DURATION_TOLERANCE = 0.5
MAX_BYTES = 200 * 1024 ** 2
MIN_SIDE, MAX_SIDE = 16, 4096
MAX_PIXELS = 4096 * 2304
MAX_FPS = 120
MAX_DECODED_FRAMES = int(MAX_DURATION * MAX_FPS)
SILENCE_RMS, SILENCE_PEAK = 1e-4, 1e-3
MAX_SEGMENT_SECONDS = 8.0
MAX_TEXT = 2000

# PyAV may expose the AV1 decoder's implementation name for WebM streams.
VIDEO_CODECS = {"h264", "hevc", "vp8", "vp9", "av1", "libdav1d", "mpeg4"}
AUDIO_CODECS = {"aac", "opus", "vorbis", "mp3", "flac", "alac", "ac3", "eac3",
                "amr_nb", "amr_wb", "pcm_s16le", "pcm_s24le", "pcm_s32le",
                "pcm_f32le", "pcm_s16be", "pcm_u8"}


@dataclass(frozen=True)
class ExtractConfig:
    selection: SelectionConfig = field(default_factory=SelectionConfig)
    frame_long_side: int = 768   # output JPEG size; enough for pan texture
    jpeg_quality: int = 85
    analysis_width: int = 128    # for sharpness and brightness
    thumb_width: int = 48        # for motion, change and duplicate tests
    read_labels: bool = False

    @classmethod
    def from_env(cls) -> "ExtractConfig":
        try:
            side = int(os.environ.get("VIRASAT_FRAME_SIZE", cls.frame_long_side))
            count = int(os.environ.get("VIRASAT_MAX_FRAMES", HARD_MAX_FRAMES))
        except ValueError as exc:
            raise RuntimeError("VIRASAT_FRAME_SIZE and VIRASAT_MAX_FRAMES must be integers") from exc
        return cls(selection=SelectionConfig(max_frames=max(1, min(HARD_MAX_FRAMES, count))),
                   frame_long_side=max(160, min(1920, side)))


def _import_runtime():
    try:
        import av
        import numpy as np
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Media dependencies missing. Install media/requirements.txt "
                           "(see docs/dev-log/media/HANDOFF.md).") from exc
    return av, np, Image


# ---------------------------------------------------------------- validation

def _sniff_format(path: Path) -> str:
    """Pick the demuxer from the file's magic bytes.

    The upload has no trustworthy extension. Restricting FFmpeg to the MP4/MOV
    and Matroska/WebM demuxers stops it from probing text formats such as
    playlists that can reference other files or URLs.
    """
    with path.open("rb") as fh:
        head = fh.read(12)
    if head[:4] == b"\x1a\x45\xdf\xa3":
        return "matroska"
    if len(head) >= 8 and head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
        return "mov"
    raise ValueError("Not an MP4, MOV or WebM file")


def _check_input(path: Path, workdir: Path) -> tuple[Path, Path]:
    path, workdir = Path(path), Path(workdir)
    if not workdir.is_dir():
        raise ValueError("workdir must be an existing directory")
    if not path.is_file():
        raise ValueError("Input video does not exist")
    size = path.stat().st_size
    if size == 0 or size > MAX_BYTES:
        raise ValueError("Input video is empty or larger than 200 MiB")
    return path, workdir.resolve()


def _stream_time(value, base):
    return None if value is None or base is None else float(value * base)


# ------------------------------------------------------------------ decoding

class _VideoSampler:
    """Turns decoded frames into analysis samples and candidate JPEGs."""

    def __init__(self, np, Image, stream, config: ExtractConfig, interval: float, folder: Path):
        self.np, self.Image, self.config = np, Image, config
        self.interval, self.folder = interval, folder
        self.next_t = 0.0
        self.times, self.thumbs, self.sharp, self.eligible, self.files = [], [], [], [], []
        self.rotation = None
        self.ocr_samples = []
        self.large_samples = []
        self.ocr_binary = None
        if config.read_labels:
            from .measurements import executable
            self.ocr_binary = executable()
        self.decoded = 0
        self.last_time = 0.0
        self.fps = float(stream.average_rate) if stream.average_rate else 30.0

    def _sizes(self, w, h, quarter_turns):
        dw, dh = (h, w) if quarter_turns % 2 else (w, h)   # displayed size
        def fit(long_side):
            scale = min(1.0, long_side / max(dw, dh))
            ow, oh = max(2, round(dw * scale / 2) * 2), max(2, round(dh * scale / 2) * 2)
            return (oh, ow) if quarter_turns % 2 else (ow, oh)  # pre-rotation size
        aw = self.config.analysis_width
        analysis = (aw, max(2, round(aw * dh / dw))) if quarter_turns % 2 == 0 else \
            (max(2, round(aw * dh / dw)), aw)
        tw = self.config.thumb_width
        thumb = (tw, max(2, round(tw * dh / dw))) if quarter_turns % 2 == 0 else \
            (max(2, round(tw * dh / dw)), tw)
        return fit(self.config.frame_long_side), analysis, thumb

    def add(self, frame, t: float):
        np = self.np
        self.decoded += 1
        if self.decoded > MAX_DECODED_FRAMES:
            raise ValueError("Video has too many frames")
        if t > MAX_DURATION + DURATION_TOLERANCE:
            raise ValueError("Video is longer than 300 seconds")
        self.last_time = max(self.last_time, t)
        if t + 1e-6 < self.next_t:
            return
        while self.next_t <= t + 1e-6:
            self.next_t += self.interval
        if self.rotation is None:
            # Phone clips store orientation as a display matrix; apply it.
            self.rotation = round(getattr(frame, "rotation", 0) / 90) % 4
            self.out_size, self.an_size, self.th_size = self._sizes(
                frame.width, frame.height, self.rotation)
        k = self.rotation
        if self.ocr_binary and len(self.large_samples) < 360:
            from .measurements import large_strip, text_strip
            # Inspect lower thirds before frame selection. Brief captions often
            # occur on static shots discarded by the motion selector.
            width, height = (frame.height, frame.width) if k % 2 else (frame.width, frame.height)
            if height <= 2 * width:
                h = max(80, round(960 * height / width))
                dims = (h, 960) if k % 2 else (960, h)
                rgb = frame.reformat(*dims, format="rgb24", interpolation="AREA").to_ndarray()
                band = self.Image.fromarray(np.rot90(rgb, k)[-h//5:]).convert("L")
                large = large_strip(band)
                if large is not None:
                    self.large_samples.append((round(t, 2), large))
                strip = text_strip(band) if len(self.ocr_samples) < 120 else None
                if strip is not None:
                    self.ocr_samples.append((round(t, 2), strip))
        big = frame.reformat(*self.out_size, format="rgb24", interpolation="AREA").to_ndarray()
        small = frame.reformat(*self.an_size, format="rgb24", interpolation="AREA").to_ndarray()
        tiny = frame.reformat(*self.th_size, format="rgb24", interpolation="AREA").to_ndarray()
        if k:
            big, small, tiny = (np.ascontiguousarray(np.rot90(a, k)) for a in (big, small, tiny))
        gray = small.astype(np.float32) @ np.array([0.299, 0.587, 0.114], np.float32)
        lap = (gray[1:-1, :-2] + gray[1:-1, 2:] + gray[:-2, 1:-1] + gray[2:, 1:-1]
               - 4 * gray[1:-1, 1:-1])
        mean, std = float(gray.mean()), float(gray.std())
        at = round(t, 2)
        name = self.folder / f"frame-{round(at * 1000):06d}.jpg"
        self.Image.fromarray(big).save(name, "JPEG", quality=self.config.jpeg_quality)
        self.times.append(at)
        self.thumbs.append(tiny)
        self.sharp.append(float(lap.var()) if lap.size else 0.0)
        # Black, blank or blown-out views carry no cooking information.
        self.eligible.append(8.0 <= mean <= 250.0 and std >= 4.0)
        self.files.append(name)


def _decode(av, np, Image, path: Path, fmt: str, config: ExtractConfig, folder: Path):
    """Single demux pass. Returns (duration, audio or None, sampler)."""
    try:
        container = av.open(str(path), format=fmt, options={"protocol_whitelist": "file"})
    except (av.FFmpegError, OSError, UnicodeDecodeError) as exc:
        raise ValueError("File could not be opened as a video") from exc
    with container:
        video = next((s for s in container.streams.video
                      if not s.disposition & av.stream.Disposition.attached_pic), None)
        if video is None:
            raise ValueError("File contains no video stream")
        cc = video.codec_context
        if (cc.name not in VIDEO_CODECS) or cc.width is None:
            raise ValueError(f"Unsupported video codec {cc.name!r}")
        w, h = cc.width or 0, cc.height or 0
        if not (MIN_SIDE <= w <= MAX_SIDE and MIN_SIDE <= h <= MAX_SIDE and w * h <= MAX_PIXELS):
            raise ValueError("Unsupported video dimensions")
        audio = next(iter(container.streams.audio), None)
        if audio is not None and audio.codec_context.name not in AUDIO_CODECS:
            raise ValueError(f"Unsupported audio codec {audio.codec_context.name!r}")

        starts = [x for x in (_stream_time(s.start_time, s.time_base)
                              for s in (video, audio) if s is not None) if x is not None]
        zero = min(starts) if starts else 0.0
        reported = container.duration / 1e6 if container.duration else \
            _stream_time(video.duration, video.time_base)
        if reported is not None and reported > MAX_DURATION + DURATION_TOLERANCE:
            raise ValueError("Video is longer than 300 seconds")

        interval = config.selection.interval(reported or MAX_DURATION)
        cc.thread_type = "AUTO"
        sampler = _VideoSampler(np, Image, video, config, interval, folder)
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE) \
            if audio is not None else None
        chunks, filled = [], 0
        limit = int((MAX_DURATION + DURATION_TOLERANCE + 0.5) * SAMPLE_RATE)

        def put_audio(frames):
            nonlocal filled
            for f in frames:
                data = f.to_ndarray().reshape(-1).astype(np.float32, copy=False)
                if f.time is not None:
                    pos = round((f.time - zero) * SAMPLE_RATE)
                    if pos > filled + SAMPLE_RATE // 10:       # gap: keep timeline
                        chunks.append(np.zeros(pos - filled, np.float32))
                        filled = pos
                    elif not chunks and pos < 0:               # starts before zero
                        data = data[-pos:]
                chunks.append(data)
                filled += len(data)
                if filled > limit:
                    raise ValueError("Audio is longer than 300 seconds")

        streams = [s for s in (video, audio) if s is not None]
        try:
            for packet in container.demux(*streams):
                for frame in packet.decode():
                    if packet.stream is video:
                        t = frame.time - zero if frame.time is not None else \
                            sampler.decoded / sampler.fps
                        sampler.add(frame, max(0.0, t))
                    else:
                        put_audio(resampler.resample(frame))
            if resampler is not None:
                put_audio(resampler.resample(None))
        except av.FFmpegError as exc:
            raise ValueError("Video data could not be decoded") from exc

    if not sampler.times:
        raise ValueError("Video contains no decodable frames")
    frame_end = sampler.last_time + 1.0 / max(1.0, sampler.fps)
    audio_end = filled / SAMPLE_RATE
    duration = reported if reported else max(frame_end, audio_end)
    duration = round(min(duration, max(frame_end, audio_end, sampler.times[-1])), 2)
    if duration > MAX_DURATION + DURATION_TOLERANCE:
        raise ValueError("Video is longer than 300 seconds")
    if duration <= 0:
        raise ValueError("Video has no duration")
    duration = min(duration, MAX_DURATION)
    pcm = np.concatenate(chunks) if chunks else (np.zeros(0, np.float32) if audio else None)
    if pcm is not None:
        pcm = pcm[:int(duration * SAMPLE_RATE)]
    return duration, pcm, sampler


# ------------------------------------------------------------- speech output

def _floor2(x):
    return math.floor(x * 100 + 1e-6) / 100


def _ceil2(x):
    return math.ceil(x * 100 - 1e-6) / 100


def _split_words(words, max_seconds):
    """Group word timestamps into pieces of about `max_seconds`, preferring
    sentence punctuation as a break."""
    pieces, current = [], []
    for w in words:
        current.append(w)
        span = float(current[-1]["end"]) - float(current[0]["start"])
        text = "".join(x["word"] for x in current).strip()
        if span >= max_seconds or len(text) > MAX_TEXT - 100 or \
                (span >= 2.0 and text.endswith((".", "?", "!", "\u0964"))):
            pieces.append(current)
            current = []
    if current:
        pieces.append(current)
    return [(float(p[0]["start"]), float(p[-1]["end"]), "".join(x["word"] for x in p).strip())
            for p in pieces]


def normalize_segments(raw, duration: float) -> list[dict]:
    """Validate transcriber output and convert it to contract segments.

    Long segments are split on word timestamps so a phrase can be cited
    close to when it was said. Text is never rewritten, only stripped.
    """
    out = []
    for seg in raw:
        try:
            start, end, text = float(seg["start"]), float(seg["end"]), seg["text"]
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("Transcriber returned a malformed segment") from exc
        if not isinstance(text, str) or not (math.isfinite(start) and math.isfinite(end)) \
                or end < start:
            raise RuntimeError("Transcriber returned a malformed segment")
        if not text.strip() or start >= duration:
            continue
        words = [w for w in (seg.get("words") or []) if str(w.get("word", "")).strip()]
        if words and (end - start > MAX_SEGMENT_SECONDS or len(text.strip()) > MAX_TEXT):
            parts = _split_words(words, MAX_SEGMENT_SECONDS)
        else:
            parts = [(start, end, text.strip())]
        for s, e, t in parts:
            while t:
                piece, t = t[:MAX_TEXT], t[MAX_TEXT:].strip()
                lo = max(0.0, _floor2(s))
                hi = min(duration, max(lo, _ceil2(e)))
                out.append({"start": lo, "end": hi, "text": piece.strip()})
    out.sort(key=lambda s: (s["start"], s["end"]))
    return [s for s in out if s["text"]]


def _transcribe(np, audio, duration, transcriber):
    if audio is None or len(audio) == 0:
        return []
    rms = float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    if rms < SILENCE_RMS and float(np.max(np.abs(audio))) < SILENCE_PEAK:
        log.info("Audio is digitally silent; transcription skipped")
        return []
    if transcriber is None:
        from .transcribe import default_transcriber
        transcriber = default_transcriber()
    try:
        raw = list(transcriber(audio))
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError(f"Transcription failed: {type(exc).__name__}") from exc
    return normalize_segments(raw, duration)


# ----------------------------------------------------------------- interface

def extract(path: Path, workdir: Path, *, transcriber=None, config: ExtractConfig | None = None) -> dict:
    """Extract duration, speech segments and selected frames from a video.

    `transcriber` (optional) is a callable taking 16 kHz mono float32 audio
    and returning [{start, end, text, words?}]; tests inject stubs here. By
    default faster-whisper is loaded lazily from local files only.
    """
    av, np, Image = _import_runtime()
    path, workdir = _check_input(path, workdir)
    config = config or ExtractConfig.from_env()
    fmt = _sniff_format(path)
    folder = workdir / f".media-{uuid.uuid4().hex}"
    folder.mkdir()
    try:
        duration, audio, sampler = _decode(av, np, Image, path, fmt, config, folder)
        segments = _transcribe(np, audio, duration, transcriber)
        picks = select(sampler.times, np.stack(sampler.thumbs), sampler.sharp,
                       sampler.eligible, segments, duration, config.selection)
        labels = []
        captions = []
        if sampler.ocr_samples:
            from .measurements import scan
            try:
                labels = scan(sampler.ocr_binary, sampler.ocr_samples, captions=captions)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                log.warning("Local label reading unavailable. Continuing with spoken notes.")
        if not labels and sampler.large_samples:
            from .measurements import scan_large
            try:
                labels = scan_large(sampler.ocr_binary, sampler.large_samples)
            except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                log.warning("Large caption pass unavailable. Continuing with spoken notes.")
        indices = _label_picks(sampler, labels, picks, config.selection.budget(), segments)
        if config.read_labels and config.selection.budget() >= 4:
            indices = _action_coverage(sampler, segments, indices, config.selection.budget(), labels)
        frames = []
        for index in indices:
            src = sampler.files[index]
            dest = workdir / src.name
            if dest.resolve().parent != workdir:
                raise RuntimeError("Frame path escaped workdir")
            os.replace(src, dest)
            frames.append({"at": min(sampler.times[index], duration), "path": src.name})
        log.info("Extracted %.2fs, %d segments, %d of %d samples kept",
                 duration, len(segments), len(frames), len(sampler.times))
        result = {"duration": duration, "segments": segments, "frames": frames}
        if labels:
            result["measurements"] = labels
        if captions:
            result["captions"] = captions
        return result
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _action_coverage(sampler, segments, indices, budget, labels):
    """Use spare scene slots for distinct narrated actions, leaving label evidence intact."""
    from .directions import classify
    from .selection import thumb_distance

    actions = []
    for segment in segments:
        info = classify(segment["text"])
        if not info["negated"] and info["action"] in {"mix", "roll", "knead", "chop", "add", "pour"}:
            actions.append((info["action"], segment["start"], segment["end"]))
    kept = list(indices)
    protected = {i for i in kept if any(
        label["confirmedAt"] <= sampler.times[i] <= label["at"] + 3 for label in labels)}
    covered = set()
    pending = []
    for verb, start, end in actions:
        hits = [i for i in kept if start <= sampler.times[i] < end]
        if hits:
            covered.add(verb)
            protected.add(hits[0])
        else:
            pending.append((verb, start, end))
    # Existing non-pan scenes already require the full-resolution verifier.
    # Preserve its original call budget instead of adding costly retries.
    if covered.intersection({"roll", "knead", "chop"}):
        return kept
    # Prefer sustained movement to a cut or a static shot. Exclude the caption band.
    height = max(1, int(len(sampler.thumbs[0]) * .8))
    def motion(i):
        return thumb_distance(sampler.thumbs[i][:height], sampler.thumbs[i-1][:height])

    for _ in range(min(2, budget // 2)):
        if not pending:
            break
        candidates = []
        for verb, start, end in pending:
            for i in range(1, len(sampler.times)-1):
                at = sampler.times[i]
                if not sampler.eligible[i] or not start < at < end:
                    continue
                strength = min(motion(i), motion(i+1))
                if strength >= 2:
                    candidates.append(((verb not in covered, verb != "add", strength,
                                        sampler.sharp[i]), i, (verb, start, end)))
        if not candidates:
            break
        _, index, action = max(candidates)
        if len(kept) >= budget:
            replace = next((i for i in reversed(kept) if i not in protected), None)
            if replace is None:
                break
            kept.remove(replace)
        kept.append(index)
        protected.add(index)
        covered.add(action[0])
        pending.remove(action)
    return sorted(kept)


def _label_picks(sampler, labels, picks, budget, segments):
    """Reserve part of the budget for motion after the ingredient is introduced."""
    reserved = []
    from .directions import classify
    from .measurements import brief_pour
    from .selection import thumb_distance

    def moving(i):
        if not i:
            return False
        height = max(1, int(len(sampler.thumbs[i]) * .8))
        return thumb_distance(sampler.thumbs[i][:height], sampler.thumbs[i-1][:height]) >= 2
    additions = []
    for segment in segments if labels else ():
        info = classify(segment["text"])
        if info["action"] in ("add", "pour") and not info["negated"]:
            additions.append(segment)
    # The verifier spends at most one image per speech window. Give distinct
    # spoken additions first choice before retaining a second label in one.
    first, remaining, seen = [], [], set()
    for label in labels:
        key = next((s["start"] for s in additions if s["start"] <= label["at"] < s["end"]), None)
        if key is not None and key not in seen:
            first.append(label)
            seen.add(key)
        else:
            remaining.append(label)
    for label in first + remaining:
        if len(reserved) >= max(1, budget // 2):
            break
        start = label["at"]
        brief = next((s for s in additions if brief_pour(label, s)), None)
        if brief:
            lead = [i for i, t in enumerate(sampler.times)
                    if sampler.eligible[i] and max(brief["start"], start - .75) <= t < start and moving(i)]
            if lead:
                reserved.append(lead[-1])
                continue
        choices = [i for i, t in enumerate(sampler.times)
                   if sampler.eligible[i] and label["confirmedAt"] <= t <= start + 3 and moving(i)]
        if choices:
            reserved.append(min(choices, key=lambda i: abs(sampler.times[i] - start - 2)))
    indices = dict.fromkeys(reserved + [pick.index for pick in picks])
    return sorted(list(indices)[:min(budget, HARD_MAX_FRAMES)])
