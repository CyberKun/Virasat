"""Extract narrated actions without requiring free-form model output."""
import re
from time import monotonic
from media.directions import amount_fragment, classify, group_segments, named_measurement
from .engine import has_banned_claim
from .cues import spoken_cue
from .frame_budget import ACTION_WEIGHT, ranked_moments

REPLAY = "Replay the cook's words to confirm this instruction."
ACTION_REVIEW = "A nearby frame also suggests this action. Check the video for the stopping point."
STOP_REVIEW = "Listen for what to stop or avoid before continuing."


class NoDirections(ValueError):
    pass


def _spoken_action(text):
    info = classify(text)
    if info["negated"] or re.search(r"\b(unclear|stop|avoid|without|never|not|cannot|can't|don't)\b", text, re.I):
        return None
    return info["action"]


def _sentences(segments):
    """Keep exact quotes even when Whisper omits punctuation across steps."""
    # Steps follow the recording. A stable sort keeps equal starts in order.
    for group in group_segments(sorted(segments, key=lambda s: s["start"])):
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


def _instruction_groups(segments):
    """Keep long Hindi directions at their recorded window boundaries.

    Only divide oversized groups of independent windows. A prohibition,
    question or unsafe statement must not become an affirmative excerpt.
    """
    for refs in _sentences(segments):
        text = " ".join(q["text"] for q in refs)
        if len(text) <= 320 or len(refs) < 2 or not re.search("[अ-ह]", text):
            yield refs
            continue
        if has_banned_claim(text) or "?" in text:
            continue
        # A full independent ASR window is usually much longer than a
        # fragment. Never separate a leading/trailing qualification.
        if len({q["at"] for q in refs}) != len(refs):
            continue
        # Split only between two independent windows. A dependent window
        # stays joined to both neighbours, so its qualification is never
        # separated; a joined run that is still too long is skipped later.
        dependent = [bool(_dependent_window(q["text"])) for q in refs]
        run = [refs[0]]
        for i in range(1, len(refs)):
            if dependent[i - 1] or dependent[i]:
                run.append(refs[i])
            else:
                yield run
                run = [refs[i]]
        yield run


def _dependent_window(line):
    return (len(line) < 80 or re.search(r"^(?:मत|नहीं|नही|बिना|ना|न|अगर|जबतक|वरना|जब तक|यदि)\s", line)
            or re.search(r"(?:^|\s)(?:मत|नहीं|नही|बिना|ना|न|अगर|जब|जब तक|यदि|वरना)$", line)
            or re.search(r"मत\s+\S+$", line)
            or ("जब तक" in line and "तब" not in line))


def extract_steps(obs):
    from .s12_grounding import is_fragment, review_question
    steps = []
    for refs in _instruction_groups(obs["segments"]):
        text = " ".join(x["text"] for x in refs)
        if len(text) > 320 or text.endswith(("...", "…", "?")) or has_banned_claim(text):
            continue
        info = classify(text)
        measured = info["measurement"] or re.search(r"\bequal parts\b", text, re.I)
        heating = re.search(r"(?:^|\s)(?:भूनेंगे|पकायेंगे|पकाएंगे|पकाएँ|पिघलने|मेल्ट हो|उबालेंगे)", text)
        if not (info["action"] or heating or measured or (info["vague"] and amount_fragment(text))
                or re.search(r"\b(start with|measure)\b", text, re.I)):
            continue
        if re.search(r"\bequal parts (?:here|there)\b", text, re.I) and any(
                "equal parts" in s["instruction"].lower() for s in steps[-2:]):
            continue
        if steps and steps[-1]["instruction"].casefold() == text.casefold():
            # Drop only an ASR repeat: no other speech between the quotes and
            # a short pause. A later separate addition keeps its own step.
            before, after = steps[-1]["evidence"][-1]["at"], refs[0]["at"]
            end = max((s["end"] for s in obs["segments"] if s["start"] == before), default=before)
            if after - end <= 2 and not any(before < s["start"] < after for s in obs["segments"]):
                continue
        cue = spoken_cue(text)
        step = dict(id=f"s{len(steps)+1}", instruction=text,
                    cue=cue or REPLAY,
                    evidence=[{k:r[k] for k in ("source","at","text")} for r in refs])
        if info["negated"] and not cue:
            step["cue"] = STOP_REVIEW
        if cue and info["vague"] and not classify(text.replace(cue, "", 1))["vague"]:
            step["question"] = "What should I look for before moving on?"
        elif info["vague"]:
            step["question"] = "How much did the cook mean here?"
        elif measured and not named_measurement(text):
            step["question"] = "Which ingredients and amounts did the cook mean?"
        if is_fragment(refs[-1]["text"]):
            # The quote stops on a dangling word. Keep it verbatim and ask
            # for the missing part instead of an amount or texture.
            step["question"] = review_question(text)
        steps.append(step)
        if len(steps) == 30:
            break
    if not steps:
        raise NoDirections("No clear spoken cooking directions were found.")
    return steps


def _kind(text):
    if amount_fragment(text):
        return "gesture"
    verb = _spoken_action(text)
    return verb if verb in ACTION_WEIGHT else None


