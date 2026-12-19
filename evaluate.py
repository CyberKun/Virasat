"""Replay licensed observations or re-extract from the four known local videos."""
import argparse
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

import core
from agents import draft

HERE = core.ROOT / "evaluation"
CLIPS = {
    "pasta-75": "88ac54633c2f9f24ddd53ab8431dce5e8dd5a1b68da78725de0cbd1f12fabd14",
    "Cooking_spaghetti": "851dc5e8e2ae63f0c6701b469fdc558de3ee504c7304a45a027d82b603baa5dd",
    "Stirring_Fried_Rice_in_a_Pan": "5184fbbf3db6590fb481c49e1b075a90d9e76b1b576902996df991af9ffdac0e",
    "smoothie": "e66cd21e83a84b4100b68e089266b6e40269df5c265f6e99c5951116a5e30090",
}


def read_clip(name, folder):
    from media.pipeline import extract, ExtractConfig
    from agents.engine import load_frames
    path = core.ROOT / "private" / (name + ".webm")
    if name == "pasta-75":
        path = core.ROOT / "web/public/laura-pasta-75.webm"
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != CLIPS[name]:
            raise ValueError(f"Unexpected input for {name}")
    cfg = ExtractConfig(frame_long_side=448)
    cfg = replace(cfg, selection=replace(cfg.selection, max_frames=6))
    start = time.monotonic()
    obs = extract(path, folder, config=cfg)
    elapsed = round(time.monotonic() - start, 2)
    if len(load_frames(obs, folder, 6)) != len(obs["frames"]):
        raise ValueError("Frame count mismatch")
    return obs, elapsed


def score(name, obs):
    try:
        notes = core.validate(draft.build(obs, Path("."), vision=False), obs)["steps"]
    except draft.NoDirections:
        notes = []
    quotes = [ev for step in notes for ev in step["evidence"]]
    if any(ev["source"] != "speech" for ev in quotes):
        raise ValueError("Speech mode produced visual evidence")
    row = dict(clip=name, seconds=obs["duration"], segments=len(obs["segments"]),
               frames=len(obs["frames"]), notes=len(notes), speech_references=len(quotes))
    if name == "pasta-75":
        lines = [step["instruction"].casefold() for step in notes]
        row["checks"] = {
            "semolina": any("semolina" in s for s in lines),
            "ratio": sum("equal parts" in s for s in lines) == 1,
            "split_quantity": any("two cups of each" in s for s in lines),
            "combine": any("combine them" in s for s in lines),
            "no_truncated_instruction": all(not s.endswith(("...", "…")) for s in lines),
        }
    else:
        row["checks"] = {"no_spoken_directions_in_fixture": not notes}
    return row


def run(decode=False):
    rows = []
    for name in CLIPS:
        if decode:
            with tempfile.TemporaryDirectory() as tmp:
                obs, seconds = read_clip(name, Path(tmp))
        else:
            obs = json.loads((HERE / (name + ".json")).read_text(encoding="utf8"))
        row = score(name, obs)
        if decode:
            row["extraction_seconds"] = seconds
        rows.append(row)
    return {"mode": "local Whisper Tiny" if decode else "saved transcript replay",
            "vision_inference": False, "clips": rows,
            "passed": all(all(row["checks"].values()) for row in rows)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--decode", action="store_true")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", VIRASAT_ALLOW_CLOUD="0",
                      VIRASAT_WHISPER_MODEL=str(core.ROOT / "media/models/faster-whisper-tiny"))
    report = run(args.decode)
    output = json.dumps(report, indent=2) + "\n"
    print(output)
    if args.save:
        (HERE / ("decode.json" if args.decode else "replay.json")).write_text(output, encoding="utf8")
    raise SystemExit(0 if report["passed"] else 1)
