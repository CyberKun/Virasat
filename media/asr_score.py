"""Offline transcription-quality scoring: manual reference vs Whisper output.

    score_transcript(reference, observed) -> dict

An evaluation helper for people checking ASR quality on clips they have
transcribed by hand. It is not a runtime filter and nothing in the app
pipeline calls it. Standard library plus media/directions.py only.

Inputs are lists of {start, end, text} in seconds, in any order. Both lists
are flattened into one word stream each, ordered by (start, end), so split,
merged and shifted segment boundaries do not affect the word counts.
Segments are never compared by list index.

The result contains counts, rates, timestamps and labels only. No transcript
words are copied into it, so it can be logged or shared. See
docs/dev-log/media/ASR_SCORE.md for definitions and limitations.
"""
from __future__ import annotations

import math
import re
import unicodedata

from . import directions

MAX_WORDS = 3000            # per side; the alignment table is MAX_WORDS ** 2 cells
MAX_SEGMENTS = 2000

_PUNCT_EDGE = re.compile(r"^[^\w]+|[^\w]+$")
_INNER_KEEP = re.compile(r"(?<=\d)[-/.](?=\d)")   # 2-3, 1/2, 1.5 keep their separator


# ------------------------------------------------------------------ words

def _check(segments, name):
    if segments is None:
        return None
    if not isinstance(segments, list) or len(segments) > MAX_SEGMENTS:
        raise ValueError(f"{name} must be a list of at most {MAX_SEGMENTS} segments")
    for s in segments:
        if not isinstance(s, dict) or not isinstance(s.get("text"), str):
            raise ValueError(f"each {name} segment needs a text string")
        for k in ("start", "end"):
            v = s.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"each {name} segment needs finite numeric start and end")
        if s["end"] < s["start"] or s["start"] < 0:
            raise ValueError(f"{name} segment times are invalid")
    return sorted(segments, key=lambda s: (s["start"], s["end"]))   # stable, not mutated


def word_key(chunk: str) -> str:
    """Comparison form of one whitespace-separated chunk.

    Case folded, NFKC, Devanagari nukta and chandrabindu folded, zero-width
    characters removed, punctuation stripped from the edges (inner
    apostrophes and hyphens removed, except between digits). Spelling is not
    folded and nothing is transliterated.
    """
    s = directions.normalise(chunk)
    s = _INNER_KEEP.sub(lambda m: "\x00" + m.group(0), s)
    # Keep letters, digits and Devanagari signs (matras, virama, anusvara);
    # drop everything else, including the danda (U+0964, U+0965).
    s = re.sub(r"(?<!\x00)[^\w\u0900-\u0963\u0966-\u097f\x00]", "", s.replace("_", ""))
    s = s.replace("\x00", "")
    return unicodedata.normalize("NFC", s)


def _words(segments):
    """[(key, raw_chunk, segment_index)] in time order, dropping punctuation-only chunks.
    A punctuation-only chunk ("।", "-") is glued to the previous raw chunk so
    clause boundaries survive for classify()."""
    out = []
    for si, seg in enumerate(segments):
        for chunk in seg["text"].split():
            key = word_key(chunk)
            if key:
                out.append([key, chunk, si])
            elif out and out[-1][2] == si:
                out[-1][1] += " " + chunk
    if len(out) > MAX_WORDS:
        raise ValueError(f"more than {MAX_WORDS} words; score shorter excerpts")
    return out


def _script(key):
    if any("\u0900" <= c <= "\u097f" for c in key):
        return "devanagari"
    if any(c.isascii() and c.isalpha() for c in key):
        return "latin"
    if key.isdigit():
        return "digits"
    return "other"


def _scripts(words):
    counts = {}
    for w in words:
        sc = _script(w[0])
        counts[sc] = counts.get(sc, 0) + 1
    return counts


def _dominant(counts):
    letters = {k: v for k, v in counts.items() if k in ("devanagari", "latin", "other")}
    return max(sorted(letters), key=lambda k: letters[k]) if letters else None


# -------------------------------------------------------------- alignment

