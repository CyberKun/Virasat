"""Find the cook's own stopping cue inside one spoken instruction.

spoken_cue(text) returns an exact, contiguous slice of `text` that describes a
visible, audible or tactile change to watch for, with its conditional wording
and any negation ("until the milk stops pooling", "jab tak ghee alag na ho
jaye", "जब तक गाजर नरम न हो जाए"). It returns None when there is no such cue or
when the reading is ambiguous. It never paraphrases, translates or invents.

How it works:
1. Abstain on questions and unsafe claims for the whole instruction.
2. Find candidate clauses on the original text, keeping character offsets:
   English "until/till", "when/once/as soon as/after"; Hindi and Hinglish
   "jab tak ...", "jab ... tab/to" and the "<state> hone tak" form, in Roman
   or Devanagari script.
3. Keep a candidate only if it names an observable change from a fixed
   vocabulary (colour, texture, bubbling, sound, sticking, separating oil ...).
   Durations, whistle counts, heat settings, "done", "ready" and "aisa"
   (like this) are not observable descriptions on their own.
4. Return the single surviving candidate, or None if zero or several remain.

Matching uses media.directions.normalise and skel, so spelling variants such as
"gaadha"/"gadha" and nukta forms match. The returned text is always sliced from
the original string, so case, script and punctuation inside the cue are kept.
Standard library plus media.directions only; no model calls.
"""
from __future__ import annotations

import re

from media.directions import normalise, skel

from .engine import has_banned_claim

__all__ = ["spoken_cue"]

MAX_CHARS = 2000
MAX_CUE_TOKENS = 14

# Words, Devanagari runs, numbers and punctuation, with offsets into the original.
_TOKEN = re.compile(
    r"[A-Za-z\u00c0-\u024f0-9]+(?:['\u2019][A-Za-z]+)?"
    r"|[\u0900-\u0963\u0966-\u097f\u200c\u200d]+"
    r"|[,;.!?:\u0964\u0965]|[-\u2013\u2014]"
)
_PUNCT = {",", ";", ".", "!", "?", ":", "\u0964", "\u0965", "-", "\u2013", "\u2014"}


def _n(word: str) -> str:
    """Matching form of one token, the same folding media.directions uses."""
    return skel(normalise(word))


def _set(*words: str) -> frozenset:
    return frozenset(_n(w) for w in words)


class _Tok:
    __slots__ = ("raw", "norm", "start", "end")

    def __init__(self, m: re.Match):
        self.raw = m.group()
        self.norm = _n(self.raw)
        self.start, self.end = m.span()

    @property
    def punct(self) -> bool:
        return self.raw in _PUNCT


# ---------------------------------------------------------------- vocabulary

# Observable changes. English entries are stems matched as prefixes, so
# "thickens", "bubbling" and "softened" match; exact-only words are separate.
_OBS_EN_PREFIX = tuple(_n(w) for w in (
    "golden", "brown", "translucen", "transparen", "soft", "tender", "mush", "thick",
    "gloss", "shiny", "shine", "smooth", "crisp", "bubbl", "boil", "simmer", "smok",
    "sizzl", "crackl", "shimmer", "splutter", "sputter", "stick", "pool", "puddl", "separat",
    "melt", "wilt", "shrink", "shrivel", "darken", "float", "puff", "firm", "opaque",
    "absorb", "evaporat", "froth", "foam", "caramel", "wrinkl", "blister", "runny",
    "amber", "yellow", "pink",
))
_OBS_EN_EXACT = _set("dry", "dries", "dried", "red", "pop", "pops", "popping", "rise",
                     "rises", "risen", "coats", "coat", "colour", "color")
# Romanised Hindi (after skel folding) and Devanagari (after nukta folding).
_OBS_HI_EXACT = _set(
    "सॉफ्ट", "साफ्ट", "सूखने", "sukhne",
    "naram", "narm", "gal", "gale", "gali", "galne", "galna", "alag", "lal", "laal",
    "gaadha", "gaadhi", "gaadhe", "kadak", "karara", "karari", "karare", "rang",
    "phool", "phoolne", "phoole", "phool", "sookh", "sookhne", "sookhe", "dhuan", "dhuaan",
    "kinare", "kinara", "bhura", "bhure", "bhuri",
    "jhaag", "jhag", "pardarshi", "paardarshi", "झाग", "पारदर्शी",
    "नरम", "गल", "गले", "गली", "गलने", "गलना", "अलग", "लाल", "रंग", "किनारे", "किनारा",
    "फूल", "फूलने", "फूले", "कड़क", "धुआं", "धुआँ",
)
_OBS_HI_PREFIX = tuple(_n(w) for w in (
    "sunehr", "sunahr", "chhod", "ubal", "ubaal", "chatak", "chipak", "pighal", "bulbul",
    "सुनहर", "छोड़", "उबल", "उबाल", "चटक", "चिपक", "पिघल", "बुलबुल", "गाढ़", "भूर", "सूख",
))
# Phrases whose single words are too generic. Matched against the folded form
# (skel turns "w" into "v" and doubled letters into one).
_OBS_PHRASES = re.compile(
    r"\b(leaves? the sides|leaves? the pan|comes? together|springs? back|puls? avay"
    r"|coats? the (?:back|spon))\b"
)
# A cue about burning describes what to avoid, never when to move on.
_BURN = _set("burn", "burns", "burnt", "burned", "burning", "scorch", "scorched", "black",
             "jalne", "jal", "jale", "जलने", "जल", "जले")

