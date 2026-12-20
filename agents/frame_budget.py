"""Pick the few frames a small local vision model should see, guided by speech.

    select_frames(observations, limit=1) -> list[dict]

Live runs on a CPU laptop showed qwen3-vl:2b handles one frame and struggles
with more, so the frame budget is tiny. This module spends it where the
transcript says something visible is happening right then.

Ranking, per frame:

1. Link the frame to transcript segments near it in time: inside the segment,
   up to LEAD seconds before it starts or LAG seconds after it ends (cooks
   often act just after speaking). Frames with no nearby speech, for example
   in a long pause, are not candidates.
2. A segment can only support a frame if it is affirmative and visibly
   testable: classify() finds mix, pour, knead, roll, chop, add or reduce, or
   the cook points at an amount or manner ("itna", "aise", "like this").
   Heat and other verbs (cook, wait, serve) do not qualify on their own. Negated directions ("mat daalna",
   "don't add"), questions, unrelated chatter and purely spoken measurements
   ("do chammach cheeni") never support a frame. A frame inside a negated
   segment is excluded, because it would show what not to do. So is a frame
   in the lead or lag window of a negated segment when that segment is
   strictly closer than any supporting one. A question still counts as a
   question when closing quotes or brackets follow the question mark.
3. Score = action weight + shortness + gesture bonus - distance penalty -
   cut-off penalty - retrospective penalty. Short segments pin the action to
   the frame's moment; a pointing gesture outranks an equally good ordinary
   action, because the image is the only record of an amount shown rather
   than said. Commentary on an action already done ("I just poured the oil",
   "maine doodh daala") stays a candidate but ranks below a current
   instruction, because its frame tends to show the result, not the action.
4. Take the best frames, at most one per segment while other segments still
   have candidates, and return the original dicts in chronological order.

The input is never changed. Work is bounded by MAX_SEGMENTS * MAX_FRAMES
comparisons, and classify() itself caps the text it reads.
"""
from __future__ import annotations

import math
import re

from media.directions import classify

MAX_LIMIT = 24          # same cap as media frame extraction and agents.engine
MAX_SEGMENTS = 300
MAX_FRAMES = 96
LEAD = 1.0              # seconds before a segment starts that still count
LAG = 2.0               # seconds after a segment ends that still count
GAP_PENALTY = 0.75      # score lost per second outside the segment
SHORT = 1.5             # segments up to this long get the full shortness score
LONG = 9.0              # segments this long or longer get none
WORDS_SHORT, WORDS_LONG = 6, 30
GESTURE_BONUS = 1.0
CUTOFF_PENALTY = 1.0
RETRO_PENALTY = 2.0     # commentary on a finished action ranks below a current one

# Actions a single frame can show as a hand, utensil or ingredient movement.
# "heat" ("cook it", "gas on", also intro chatter like "I'm cooking today") and
# "other" (wait, serve, wash, soak, cover) are not eligible on their own: they
# rarely give a vision model anything to confirm, and the budget is one frame.
ACTION_WEIGHT = {"mix": 3.0, "pour": 3.0, "knead": 3.0, "roll": 3.0, "chop": 3.0, "add": 3.0,
                 "reduce": 2.5}
GESTURE_ONLY_WEIGHT = 2.0  # "bas itni si cheeni" with no verb: the gesture is the evidence

# Pointing words: the amount or manner is shown, not said.
_GESTURE = re.compile(
    r"\b(itna|itni|itne|aise|aisa|aisi|is tarah|iss tarah|jitna|like this|like that|this much|that much|"
    r"this way|like so|see how|watch how)\b|इतना|इतनी|इतने|ऐसे|ऐसा|ऐसी|इस तरह", re.I)
# Extra English negation check on top of classify(), matching agents/draft.py.
# Being stricter only costs a candidate frame, never a wrong one. Hindi
# negation is left to classify(), which knows that "jab tak doodh sukh nahi
# jaata" is a stopping condition, not a prohibition.
_NEGATION = re.compile(r"\b(not|never|don't|do not|cannot|can't|without|avoid|stop|unclear)\b", re.I)
# Completed-action commentary. Only clear perfective markers: "just/already",
# "I/we" or "I've/we've" before the past form of a visible action, and the
# Hindi ergative subject (maine, humne), which marks a finished action.
# "put" and "cut" are left out: their past and present forms are the same.
_DONE = (r"(?:added|poured|mixed|stirred|chopped|kneaded|rolled|combined|reduced|sliced|diced|"
         r"whisked|folded|sprinkled|tossed|blended|grated)")
_RETRO = re.compile(
    rf"\b(?:just|already|i|we|i've|we've|i have|we have|i had|we had)\s+(?:just\s+|already\s+)?{_DONE}\b|"
    r"\b(?:maine|humne|hamne)\b|मैंने|हमने", re.I)
_CLOSERS = "\"'”’»)]） \t"


