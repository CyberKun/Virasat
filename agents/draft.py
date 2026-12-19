"""Extract narrated actions without requiring free-form model output."""
import re
from media.directions import classify, group_segments
from .engine import has_banned_claim
from .cues import spoken_cue
from .frame_budget import select_frames

REPLAY = "Replay the cook's words to confirm this instruction."


class NoDirections(ValueError):
    pass


def _spoken_action(text):
    info = classify(text)
    if info["negated"] or re.search(r"\b(unclear|stop|avoid|without|never|not|cannot|can't|don't)\b", text, re.I):
        return None
    return info["action"]


def _sentences(segments):
    """Keep exact quotes even when Whisper omits punctuation across steps."""
    for group in group_segments(segments):
        refs = []
        for seg in group:
            for part in re.split(r"(?<=[.!?\u0964])\s+", seg["text"].strip()):
                if not part:
                    continue
                refs.append(dict(source="speech", at=seg["start"], text=part))
                if part.endswith((".", "!", "?", "\u0964")):
                    yield refs
                    refs = []
        if refs:
            yield refs


def extract_steps(obs):
    steps = []
    for refs in _sentences(obs["segments"]):
        text = " ".join(x["text"] for x in refs)
        if len(text) > 320 or text.endswith(("...", "…", "?")) or has_banned_claim(text):
            continue
        info = classify(text)
        measured = info["measurement"] or re.search(r"\bequal parts\b", text, re.I)
        if not (info["action"] or measured or re.search(r"\b(start with|measure)\b", text, re.I)):
            continue
        if re.search(r"\bequal parts (?:here|there)\b", text, re.I) and any(
                "equal parts" in s["instruction"].lower() for s in steps[-2:]):
            continue
        if steps and steps[-1]["instruction"].casefold() == text.casefold():
            continue
        cue = spoken_cue(text)
        step = dict(id=f"s{len(steps)+1}", instruction=text,
                    cue=cue or REPLAY,
                    evidence=[{k:r[k] for k in ("source","at","text")} for r in refs])
        if info["negated"] and not cue:
            step["cue"] = "Listen for what to stop or avoid before continuing."
        if cue and info["vague"] and not classify(text.replace(cue, "", 1))["vague"]:
            step["question"] = "What should I look for before moving on?"
        elif info["vague"]:
            step["question"] = "How much did the cook mean here?"
        elif measured:
            step["question"] = "Which ingredients and amounts did the cook mean?"
        steps.append(step)
        if len(steps) == 30:
            break
    if not steps:
        raise NoDirections("No clear spoken cooking directions were found.")
    return steps


def build(obs, folder, *, vision=True):
    from .engine import check_observations
    check_observations(obs)
    steps = extract_steps(obs)
    recipe = dict(title="Cooking notes", sample=False, steps=steps, draft="speech")
    if not vision or not obs["frames"]:
        return recipe
    try:
        from .brief import action
        from .ollama_local import LocalModels, settings
        from .engine import load_frames
        from .strands_provider import StrandsProvider
        from io import BytesIO
        from PIL import Image
        candidates = {}
        for step in steps:
            verb = _spoken_action(step["instruction"])
            if verb not in {"mix", "pour", "knead", "roll", "chop"}:
                continue
            for ev in step["evidence"]:
                for s in obs["segments"]:
                    if ev["at"] != s["start"] or _spoken_action(ev["text"]) != verb:
                        continue
                    for frame in obs["frames"]:
                        if s["start"] <= frame["at"] <= s["end"]:
                            candidates.setdefault(frame["at"], (step, verb))
        eligible = [f for f in obs["frames"] if f["at"] in candidates]
        selected = select_frames(dict(obs, frames=eligible), limit=1)
        if not selected:
            return recipe
        frame = selected[0]
        step, verb = candidates[frame["at"]]
        loaded = load_frames({"frames":[frame]}, folder, 1)
        if not loaded:
            return recipe
        with Image.open(BytesIO(loaded[0]["bytes"])) as im:
            im.thumbnail((280,180))
            buf = BytesIO()
            im.save(buf, "JPEG")
        cfg = dict(settings(), num_ctx=4096, timeout=90)
        observer = StrandsProvider(LocalModels(cfg), mode="native", brief=True, deadline=90)
        result = observer("observe", "", [{"image":{"format":"jpeg","source":{"bytes":buf.getvalue()}}}])
        note = result["frames"][0]
        visible = note["visible"].strip()
        if (note["quality"] != "unusable" and len(visible) <= 180
                and action(visible) == verb and not has_banned_claim(visible)):
            step["evidence"].append(dict(source="visual", at=frame["at"], text=visible))
            if step["cue"] == REPLAY:
                step["cue"] = "A nearby frame also suggests this action. Check the video for the stopping point."
            recipe["draft"] = "matched"
    except (RuntimeError, ValueError, ImportError, OSError, KeyError, IndexError):
        recipe["draft"] = "vision-unavailable"
    return recipe