# Anchors and clause structure.
_UNTIL = _set("until", "till", "untill")
_WHEN = _set("when", "once", "after")
_JAB = _set("jab", "जब")
_TAK = _set("tak", "तक")
_TAB = _set("tab", "to", "toh", "phir", "fir", "then", "तब", "तो", "फिर")
_NEG = _set("not", "dont", "don't", "never", "doesnt", "shouldnt", "cannot", "cant", "no",
            "mat", "nahi", "nahin", "nai", "na", "मत", "नहीं", "नही", "ना", "न")
# Subjunctive/aspect endings that close a Hindi condition.
_HI_END = _set(
    "jaye", "jaaye", "jae", "jaen", "jaayen", "jayen", "jaayein", "jata", "jati", "jate",
    "ho", "hojaye", "lage", "lagen", "lagein", "aaye", "aa", "aajaye", "de", "dein", "den",
    "dikhe", "dikhne", "chhode", "chhod",
    "जाए", "जाये", "जाएं", "जाएँ", "जाता", "जाती", "जाते", "हो", "लगे", "लगें", "आए", "आये",
    "आ", "दे", "दें", "दिखे", "छोड़े",
)
# Postpositions and openers that end a backward "<state> hone tak" scan.
_BACK_STOP = _set("ko", "me", "mein", "main", "se", "par", "pe", "ka", "ki", "ke", "ab", "phir",
                  "fir", "aur", "pehle", "then", "and", "so", "now", "को", "में", "से", "पर",
                  "का", "की", "के", "अब", "फिर", "और", "पहले")
# English words that end a forward cue: a new command, a reason or a duration.
_EN_STOP = _set("then", "before", "because", "so", "otherwise", "phir", "fir", "tab",
                "if", "unless")
# Commands that start a new clause in unpunctuated speech. Verbs that also
# describe the food ("turns golden", "seeds start to pop", "curd sets") are
# only treated as commands after "and"/"or".
_EN_NEXT_CMD = _set("add", "stir", "mix", "pour", "remove", "take", "put", "switch",
                    "cook", "serve", "keep", "let", "transfer", "cover", "season", "sprinkle",
                    "fold", "place", "lower", "increase", "bring", "drain", "garnish", "fry",
                    "saute", "daalo", "dalo", "daal", "dal")
_EN_AND_CMD = _EN_NEXT_CMD | _set("turn", "set", "start", "continue")
# Words after which a command verb belongs to the cue ("until it is set").
_EN_BEFORE_VERB = _set("to", "is", "are", "be", "been", "gets", "get", "will", "would", "has",
                       "have", "it", "they")
_EN_ABOUT = _set("about", "around", "approximately", "roughly", "for", "approx")
_EN_HEAT = _set("low", "medium", "high", "gentle", "the", "a", "simmering")
_FILLER = _set("and", "or", "then", "so", "ok", "okay", "like", "please", "ji", "haan", "na",
               "aur", "और", "तो")
_QUESTION_START = _set("kya", "kab", "kaise", "kitna", "kitni", "how", "what", "why", "should",
                       "क्या", "कब", "कैसे", "कितना", "कितनी")
_QUESTION_AFTER_WHEN = _set("do", "does", "did", "should", "is", "are", "can", "will", "shall")


def _observable(toks: list[_Tok]) -> bool:
    for t in toks:
        w = t.norm
        if w in _BURN:
            return False
    text = " ".join(t.norm for t in toks)
    if _OBS_PHRASES.search(text):
        return True
    for t in toks:
        w = t.norm
        if w in _OBS_EN_EXACT or w in _OBS_HI_EXACT:
            return True
        if w.isascii():
            if w.startswith(_OBS_EN_PREFIX) or w.startswith(_OBS_HI_PREFIX):
                return True
        elif w.startswith(_OBS_HI_PREFIX):
            return True
    return False


def _is_question(toks: list[_Tok]) -> bool:
    if any(t.raw == "?" for t in toks):
        return True
    words = [t for t in toks if not t.punct]
    if not words:
        return False
    first = words[0].norm
    if first in _QUESTION_START:
        return True
    return first in _WHEN and len(words) > 1 and words[1].norm in _QUESTION_AFTER_WHEN


def _trim(toks: list[_Tok], i: int, j: int) -> tuple[int, int]:
    """Drop trailing filler and punctuation from toks[i:j]."""
    while j > i + 1 and (toks[j - 1].punct or toks[j - 1].norm in _FILLER):
        j -= 1
    return i, j