def align(ref_keys, obs_keys):
    """Levenshtein alignment with unit costs. Returns ops in order:
    ("ok"|"sub", i, j), ("del", i, None), ("ins", None, j).
    Ties prefer match/substitution, then deletion, then insertion, so the
    result is deterministic."""
    n, m = len(ref_keys), len(obs_keys)
    back = [bytearray(m + 1) for _ in range(n + 1)]   # 0 diag, 1 up (del), 2 left (ins)
    prev = list(range(m + 1))
    for j in range(1, m + 1):
        back[0][j] = 2
    for i in range(1, n + 1):
        cur = [i] + [0] * m
        back[i][0] = 1
        r = ref_keys[i - 1]
        row = back[i]
        for j in range(1, m + 1):
            diag = prev[j - 1] + (r != obs_keys[j - 1])
            up = prev[j] + 1
            left = cur[j - 1] + 1
            if diag <= up and diag <= left:
                cur[j] = diag
            elif up <= left:
                cur[j], row[j] = up, 1
            else:
                cur[j], row[j] = left, 2
        prev = cur
    ops, i, j = [], n, m
    while i or j:
        move = back[i][j]
        if move == 0:
            ops.append(("ok" if ref_keys[i - 1] == obs_keys[j - 1] else "sub", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif move == 1:
            ops.append(("del", i - 1, None))
            i -= 1
        else:
            ops.append(("ins", None, j - 1))
            j -= 1
    ops.reverse()
    return ops


# ---------------------------------------------------------- quantities

def _value(tok):
    if tok is None:
        return None
    if tok in directions.NUMBERS:
        return directions.NUMBERS[tok]
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", tok):
        return float(tok)
    if re.fullmatch(r"[0-9]+/[1-9][0-9]*", tok):
        a, b = tok.split("/")
        return int(a) / int(b)
    return None


def _unit_key(tok):
    if tok.isascii() and len(tok) > 3 and tok.endswith("s"):
        tok = tok[:-1]
    return tok


def quantities(text: str) -> list:
    """Sorted [(values, unit)] for numbers attached to a unit or countable
    item ("do chammach" -> ((2.0,), 'chamach')). Imperative "do" is not 2."""
    toks = directions.tokens(text)
    units = directions.UNITS | directions.COUNTABLE
    seps = directions.RANGE_SEP | directions.ARTICLE | {"of", "and"}
    two = directions.S("do", "दो")
    found, i = [], 0
    while i < len(toks):
        v = _value(toks[i])
        nxt = toks[i + 1] if i + 1 < len(toks) else None
        if v is None or (toks[i] in two and not (nxt in units or _value(nxt) is not None)):
            i += 1
            continue
        values, j, unit = [v], i + 1, None
        while j < len(toks) and j <= i + 4:      # "ek dedh katori", "one and a half cups"
            t = toks[j]
            if t in units:
                unit = t
                break
            w = _value(t)
            if w is not None:
                values.append(w)
            elif t not in seps:
                break
            j += 1
        if unit is not None:
            found.append((tuple(float(x) for x in values), _unit_key(unit)))
        i = j + 1 if unit is not None else i + 1
    return sorted(found)


# ---------------------------------------------------------------- scoring

def _units(segments, words):
    """Reference instruction units from group_segments, as word index ranges."""
    groups = directions.group_segments(segments)
    index = {id(s): k for k, s in enumerate(segments)}
    by_seg = {}
    for wi, w in enumerate(words):
        by_seg.setdefault(w[2], []).append(wi)
    units = []
    for g in groups:
        idx = [wi for s in g for wi in by_seg.get(index[id(s)], [])]
        if idx:
            units.append((g[0]["start"], g[-1]["end"], min(idx), max(idx) + 1))
    return units


def _observed_span(ops, ref_lo, ref_hi):
    """Observed word indexes aligned to reference words [ref_lo, ref_hi),
    including insertions between them."""
    pos = [k for k, (_, i, _) in enumerate(ops) if i is not None and ref_lo <= i < ref_hi]
    if not pos:
        return []
    return [j for _, _, j in ops[pos[0]:pos[-1] + 1] if j is not None]


def _rate(num, den):
    return None if den == 0 else round(num / den, 4)


def score_transcript(reference: list[dict] | None, observed: list[dict] | None, *,
                     fold_spelling: bool = False) -> dict:
    """Compare a manual reference transcript with ASR output.

    reference None or empty means no reference is available: word error
    rate is None and status says why. observed None or [] is treated as
    an empty transcript, which scores every reference word as deleted.
    fold_spelling=True also folds Romanised spelling variants
    (cheeni/chini, daal/dal) before comparing; it is reported in the result.
    """
    ref_segs = _check(reference, "reference")
    obs_segs = _check(observed, "observed") or []
    ref_words = _words(ref_segs) if ref_segs else []
    obs_words = _words(obs_segs)
    if fold_spelling:
        for w in ref_words + obs_words:
            w[0] = directions.skel(w[0])
    ref_keys = [w[0] for w in ref_words]
    obs_keys = [w[0] for w in obs_words]
    ops = align(ref_keys, obs_keys)
    counts = {"ok": 0, "sub": 0, "del": 0, "ins": 0}
    for op, _, _ in ops:
        counts[op] += 1
    n_ref = len(ref_keys)

    if ref_segs is None or not ref_segs:
        status = "reference_unavailable"
    elif n_ref == 0:
        status = "reference_has_no_words"
    elif not obs_words:
        status = "observed_empty"
    else:
        status = "scored"

    ref_scripts, obs_scripts = _scripts(ref_words), _scripts(obs_words)
    ref_dom, obs_dom = _dominant(ref_scripts), _dominant(obs_scripts)

    semantic = {"reference_units": 0, "reference_negations": 0, "missed_negations": 0,
                "added_negations": 0, "reference_measurements": 0, "missed_measurements": 0,
                "changed_measurements": 0, "reference_actions": 0, "action_matches": 0,
                "action_mismatches": 0}
    units_out = []
    if n_ref:
        for start, end, lo, hi in _units(ref_segs, ref_words):
            ref_text = " ".join(w[1] for w in ref_words[lo:hi])
            span = _observed_span(ops, lo, hi)
            obs_text = " ".join(obs_words[j][1] for j in span)
            r, o = directions.classify(ref_text), directions.classify(obs_text)
            rq, oq = quantities(ref_text), quantities(obs_text)
            unit_ops = [op for op, i, _ in ops if i is not None and lo <= i < hi]
            entry = {"start": start, "end": end, "reference_words": hi - lo,
                     "errors": sum(op != "ok" for op in unit_ops),
                     "action": [r["action"], o["action"]],
                     "negated": [r["negated"], o["negated"]],
                     "measurement": None}
            semantic["reference_units"] += 1
            if r["negated"]:
                semantic["reference_negations"] += 1
                semantic["missed_negations"] += not o["negated"]
            elif o["negated"]:
                semantic["added_negations"] += 1
            if r["measurement"] or rq:
                semantic["reference_measurements"] += 1
                if not (o["measurement"] or oq):
                    entry["measurement"] = "missed"
                    semantic["missed_measurements"] += 1
                elif rq != oq:
                    entry["measurement"] = "changed"
                    semantic["changed_measurements"] += 1
                else:
                    entry["measurement"] = "matched"
            if r["action"] is not None:
                semantic["reference_actions"] += 1
                if o["action"] == r["action"]:
                    semantic["action_matches"] += 1
                else:
                    semantic["action_mismatches"] += 1
            units_out.append(entry)

    return {
        "status": status,
        "reference_words": n_ref,
        "observed_words": len(obs_keys),
        "correct": counts["ok"],
        "substitutions": counts["sub"],
        "deletions": counts["del"],
        "insertions": counts["ins"],
        "wer": _rate(counts["sub"] + counts["del"] + counts["ins"], n_ref),
        "fold_spelling": bool(fold_spelling),
        "scripts": {"reference": ref_scripts, "observed": obs_scripts,
                    "mismatch": bool(ref_dom and obs_dom and ref_dom != obs_dom)},
        **semantic,
        "negation_miss_rate": _rate(semantic["missed_negations"], semantic["reference_negations"]),
        "action_match_rate": _rate(semantic["action_matches"], semantic["reference_actions"]),
        "units": units_out,
    }
