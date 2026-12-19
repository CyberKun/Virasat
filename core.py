"""Shared boundaries between extraction, interpretation and the local API."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def fixture(name):
    return json.loads((ROOT / "contracts" / f"{name}.json").read_text(encoding="utf-8"))

def require(condition):
    if not condition:
        raise ValueError("Invalid or ungrounded result")

def words(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 2000

def validate(recipe, observations):
    require(words(recipe["title"]) and recipe["sample"] is False)
    steps = recipe["steps"]
    require(isinstance(steps, list) and 1 <= len(steps) <= 100)
    duration = observations["duration"]
    require(math.isfinite(duration) and 0 < duration <= 300)
    for label in recipe.get("measurements", []):
        require(label in observations.get("measurements", []))
        require(0 <= label["at"] < label["confirmedAt"] <= duration)
        require(all(words(label[k]) for k in ("ingredient", "amount", "unit")))
    seen = set()
    for step in steps:
        require(words(step["id"]) and step["id"] not in seen)
        seen.add(step["id"])
        require(words(step["instruction"]) and words(step["cue"]))
        for caption in step.get("captions", []):
            require(caption in observations.get("captions", []))
            require(0 <= caption["at"] < caption["confirmedAt"] <= duration)
            require(caption["confirmedAt"] - caption["at"] <= 2 and words(caption["text"]))
        if "question" in step:
            require(words(step["question"]))
        if "questionAt" in step or "questionKind" in step:
            require(words(step.get("question")) and step.get("questionKind") in ("amount", "texture", "timing", "heat"))
            require(any(e["source"] == "speech" and e["at"] == step.get("questionAt") for e in step["evidence"]))
        require(isinstance(step["evidence"], list) and step["evidence"])
        for ev in step["evidence"]:
            t = ev["at"]
            require(type(t) in (float, int) and 0 <= t <= duration and words(ev["text"]))
            if ev["source"] == "speech":
                require(any(s["start"] <= t <= s["end"] and ev["text"] in s["text"]
                            for s in observations["segments"]))
            else:
                require(ev["source"] == "visual" and any(f["at"] == t for f in observations["frames"]))
    return recipe

def validate_check(result):
    require(result["decision"] in ("proceed", "continue", "correct", "uncertain"))
    require(words(result["reason"]) and words(result["action"]))
    return result

def local_provider():
    """Only an explicitly local adapter may serve requests, even with AWS credentials."""
    try:
        from importlib import import_module
        local_pipeline = import_module("agents.local_pipeline")
    except ImportError as exc:
        raise RuntimeError("Local inference is not installed. Cloud calls are disabled.") from exc
    return local_pipeline

ANALYSIS_MODES = ("speech", "quick", "detailed", "full")


def analyze(path, workdir, *, mode="full", hindi=False):
    require(mode in ANALYSIS_MODES)
    provider = local_provider() if mode == "full" else None
    from dataclasses import replace
    from agents.ollama_local import settings
    from media.pipeline import ExtractConfig, extract
    # Apply the vision limit during motion/speech selection. Uniformly thinning
    # the resulting timeline afterwards can drop a short gesture.
    cfg = ExtractConfig.from_env()
    # Local transcription remains usable even if the Ollama configuration is invalid.
    try:
        limit = 0 if mode == "speech" else settings()["max_frames"]
    except ValueError:
        limit = 0
    budget = min(cfg.selection.budget(), max(1, limit))
    cfg = replace(cfg, selection=replace(cfg.selection, max_frames=budget))
    if mode != "full":
        cfg = replace(cfg, frame_long_side=448)
    cfg = replace(cfg, read_labels=mode in ("quick", "detailed", "full"))
    if hindi:
        from media.indic import hindi_transcriber
        observations = extract(path, workdir, config=cfg, transcriber=hindi_transcriber())
    else:
        observations = extract(path, workdir, config=cfg)
    if limit == 0:
        observations["frames"] = []
    from agents import draft
    if mode != "full":
        result = draft.build(observations, workdir, vision=mode != "speech", detailed=mode == "detailed")
        if observations.get("measurements"):
            result["measurements"] = observations["measurements"]
        if hindi:
            from agents.hindi_notes import clarify
            clarify(result, observations)
        from agents.completeness import enrich
        enrich(result, observations, hindi=hindi)
        return validate(result, observations)
    from agents.frame_budget import select_frames
    # Keep extraction broad, but pass only one speech-linked frame to local vision.
    selected = dict(observations, frames=select_frames(observations, limit=1))
    try:
        recipe = provider.build_recipe(selected, workdir)
        if selected.get("measurements"):
            recipe["measurements"] = selected["measurements"]
        return validate(recipe, selected)
    except (ValueError, RuntimeError, ImportError) as exc:
        try:
            notes = draft.build(observations, workdir, vision=False)
        except draft.NoDirections:
            raise exc
        notes["draft"] = "vision-unavailable"
        if observations.get("measurements"):
            notes["measurements"] = observations["measurements"]
        return validate(notes, observations)

def check(step, image):
    return validate_check(local_provider().assess(step, image))