def _english(toks: list[_Tok], i: int) -> tuple[int, int] | None:
    """Forward span from an English anchor at i to the end of its clause."""
    j = i + 1
    if toks[i].norm == _n("as"):          # "as soon as"
        j = i + 3
    while j < len(toks):
        t = toks[j]
        nxt = toks[j + 1].norm if j + 1 < len(toks) else ""
        if t.punct or t.norm in _EN_STOP:
            break
        if t.norm in _set("and", "or", "aur") and nxt in _EN_AND_CMD:
            break
        # Punctuation-free speech: "... start to crackle add the onions".
        if t.norm in _EN_NEXT_CMD and j > i + 1 and toks[j - 1].norm not in _EN_BEFORE_VERB:
            break
        if t.norm in _EN_ABOUT and (nxt[:1].isdigit() or nxt in _set("a", "an", "few")):
            break
        if t.norm in _set("on", "over") and nxt in _EN_HEAT | _set("flame", "heat", "aanch"):
            break
        j += 1
    if j - i > MAX_CUE_TOKENS or j == i + 1:
        return None
    return _trim(toks, i, j)


def _hindi_condition(toks: list[_Tok], i: int, need_end: bool) -> tuple[int, int] | None:
    """Span from "jab" (optionally "jab tak") to the verb ending of the condition."""
    j = i + 1
    stop_hard = False
    while j < len(toks) and j - i <= MAX_CUE_TOKENS:
        t = toks[j]
        if t.punct or (t.norm in _TAB and j > i + 2):
            stop_hard = True
            break
        j += 1
    else:
        stop_hard = j >= len(toks)
    if j - i > MAX_CUE_TOKENS:
        return None
    ends = [k for k in range(i + 2, j) if toks[k].norm in _HI_END]
    if ends:
        return i, ends[-1] + 1
    if need_end or not stop_hard or j <= i + 2:
        return None
    return _trim(toks, i, j)


_ON_CHANGE = _set("par", "pe", "पर", "पे")


def _hone_tak(toks: list[_Tok], k: int) -> tuple[int, int] | None:
    """"<state> hone tak" / "<subject> tel chhodne tak", with tak at index k."""
    if k == 0:
        return None
    verb = toks[k - 1]
    if verb.punct or not (verb.norm.endswith("ne") or verb.norm.endswith("ने")):
        return None
    i = k - 1
    while i > 0 and k - i < 5:
        prev = toks[i - 1]
        if prev.punct or prev.norm in _BACK_STOP or prev.norm in _JAB or prev.norm[:1].isdigit():
            break
        i -= 1
    return i, k + 1


def _outside_negated(toks: list[_Tok], i: int, j: int) -> bool:
    """A negator in the same clause but outside the cue ("don't add salt when ...")."""
    a = i
    while a > 0 and not toks[a - 1].punct:
        a -= 1
    b = j
    while b < len(toks) and not toks[b].punct and toks[b].norm not in _TAB:
        b += 1
    return any(t.norm in _NEG for t in toks[a:i] + toks[j:b])


def _candidates(toks: list[_Tok]):
    """Yield (start_token, end_token, guarded) spans. Guarded spans abstain
    when the surrounding clause is negated."""
    n = len(toks)
    for i, t in enumerate(toks):
        w = t.norm
        nxt = toks[i + 1].norm if i + 1 < n else ""
        if w in _UNTIL:
            span = _english(toks, i)
            if span:
                yield (*span, False)
        elif w in _WHEN or (w == _n("as") and nxt == _n("soon") and i + 2 < n
                            and toks[i + 2].norm == _n("as")):
            span = _english(toks, i)
            if span:
                yield (*span, True)
        elif w in _JAB:
            if nxt in _TAK:
                span = _hindi_condition(toks, i + 1, need_end=False)
                if span:
                    yield (i, span[1], False)
            else:
                span = _hindi_condition(toks, i, need_end=True)
                if span:
                    yield (*span, True)
        elif w in _set("ke", "के") and nxt in _set("baad", "बाद"):
            # Keep the original emphasis in "doodh sookhne ke baad hi".
            span = _hone_tak(toks, i)
            if span:
                end = i + 2
                if end < n and toks[end].norm in _set("hi", "ही"):
                    end += 1
                yield (span[0], end, True)
        elif w in _ON_CHANGE and i > 0:
            span = _hone_tak(toks, i)
            if span:
                yield (*span, True)
        elif w in _TAK and i > 0 and toks[i - 1].norm not in _JAB:
            span = _hone_tak(toks, i)
            if span:
                yield (*span, False)


def spoken_cue(text: str) -> str | None:
    """Return the cook's stopping cue as a literal substring of `text`, or None."""
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_CHARS:
        return None
    if has_banned_claim(text):
        return None
    toks = [_Tok(m) for m in _TOKEN.finditer(text)]
    if not toks or _is_question(toks):
        return None
    kept: list[tuple[int, int]] = []
    for i, j, guarded in _candidates(toks):
        if not _observable(toks[i:j]):
            continue
        if guarded and _outside_negated(toks, i, j):
            continue
        kept.append((toks[i].start, toks[j - 1].end))
    # Nested candidates describe the same cue; keep the widest.
    kept = [s for s in kept if not any(o != s and o[0] <= s[0] and s[1] <= o[1] for o in kept)]
    kept = sorted(set(kept))
    if len(kept) != 1:
        return None
    a, b = kept[0]
    return text[a:b]