def _finite(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _check(observations, limit) -> tuple[list, list]:
    if type(limit) is not int or not 0 <= limit <= MAX_LIMIT:
        raise ValueError(f"limit must be an integer from 0 to {MAX_LIMIT}")
    if not isinstance(observations, dict):
        raise ValueError("observations must be an object")
    segments = observations.get("segments", [])
    frames = observations.get("frames", [])
    if not isinstance(segments, list) or not isinstance(frames, list):
        raise ValueError("segments and frames must be lists")
    if len(segments) > MAX_SEGMENTS or len(frames) > MAX_FRAMES:
        raise ValueError("too many segments or frames to rank")
    for s in segments:
        if not (isinstance(s, dict) and isinstance(s.get("text"), str) and _finite(s.get("start"))
                and _finite(s.get("end")) and s["start"] <= s["end"]):
            raise ValueError("malformed transcript segment")
    for f in frames:
        if not (isinstance(f, dict) and _finite(f.get("at"))):
            raise ValueError("malformed frame")
    return segments, frames


def _shortness(duration: float, words: int) -> float:
    by_time = 1 - min(1.0, max(0.0, duration - SHORT) / (LONG - SHORT))
    by_words = 1 - min(1.0, max(0, words - WORDS_SHORT) / (WORDS_LONG - WORDS_SHORT))
    return 2.0 * min(by_time, by_words)


def _segment_value(seg: dict) -> tuple[float | None, bool]:
    """(score before distance, negated). Score None means the segment supports no frame."""
    text = seg["text"].strip()
    if not text:
        return None, False
    info = classify(text)
    negated = info["negated"] or bool(_NEGATION.search(text))
    if negated or text.rstrip(_CLOSERS).endswith("?"):
        return None, negated
    gesture = bool(_GESTURE.search(text))
    if info["action"] in ACTION_WEIGHT:
        base = ACTION_WEIGHT[info["action"]]
    elif gesture:
        base = GESTURE_ONLY_WEIGHT
    else:
        return None, False  # chatter or a purely spoken measurement
    score = base + _shortness(seg["end"] - seg["start"], len(text.split()))
    if gesture:
        score += GESTURE_BONUS
    if text.endswith(("...", "…")):
        score -= CUTOFF_PENALTY  # speech cut off mid-instruction
    if _RETRO.search(text):
        score -= RETRO_PENALTY
    return score, False


def _gap(at: float, seg: dict) -> float | None:
    """Seconds outside the segment, or None if too far to link."""
    if seg["start"] <= at <= seg["end"]:
        return 0.0
    if seg["start"] - LEAD <= at < seg["start"]:
        return seg["start"] - at
    if seg["end"] < at <= seg["end"] + LAG:
        return at - seg["end"]
    return None


def _ranked(observations: dict, limit: int, *, inside_only=False) -> list[tuple]:
    """Candidates as (score, -gap, -duration, -at, segment index, frame) sorted best first."""
    segments, frames = _check(observations, limit)
    if not segments or not frames:
        return []
    values = [_segment_value(s) for s in segments]
    candidates, seen_at = [], set()
    for frame in frames:
        at = frame["at"]
        if at in seen_at:
            continue  # duplicate timestamp: keep the first frame only
        seen_at.add(at)
        if any(neg and s["start"] <= at <= s["end"] for s, (_, neg) in zip(segments, values)):
            continue  # the frame would show what the cook says not to do
        best, nearest, negated_gap = None, None, None
        for index, (seg, (value, neg)) in enumerate(zip(segments, values)):
            gap = _gap(at, seg)
            if neg and gap is not None and (negated_gap is None or gap < negated_gap):
                negated_gap = gap
            if value is None:
                continue
            if gap is None or (inside_only and gap != 0):
                continue
            nearest = gap if nearest is None else min(nearest, gap)
            key = (value - GAP_PENALTY * gap, -gap, -(seg["end"] - seg["start"]), -at, index)
            if best is None or key > best:
                best = key
        if best is not None and negated_gap is not None and negated_gap < nearest:
            continue  # closer to a prohibition than to any supporting line
        if best is not None:
            candidates.append((*best, frame))
    candidates.sort(key=lambda c: c[:5], reverse=True)
    return candidates


def ranked_moments(observations):
    """Yield speech/frame pairs in priority order, without lead or lag for citations."""
    for *_, index, frame in _ranked(observations, MAX_LIMIT, inside_only=True):
        yield observations["segments"][index], frame


def select_frames(observations: dict, limit: int = 1) -> list[dict]:
    """Return up to ``limit`` original frame dicts, chronological, for speech-backed actions.

    Returns [] when there is no speech, no frames, no affirmative visible
    action near any frame, or ``limit`` is 0. Raises ValueError for malformed
    observations or a limit outside 0..24.
    """
    ranked = _ranked(observations, limit)
    if limit == 0:
        return []
    chosen, used_segments = [], set()
    for candidate in ranked:  # first pass: one frame per segment
        if len(chosen) == limit:
            break
        if candidate[4] not in used_segments:
            used_segments.add(candidate[4])
            chosen.append(candidate)
    for candidate in ranked:  # then fill from segments that had several good frames
        if len(chosen) == limit:
            break
        if all(candidate[5] is not c[5] for c in chosen):
            chosen.append(candidate)
    return [c[5] for c in sorted(chosen, key=lambda c: c[5]["at"])]
