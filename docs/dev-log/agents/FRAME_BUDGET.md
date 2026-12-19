# Frame budget (Sprint 3, Section C)

`agents/frame_budget.py` chooses which existing frames a small local vision model should see. The choice is guided by timestamped speech. It uses only the standard library plus `media.directions.classify`. It makes no model calls and does no image I/O.

## Interface

```python
from agents.frame_budget import select_frames
frames = select_frames(observations, limit=1)   # -> list of original frame dicts
```

- **Input:** `observations` has the `contracts/observations.json` shape. It uses `segments` (start, end, text) and `frames` (at, path, …). A missing `segments` or `frames` list counts as empty.
- **Output:** up to `limit` of the **original** frame dicts. They are the same objects, in chronological order, with no duplicates (the first frame wins for a repeated `at`). The input is never mutated.
- **Empty result:** `[]` when there is no speech, no frames, `limit == 0`, or no affirmative visible action near any frame. A caller should then skip vision rather than pick a frame blindly.
- **Errors:** `ValueError` for a limit that is not an `int` in 0..24 (bools and floats included), or for malformed observations. Malformed means:
  - non-list `segments` or `frames`
  - a segment without string text, or with non-finite times, or with `start > end`
  - a frame without a finite `at`
  - more than 300 segments or 96 frames
- **Cost:** bounded at 300 × 96 comparisons plus one `classify` call per segment. On the saved pasta observations it took about 20 ms on this laptop, measured once.

## Ranking

1. **Linking frames to speech.** A frame links to a segment when it falls inside it, up to 1 s before it starts, or up to 2 s after it ends. Frames in long pauses or farther from speech get no link.
2. **Which segments can support a frame.** The segment must be affirmative and visibly testable:
   - `classify` finds **mix, pour, knead, roll, chop, add or reduce**, or
   - the cook points at an amount or manner: `itna`, `aise`, `is tarah`, `like this`, `this much`, `इतना`, `ऐसे`.
3. **Which segments never support a frame:**
   - negated directions, using `classify` plus the stricter English check from `draft.py`
   - questions
   - chatter
   - purely spoken measurements ("do chammach cheeni")
   - `heat` or `other` verbs on their own (cook, wait, serve)
4. **Negated segments.** A frame *inside* a negated segment is excluded entirely, because it would show what not to do.
5. **Score.** The score adds the action weight (3, or 2.5 for reduce, or 2 for a gesture with no verb), a shortness score (0–2) and a 1-point gesture bonus. It subtracts 0.75 per second outside the segment and 1 point for speech cut off with "…". Shortness falls from 2 to 0 as the segment grows from 1.5 s to 9 s, or from 6 to 30 words.
6. **Ties.** Ties go to the smaller gap, then the shorter segment, then the earlier frame. The result is deterministic.
7. **Spreading frames.** Each segment gets one frame first. Only then do extra frames from the same segment fill the remaining budget.

## Tradeoffs

- **Speech-guided only.** Silent cooking, such as the fried-rice and spaghetti clips with no speech, gets `[]`. A motion-based selector would be needed for those, and is out of scope here.
- **A narrow action set.** `heat` and `other` are excluded to protect a one-frame budget from "I'm cooking today" and "wait". The cost is that a frame of plating ("serve") or washing is never chosen.
- **The gesture bonus is small.** It decides ties between equally good actions. It does not let a long, rambling gesture line beat a short, clear action.
- **Erring towards exclusion.** The extra English negation check also drops "stir without the lid". Losing a candidate frame is cheaper than showing the model a contradicting one. Hindi negation is left to `classify`, which correctly keeps until-clauses such as "jab tak doodh sukh nahi jaata".
- **Timing windows.** The 1 s before and 2 s after windows are judgement calls, roughly following `review_clip.nearest`. They have not been tuned on real clips.

## Tests

`.\.venv\Scripts\python.exe -m unittest agents.tests.test_frame_budget`: **23 tests, OK.**

What the tests cover:
- **Saved pasta observations:** "Combine them." at 68.43–69.55 s wins with frame 68.5, and a budget of 6 still returns only that frame. The returned dict is the original object and the input is unchanged.
- **Ranking:** a gesture beats an equally good action; a gesture with no verb beats a spoken measurement; a short action beats a long rambling one; stirring beats waiting; a frame inside a segment beats one after it; a cut-off line ranks lower; frames spread one per segment first.
- **Hindi and Hinglish:** a Devanagari action, a Devanagari gesture, an until-clause that is not negation, and punctuation-free Hinglish.
- **Exclusions:** negated directions (including Hindi `mat`), a frame inside a negated segment next to a positive line, chatter, measurement-only lines, questions, long pauses, frames too far before or after speech, and no speech or blank speech.
- **Inputs:** empty inputs, `limit=0`, invalid limits, eight malformed-input cases, duplicate frames and determinism.

On the other saved clips, as a fixture spot check only: smoothie ("Thank you."), fried rice and spaghetti (no speech) all return `[]`. These are fixture results, not accuracy claims.

## Limitations

- The rules are only as good as `classify` and the gesture word list. Unlisted pointing words or verbs are missed.
- The selector trusts the transcript's timing. Shifted Whisper boundaries move the windows.
- Nothing here checks image content: a blurred or steamy frame can still be chosen. The vision step (`brief.py` or `rescue.py`) has to reject it.
- The weights are untuned. Codex's live benchmark should decide whether `limit=1` or `limit=2` fits the laptop.

## Example

```python
>>> obs = {"duration": 10, "segments": [
...     {"start": 0, "end": 2, "text": "Ab gajar daal do."},
...     {"start": 5, "end": 7, "text": "Isko aise hilao."},
...     {"start": 8, "end": 9.5, "text": "Doodh mat daalna."}],
...   "frames": [{"at": 1, "path": "a.jpg"}, {"at": 6, "path": "b.jpg"}, {"at": 9, "path": "c.jpg"}]}
>>> [f["path"] for f in select_frames(obs)]        # gesture wins the single slot
['b.jpg']
>>> [f["path"] for f in select_frames(obs, 3)]     # negated line never supplies a frame
['a.jpg', 'b.jpg']
```

## For Codex

The selector is not wired in. Two ways to use it:
- **Brief or quick path:** choose the one frame with `select_frames(obs, 1)` before `load_frames`.
- **Full recipe path:** set `observations["frames"] = select_frames(obs, k)` before `build_recipe`. Evidence citations stay valid, because the chosen frames are original entries with exact timestamps.
