"""Sprint 12: keep compact Agent drafts to what the recording actually says.

The compact compose prompt summarises one transcript segment per step. Two
patterns from the licensed pasta excerpt make that risky:

* descriptive chatter in the same segment as an instruction
  ("you can see it's very light so it's very great for pasta. We're going
  to do two cups of"), which a small model can turn into a non-command;
* a sentence cut off at the end of a segment or the clip ("you're going to
  make..."), which a small model can complete from general knowledge.

``prepare`` runs before the model is asked. It shows the model only the
actionable sentences of each segment, drops fragments that carry a quantity
or no cooking action, and marks the remaining action fragments for review.
The caller keeps the original segment text as the evidence quote and uses a
fragment's own words as the instruction, so no command is invented.
"""
from __future__ import annotations

import re

# Same evidence of a cooking direction that agents.local_compact uses for a whole segment.
_DIRECTION = re.compile(r"जब तक|\buntil\b|उबाल|मिक्स कर|पीस ले|ग्रांड कर|दाल (?:दें|रही)|छान ले", re.I)
_DEVANAGARI = re.compile("[\u0900-\u097F]")
_ELLIPSIS = re.compile(r"(\.\.\.|…)\s*$")
_TERMINAL = re.compile(r"[.!?।॥\"'”’)\]]\s*$")
_SENTENCE = re.compile(r"(?<=[.!?।॥…])\s+")
# A last word that cannot end a complete instruction in English, Hindi or Hinglish.
DANGLING = frozenset("""
a an the and or but of to with into onto in on at for from then so some any your our their this that these
those is are be will going gonna make add put take until till about like just really very more
और फिर में को के की का से तो या कि तक एक थोड़ा थोड़ी इसमें उसमें इसको साथ
aur phir fir mein me ko ke ki ka se toh ya ek thoda thodi isme ismein usme saath
""".split())

REVIEW = {
    "en": "The recording cuts off mid-sentence here. What exactly do you do in this step?",
    "hi": "रिकॉर्डिंग में यह वाक्य अधूरा है। इस चरण में आप ठीक क्या करते हैं?",
}


def sentences(text: str) -> list[str]:
    return [part for part in _SENTENCE.split(text.strip()) if part.strip()]


def _classify(text: str) -> dict:
    from media.directions import classify
    return classify(text)


def actionable(text: str) -> bool:
    info = _classify(text)
    return bool(info["action"] or info["measurement"] or _DIRECTION.search(text))


def punctuated(segments: list[dict]) -> bool:
    """True when most segments end like sentences, so a missing full stop is a real signal."""
    ends = [bool(_TERMINAL.search(s["text"].strip()) or _ELLIPSIS.search(s["text"])) for s in segments]
    return bool(ends) and sum(ends) * 2 >= len(ends)


def is_fragment(text: str, *, punctuated_transcript: bool = False) -> bool:
    """A sentence that stops before its instruction is complete."""
    text = text.strip()
    if not text or _ELLIPSIS.search(text):
        return True
    if _TERMINAL.search(text):
        return False
    words = re.findall(r"[\w\u0900-\u097F']+", text.casefold())
    if words and words[-1] in DANGLING:
        return True
    # Whisper punctuates English. Hindi transcripts often have no danda at all.
    return punctuated_transcript and not _DEVANAGARI.search(text)


def review_question(text: str) -> str:
    return REVIEW["hi" if _DEVANAGARI.search(text) else "en"]


def prepare(segments: list[dict]) -> tuple[list[dict], set[str], set[str]]:
    """Return (segments to show the model, fragment ids, dropped ids).

    Segment ids, times and order are unchanged. Text is only ever shortened to
    whole sentences of the original.
    """
    whole = punctuated(segments)
    shown, fragments, dropped = [], set(), set()
    for seg in segments:
        parts = sentences(seg["text"])
        useful = [i for i, part in enumerate(parts) if actionable(part)]
        if not useful:
            shown.append(seg)  # the existing whole-segment rule decides
            continue
        last = len(parts) - 1
        complete = [i for i in useful if not (i == last and is_fragment(parts[i], punctuated_transcript=whole))]
        if complete:
            shown.append(dict(seg, text=" ".join(parts[i] for i in complete)))
            continue
        text = " ".join(parts[i] for i in useful)
        info = _classify(text)
        if info["action"] and not info["measurement"]:
            shown.append(dict(seg, text=text))
            fragments.add(seg["id"])
        else:
            # A quantity whose ingredient was cut off, or no cooking action at all.
            dropped.add(seg["id"])
    return shown, fragments, dropped
