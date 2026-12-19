"""Frame selection over low-resolution analysis samples.

This module is pure NumPy so it can be tested without video files. The
pipeline decodes the video once, keeps a small colour thumbnail per analysis
sample, and asks `select` which samples to keep as output frames.

Image difference is measured on small colour thumbnails as the mean of the
most-changed 3% of cells (see `_local`), so local actions count.

Candidates come from four sources, each answering a different question for
the downstream model:

* event   - where did the picture change? Motion peaks (something is being
            poured, stirred or moved) and gradual drift away from the last
            stable look (milk reducing, colour darkening).
* speech  - what did the camera show while, and shortly after, the cook
            spoke? Cooks often name an ingredient seconds before adding it,
            so each segment gets a "during" pick and a "follow" pick from the
            seconds after the segment ends.
* silent  - what happened when nobody spoke? Long silent stretches are split
            into chunks and the most active sample of each chunk is offered.
* anchor  - the first and last informative views, for context.

Sources take turns (round robin) so no single source can use the whole
budget. Every pick is rejected if it is a near-duplicate of a frame already
kept. A final pass fills only large temporal gaps instead of always spending
the whole budget, because each frame costs downstream tokens.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

HARD_MAX_FRAMES = 24


@dataclass(frozen=True)
class SelectionConfig:
    """Tunable selection parameters. Times are seconds; image differences are
    mean absolute differences of 0-255 RGB thumbnails."""

    max_frames: int = HARD_MAX_FRAMES
    min_interval: float = 0.5      # densest analysis sampling
    target_samples: int = 360      # sampling gets sparser for long clips
    speech_lead: float = 1.0       # look this far before a segment starts
    speech_follow: float = 6.0     # look this far after a segment ends
    silent_chunk: float = 10.0     # one silent candidate per chunk
    min_silent_gap: float = 2.0    # shorter gaps are not treated as silent
    coverage_gap: float = 15.0     # fill gaps longer than this at the end
    change_threshold: float = 10.0 # drift from last stable look => event
    min_motion: float = 2.0        # floor for the adaptive motion threshold
    peak_window: float = 1.5       # non-max suppression radius for peaks
    settle_window: float = 2.0     # after a drift event, wait for a stable view
    duplicate_threshold: float = 4.0
    sharper_ratio: float = 1.5     # swap to a neighbour this much sharper

    def interval(self, duration: float) -> float:
        """Analysis sampling interval for a clip of `duration` seconds."""
        return max(self.min_interval, duration / max(1, self.target_samples))

    def budget(self) -> int:
        return max(1, min(HARD_MAX_FRAMES, int(self.max_frames)))


@dataclass(frozen=True)
class Pick:
    index: int
    reason: str


LOCAL_FRACTION = 0.03  # share of thumbnail cells that defines "what changed"


def _local(cell_diff: np.ndarray) -> np.ndarray:
    """Mean of the most-changed LOCAL_FRACTION of cells, per row.

    A global mean hides a spoon or hand entering a corner of the pan; the
    top few percent of cells respond to such local changes while still
    averaging away single-cell compression noise.
    """
    cells = cell_diff.shape[-1]
    k = max(1, int(round(LOCAL_FRACTION * cells)))
    return np.partition(cell_diff, cells - k, axis=-1)[..., cells - k:].mean(axis=-1)


def thumb_distance(a: np.ndarray, b: np.ndarray) -> float:
    d = np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(axis=-1).ravel()
    return float(_local(d))


def motion_series(thumbs: np.ndarray) -> np.ndarray:
    """Difference between each sample and the previous sample (0 for the first)."""
    n = len(thumbs)
    out = np.zeros(n, dtype=np.float32)
    if n > 1:
        t = thumbs.astype(np.float32)
        d = np.abs(t[1:] - t[:-1]).mean(axis=-1).reshape(n - 1, -1)
        out[1:] = _local(d)
    return out


def motion_threshold(motion: np.ndarray, config: SelectionConfig) -> float:
    """Median + 3 robust standard deviations, never below `min_motion`."""
    values = motion[1:] if len(motion) > 1 else motion
    if len(values) == 0:
        return config.min_motion
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median))) * 1.4826
    return max(config.min_motion, median + 3.0 * mad)


def detect_events(times, thumbs, motion, eligible, config: SelectionConfig):
    """Return [(index, strength, kind)] for visual events, strongest first.

    Strength is relative to the threshold that triggered it so motion peaks
    and drift changes can be ranked together.
    """
    n = len(times)
    events = []
    threshold = motion_threshold(motion, config)

    # Abrupt activity: local motion maxima above an adaptive threshold.
    for i in range(1, n):
        if not eligible[i] or motion[i] < threshold:
            continue
        lo = np.searchsorted(times, times[i] - config.peak_window, "left")
        hi = np.searchsorted(times, times[i] + config.peak_window, "right")
        window = motion[lo:hi]
        if motion[i] >= window.max() and i == lo + int(np.argmax(window)):
            events.append((i, float(motion[i]) / threshold, "motion"))

    # Gradual or abrupt state change: drift from the last stable reference.
    ref = next((i for i in range(n) if eligible[i]), None)
    i = (ref + 1) if ref is not None else n
    while i < n:
        if eligible[i]:
            drift = thumb_distance(thumbs[i], thumbs[ref])
            if drift >= config.change_threshold:
                hi = np.searchsorted(times, times[i] + config.settle_window, "right")
                settle = [j for j in range(i, hi) if eligible[j]]
                j = min(settle, key=lambda k: (motion[k], k))
                events.append((j, drift / config.change_threshold, "change"))
                ref = j
                i = j + 1
                continue
        i += 1

    events.sort(key=lambda e: (-e[1], e[0]))
    return events


def _best_in(times, motion, eligible, lo_t, hi_t, *, include_lo=True):
    lo = np.searchsorted(times, lo_t, "left" if include_lo else "right")
    hi = np.searchsorted(times, hi_t, "right")
    idx = [i for i in range(lo, hi) if eligible[i]]
    if not idx:
        return None
    best = max(idx, key=lambda i: (motion[i], -i))
    return best, float(motion[best])


def speech_candidates(times, motion, eligible, segments, threshold, config):
    """For each segment a 'during' pick and, if something moved afterwards,
    a 'follow' pick. Ranked by motion so active moments come first."""
    found = []
    for seg in segments:
        start, end = float(seg["start"]), float(seg["end"])
        during = _best_in(times, motion, eligible, start - config.speech_lead, end)
        if during:
            i, m = during
            if m < threshold:
                # Nothing moved; prefer the view at the middle of the segment.
                mid = (start + end) / 2
                lo = np.searchsorted(times, start - config.speech_lead, "left")
                hi = np.searchsorted(times, end, "right")
                idx = [k for k in range(lo, hi) if eligible[k]]
                i = min(idx, key=lambda k: abs(times[k] - mid))
            found.append((i, m, "speech-during"))
        follow = _best_in(times, motion, eligible, end, end + config.speech_follow,
                          include_lo=False)
        if follow and follow[1] >= threshold:
            found.append((follow[0], follow[1], "speech-follow"))
    found.sort(key=lambda c: (-c[1], c[0]))
    return found


def silent_intervals(segments, duration, config):
    """Stretches not covered by any segment plus its lead and follow windows."""
    covered = sorted((max(0.0, float(s["start"]) - config.speech_lead),
                      min(duration, float(s["end"]) + config.speech_follow))
                     for s in segments)
    gaps, cursor = [], 0.0
    for lo, hi in covered:
        if lo - cursor >= config.min_silent_gap:
            gaps.append((cursor, lo))
        cursor = max(cursor, hi)
    if duration - cursor >= config.min_silent_gap:
        gaps.append((cursor, duration))
    return gaps


def silent_candidates(times, motion, eligible, segments, duration, config):
    found = []
    for lo_t, hi_t in silent_intervals(segments, duration, config):
        chunks = max(1, math.ceil((hi_t - lo_t) / config.silent_chunk))
        step = (hi_t - lo_t) / chunks
        for c in range(chunks):
            best = _best_in(times, motion, eligible, lo_t + c * step, lo_t + (c + 1) * step,
                            include_lo=(c == 0))
            if best:
                found.append((best[0], best[1], "silent"))
    found.sort(key=lambda c: (-c[1], c[0]))
    return found


def select(times, thumbs, sharpness, eligible, segments, duration,
           config: SelectionConfig | None = None) -> list[Pick]:
    """Choose at most `config.budget()` sample indices, sorted by time.

    times      (n,) ascending sample timestamps in seconds
    thumbs     (n, h, w, 3) small RGB thumbnails
    sharpness  (n,) focus measure, larger is sharper
    eligible   (n,) bool, False for black, blank or washed-out samples
    segments   [{start, end, text}] already validated speech segments
    """
    config = config or SelectionConfig()
    times = np.asarray(times, dtype=np.float64)
    n = len(times)
    if n == 0:
        return []
    eligible = np.asarray(eligible, dtype=bool)
    if not eligible.any():
        # A blank video still gets context frames; nothing is hidden.
        eligible = np.ones(n, dtype=bool)
    sharpness = np.asarray(sharpness, dtype=np.float32)
    budget = config.budget()
    motion = motion_series(thumbs)
    threshold = motion_threshold(motion, config)

    chosen: dict[int, str] = {}

    def sharpen(i):
        best = i
        for j in (i - 1, i + 1):
            if 0 <= j < n and eligible[j] and j not in chosen and \
                    sharpness[j] > config.sharper_ratio * max(sharpness[best], 1e-6):
                best = j
        return best

    def try_add(i, reason, refine=True):
        if len(chosen) >= budget:
            return False
        if refine:
            i = sharpen(i)
        if i in chosen:
            return False
        if any(thumb_distance(thumbs[i], thumbs[k]) < config.duplicate_threshold
               for k in chosen):
            return False
        chosen[i] = reason
        return True

    sources = [
        [(i, kind) for i, _, kind in detect_events(times, thumbs, motion, eligible, config)],
        [(i, kind) for i, _, kind in
         speech_candidates(times, motion, eligible, segments, threshold, config)],
        [(i, kind) for i, _, kind in
         silent_candidates(times, motion, eligible, segments, duration, config)],
    ]
    cursors = [0] * len(sources)
    while len(chosen) < budget and any(c < len(s) for c, s in zip(cursors, sources)):
        for k, source in enumerate(sources):
            # Each turn a source places at most one frame, skipping duplicates.
            while cursors[k] < len(source):
                i, reason = source[cursors[k]]
                cursors[k] += 1
                if try_add(i, reason):
                    break

    idx = np.flatnonzero(eligible)
    try_add(int(idx[0]), "anchor-first", refine=False)
    try_add(int(idx[-1]), "anchor-last", refine=False)

    # Fill only large gaps, nearest eligible sample to the gap middle.
    while len(chosen) < budget:
        marks = [0.0] + sorted(float(times[i]) for i in chosen) + [duration]
        gaps = sorted(((b - a, a, b) for a, b in zip(marks, marks[1:])), reverse=True)
        added = False
        for size, a, b in gaps:
            if size <= config.coverage_gap:
                break
            inside = [i for i in idx if a < times[i] < b]
            for i in sorted(inside, key=lambda i: abs(times[i] - (a + b) / 2)):
                if try_add(int(i), "coverage", refine=False):
                    added = True
                    break
            if added:
                break
        if not added:
            break

    return [Pick(i, chosen[i]) for i in sorted(chosen)]