def _moments(obs, steps, limit):
    """One image per step and speech segment, preferring different actions."""
    from media.measurements import brief_pour
    links = {}
    for step in steps:
        verb = _kind(step["instruction"])
        if not verb:
            continue
        for ev in step["evidence"]:
            if _kind(ev["text"]) == verb:
                links.setdefault(ev["at"], []).append((step, verb, ev["text"]))

    selected, repeats = [], []
    used_steps, used_segments, kinds = set(), set(), set()
    def timing(pair):
        segment, frame = pair
        if any(label["at"] - .75 <= frame["at"] < label["at"] and brief_pour(label, segment)
               for label in obs.get("measurements", [])):
            return -1
        return min((abs(frame["at"] - label["at"] - 2)
                    for label in obs.get("measurements", [])
                    if segment["start"] <= label["at"] < segment["end"]
                    and label["confirmedAt"] <= frame["at"] <= label["at"] + 3),
                   default=float("inf"))

    for segment, frame in sorted(ranked_moments(obs), key=timing):
        at = segment["start"]
        if at in used_segments:
            continue
        matches = [(step, verb) for step, verb, quote in links.get(at, [])
                   if step["id"] not in used_steps and quote in segment["text"]]
        if len(matches) != 1:
            continue  # no unique step for this moment
        step, verb = matches[0]
        used_steps.add(step["id"])
        used_segments.add(at)
        (repeats if verb in kinds else selected).append((step, verb, frame))
        kinds.add(verb)
        if len(selected) == limit:
            break
    return (selected + repeats)[:limit]


def _aligned_pour(obs, at):
    from media.measurements import brief_pour
    for label in obs.get("measurements", []):
        if label["confirmedAt"] <= at <= label["at"] + 3:
            return True
        if label["at"] - .75 <= at < label["at"] and any(
                s["start"] <= at < s["end"] and brief_pour(label, s) for s in obs["segments"]):
            return True
    return False


def _observe(observer, folder, frame):
    from .engine import load_frames
    from io import BytesIO
    from PIL import Image

    loaded = load_frames({"frames": [frame]}, folder, 1)
    if not loaded:
        return None
    with Image.open(BytesIO(loaded[0]["bytes"])) as im:
        im.thumbnail((280, 180))
        # Hide the subtitle band so the model must use the pictured motion.
        im = im.crop((0, 0, im.width, max(1, round(im.height * .8))))
        buf = BytesIO()
        im.save(buf, "JPEG")
    result = observer("observe", "", [{"image": {"format": "jpeg", "source": {"bytes": buf.getvalue()}}}])
    return result["frames"][0]


def _matches(visible, verb):
    from .brief import action
    from .engine import quantity_units

    if (not visible or len(visible) > 180 or has_banned_claim(visible) or quantity_units(visible)
            or re.search(r"\d|\b(?:no|not|never|without|can't|cannot|don't|unclear|maybe|possibly|"
                         r"ready|done|stop|avoid|unsure|might|uncertain)\b", visible, re.I)):
        return False
    # A gesture can support replay, never an amount. Do not interpret a
    # static appearance as confirmation that a stopping point was reached.
    extra = {"gesture": r"pointing|gesturing", "add": r"adding|sprinkling",
             "reduce": r"reducing|thickening|evaporating"}
    actions = {kind for kind, pattern in extra.items()
               if re.search(r"\b(?:" + pattern + r")\b", visible, re.I)}
    actions.update(filter(None, (action(word) for word in visible.split())))
    return actions == {verb}


def build(obs, folder, *, vision=True, detailed=False):
    from .engine import check_observations
    check_observations(obs)
    steps = extract_steps(obs)
    recipe = dict(title="Cooking notes", sample=False, steps=steps, draft="speech")
    if not vision or not obs["frames"]:
        return recipe
    failed = False
    models = None
    try:
        from .ollama_local import LocalModels, settings
        from .strands_provider import StrandsProvider
        cfg = settings(detailed=detailed)
        limit = min(3 if detailed else 1, cfg["max_frames"])
        if not limit:
            return recipe
        moments = _moments(obs, steps, limit)
        if not moments:
            return recipe
        allowance = min(210 if detailed else 90, cfg["deadline"])
        cfg.update(motion_only=True, num_ctx=min(4096, cfg["num_ctx"]), timeout=min(90, cfg["timeout"], allowance))
        # The compact prompt targets the center of a pan and includes stirring.
        cfg["compact_pours"] = all(verb in ("add", "pour", "mix") for _, verb, _ in moments)
        models = LocalModels(cfg)
        observer = StrandsProvider(models, mode="native", brief=True, deadline=90)
        until = monotonic() + allowance
        longest = 0
        for step, verb, frame in moments:
            start = monotonic()
            remaining = until - start
            if remaining <= 0 or remaining < longest * 1.05:
                break
            observer.deadline = min(90, remaining)
            try:
                note = _observe(observer, folder, frame)
            except ValueError:
                # Empty or malformed answer for one image. Charge its time too.
                failed = True
                note = None
            end = monotonic()
            if end >= until:
                failed = True
                break
            longest = max(longest, end - start)
            if not note or note["quality"] == "unusable":
                continue
            visible = note["visible"].strip()
            # A visible pour supports a narrated addition when a repeated
            # ingredient label is aligned to that action. Never infer quantity.
            pouring = verb == "add" and visible == "Pouring" and _aligned_pour(obs, frame["at"])
            if not pouring and not _matches(visible, verb):
                continue
            step["evidence"].append(dict(source="visual", at=frame["at"], text=visible))
            if step["cue"] == REPLAY and verb != "gesture":
                step["cue"] = ACTION_REVIEW
            recipe["draft"] = "matched"
    except (RuntimeError, ValueError, ImportError, OSError, KeyError, IndexError):
        failed = True
    finally:
        if models is not None:
            models.close()
    if failed and recipe["draft"] != "matched":
        recipe["draft"] = "vision-unavailable"
    return recipe
