"""Compare automatic and Hindi transcription against a local manual reference."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import time


def compare(path, reference):
    from media.asr_score import score_transcript
    from media.pipeline import ExtractConfig, extract
    from media.transcribe import FasterWhisperTranscriber, WhisperConfig

    if not isinstance(reference, list) or not reference:
        raise ValueError("Provide a nonempty list of manually timed speech segments.")
    if not score_transcript(reference, [])["reference_words"]:
        raise ValueError("Manual reference contains no words.")
    cfg = ExtractConfig.from_env()
    cfg = replace(cfg, selection=replace(cfg.selection, max_frames=1))
    base = replace(WhisperConfig.from_env(), initial_prompt=None)
    results = {}
    for language in (None, "hi"):
        transcriber = FasterWhisperTranscriber(replace(base, language=language))
        start = time.monotonic()
        with tempfile.TemporaryDirectory() as folder:
            obs = extract(path, Path(folder), transcriber=transcriber, config=cfg)
        seconds = round(time.monotonic() - start, 2)
        metrics = score_transcript(reference, obs["segments"])
        results[language or "auto"] = {
            "extraction_seconds": seconds,
            **{k: metrics[k] for k in ("reference_words", "observed_words", "wer",
                                       "missed_negations", "added_negations",
                                       "missed_measurements", "changed_measurements",
                                       "action_matches", "reference_actions", "scripts")},
        }
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("reference", type=Path, help="UTF-8 JSON list of start, end, text")
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text(encoding="utf-8-sig"))
    print(json.dumps(compare(args.video, reference), indent=2, allow_nan=False))
