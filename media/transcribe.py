"""Speech transcription with faster-whisper, loaded lazily on first use.

Nothing is downloaded here. The model must already exist on disk: either a
CTranslate2 model directory (see media/setup_model.py) or a model name that
is already in the local Hugging Face cache. Any problem loading or running the
model raises RuntimeError; there is no fallback transcript.

Configuration (environment variables, all optional):

  VIRASAT_WHISPER_MODEL    directory or cached model name
                           default: media/models/faster-whisper-small
  VIRASAT_WHISPER_DEVICE   default "cpu"
  VIRASAT_WHISPER_COMPUTE  default "int8"
  VIRASAT_WHISPER_THREADS  default: half the logical CPUs (at least 1)
  VIRASAT_WHISPER_LANGUAGE e.g. "hi" or "en"; default auto-detect
  VIRASAT_WHISPER_BEAM     beam size, default 5 (1 is faster)
  VIRASAT_WHISPER_PROMPT   optional initial prompt, e.g. Hinglish vocabulary
  VIRASAT_WHISPER_WORDS    "0" disables word timestamps (faster, coarser)
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from pathlib import Path
import threading

SAMPLE_RATE = 16000
MEDIA_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL_DIR = MEDIA_DIR / "models" / "faster-whisper-small"
if not (DEFAULT_MODEL_DIR / "model.bin").is_file() and (MEDIA_DIR / "models/faster-whisper-tiny/model.bin").is_file():
    DEFAULT_MODEL_DIR = MEDIA_DIR / "models/faster-whisper-tiny"


@dataclass(frozen=True)
class WhisperConfig:
    model: str = str(DEFAULT_MODEL_DIR)
    device: str = "cpu"
    compute_type: str = "int8"
    cpu_threads: int = field(default_factory=lambda: max(1, (os.cpu_count() or 2) // 2))
    language: str | None = None
    beam_size: int = 5
    initial_prompt: str | None = None
    word_timestamps: bool = True

    @classmethod
    def from_env(cls) -> "WhisperConfig":
        env = os.environ.get
        base = cls()
        try:
            threads = int(env("VIRASAT_WHISPER_THREADS", base.cpu_threads))
            beam = int(env("VIRASAT_WHISPER_BEAM", base.beam_size))
        except ValueError as exc:
            raise RuntimeError("VIRASAT_WHISPER_THREADS and VIRASAT_WHISPER_BEAM must be integers") from exc
        return cls(
            model=env("VIRASAT_WHISPER_MODEL") or base.model,
            device=env("VIRASAT_WHISPER_DEVICE") or base.device,
            compute_type=env("VIRASAT_WHISPER_COMPUTE") or base.compute_type,
            cpu_threads=max(1, threads),
            language=env("VIRASAT_WHISPER_LANGUAGE") or None,
            beam_size=max(1, beam),
            initial_prompt=env("VIRASAT_WHISPER_PROMPT") or None,
            word_timestamps=env("VIRASAT_WHISPER_WORDS", "1") != "0",
        )


_models: dict[tuple, object] = {}
_lock = threading.Lock()


def _looks_like_path(ref: str) -> bool:
    """Directories are paths; "small" or "Systran/faster-whisper-small" are
    names resolved from the local Hugging Face cache only."""
    if Path(ref).is_dir() or Path(ref).is_absolute() or ref.startswith(".") or "\\" in ref:
        return True
    return ref.count("/") > 1


def load_model(config: WhisperConfig):
    """Load (once per configuration) and return a faster_whisper.WhisperModel."""
    key = (config.model, config.device, config.compute_type, config.cpu_threads)
    with _lock:
        if key in _models:
            return _models[key]
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper is not installed. Install media/requirements.txt "
                "(see media/HANDOFF.md).") from exc
        ref = config.model
        if _looks_like_path(ref):
            folder = Path(ref)
            if not (folder / "model.bin").is_file():
                raise RuntimeError(
                    f"Whisper model not found at {folder}. Run media/setup_model.py "
                    "or set VIRASAT_WHISPER_MODEL (see media/HANDOFF.md).")
            ref = str(folder)
        try:
            model = WhisperModel(ref, device=config.device, compute_type=config.compute_type,
                                 cpu_threads=config.cpu_threads, num_workers=1,
                                 local_files_only=True)
        except Exception as exc:  # ctranslate2 / hub errors have no common base
            raise RuntimeError(f"Could not load Whisper model {config.model!r}: "
                               f"{type(exc).__name__}") from exc
        _models[key] = model
        return model


class FasterWhisperTranscriber:
    """Callable transcriber: 16 kHz mono float32 audio -> raw segment dicts.

    Each dict has start, end, text and, when enabled, words
    [{start, end, word}] with the model's own spacing.
    """

    def __init__(self, config: WhisperConfig | None = None):
        self.config = config or WhisperConfig.from_env()

    def __call__(self, audio):
        model = load_model(self.config)
        c = self.config
        try:
            segments, _info = model.transcribe(
                audio,
                language=c.language,
                task="transcribe",            # never translate; keep the spoken language
                beam_size=c.beam_size,
                vad_filter=True,              # bundled Silero VAD, skips silence
                vad_parameters={"min_silence_duration_ms": 500},
                condition_on_previous_text=False,  # limits repetition loops
                initial_prompt=c.initial_prompt,
                word_timestamps=c.word_timestamps,
            )
            out = []
            for s in segments:  # generator: decoding happens while iterating
                item = {"start": s.start, "end": s.end, "text": s.text}
                if s.words:
                    item["words"] = [{"start": w.start, "end": w.end, "word": w.word}
                                     for w in s.words]
                out.append(item)
            return out
        except Exception as exc:
            raise RuntimeError(f"Transcription failed: {type(exc).__name__}") from exc


def default_transcriber():
    return FasterWhisperTranscriber(WhisperConfig.from_env())
