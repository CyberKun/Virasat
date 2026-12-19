# ASR scoring helper (Sprint 3, Section B)

`media/asr_score.py` compares a hand-made reference transcript with Whisper output. It is an offline evaluation helper only: nothing in the app pipeline calls it, and it never filters or changes transcripts. It needs only the Python standard library and `media/directions.py`, so it runs in the root `.venv`.

## Interface

```python
from media.asr_score import score_transcript
report = score_transcript(reference, observed, *, fold_spelling=False)
```

- **Inputs.** `reference` and `observed` are lists of `{start, end, text}` with times in seconds, in any order.
- **Return value.** A JSON-safe dict of counts, rates, timestamps and labels. No transcript words are copied into it.
- **Errors.** Malformed segments raise `ValueError`: a non-list, a missing text string, a non-finite or boolean time, a negative start, or an end before its start. More than 3000 words per side also raises `ValueError`.
- **Inputs are not mutated.**

## Definitions

### Words

Each side is flattened into one word stream, ordered by `(start, end)`. Segment boundaries and list order are ignored, so split, merged and shifted segments do not change the word counts.

A word is a whitespace-separated chunk compared in a normalised form:
- case folded and NFKC-normalised;
- Devanagari nukta and chandrabindu folded, zero-width characters dropped;
- edge punctuation and the danda removed, and inner apostrophes removed ("don't" becomes "dont");
- separators between digits kept (`2-3`, `1/2`).

Two things are deliberately not done:
- **No transliteration.** Devanagari and Roman words never match each other. A script difference is reported, not guessed away.
- **No spelling folding by default.** `fold_spelling=True` folds Romanised variants (cheeni/chini, daal/dal). The result records which mode was used.

### Alignment and WER

Words are aligned with Levenshtein alignment at unit cost. Ties go to match or substitution first, then deletion, then insertion, so results are deterministic.

- `wer` = (substitutions + deletions + insertions) / reference words, rounded to 4 decimals.
- `wer` is `null` when the reference has no words.

### `status`

| Value | Meaning |
|---|---|
| `scored` | Both sides have words |
| `reference_unavailable` | The reference is `None` or `[]`, including silence with no reference |
| `reference_has_no_words` | The reference has segments but they contain only punctuation or whitespace |
| `observed_empty` | The reference has words but the output does not. All reference words count as deletions and WER is 1.0; empty output is never treated as success |

### Meaning-level counts

The reference is split into instruction units with `directions.group_segments`, and each unit is classified with `directions.classify`. The observed counterpart of a unit is the observed words that the alignment pairs with that unit's reference words, plus any insertions between them. If every word of the unit was deleted, the counterpart is empty and counts as missed.

| Key | Meaning |
|---|---|
| `reference_negations` / `missed_negations` | The reference unit is negated; the observed counterpart is not |
| `added_negations` | The observed counterpart is negated but the reference is not |
| `reference_measurements` | Units with a measurement |
| `missed_measurements` | No measurement survives in the observed counterpart |
| `changed_measurements` | A measurement survives but its (numbers, unit) pairs differ, e.g. do → das chammach, or katori → chammach |
| `reference_actions` / `action_matches` / `action_mismatches` | The reference unit has an action; the observed action is the same, or different or `None` |
| `negation_miss_rate`, `action_match_rate` | Ratios of the above; `null` when the denominator is 0 |
| `scripts` | Word counts per script for each side, and `mismatch` when the dominant scripts differ |
| `units` | Per reference unit: `start`, `end`, word count, alignment errors, `[ref, obs]` action and negation labels, and measurement status. No text |

## Example

```python
score_transcript([{"start": 30, "end": 32, "text": "Abhi cheeni mat daalna."}],
                 [{"start": 30, "end": 32, "text": "Abhi cheeni daalna."}])
```

Returns, in part:

```python
{"status": "scored", "wer": 0.25, "deletions": 1, "reference_negations": 1,
 "missed_negations": 1, "negation_miss_rate": 1.0, "action_matches": 1, ...}
```

The action still matches ("add"), and that is the danger the negation count exists to show.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest media.tests.test_asr_score
# Ran 25 tests in 0.06s  OK
```

The tests cover:

| Area | What is checked |
|---|---|
| Boundaries and order | Split speech with shifted boundaries, merged segments, unsorted input and reversed list order: all give WER 0 |
| Word errors | Exact substitution, deletion and insertion counts; deterministic alignment |
| Negation | Missing "mat", a negation split across reference segments, an added negation |
| Quantities | Changed number, changed unit, dropped measurement; quantity extraction (imperative "do" is not 2; durations are not quantities) |
| Actions | Repeated actions with one occurrence lost; a wrong action |
| Empty and unavailable | No reference (`None` and `[]`); silence on both sides; a punctuation-only reference; empty, whitespace or punctuation-only output scored as WER 1.0 and not success |
| Invalid input | Malformed segments and the size limit |
| Unicode and scripts | NFD, precomposed ड़, dropped nukta and extra punctuation give WER 0; Devanagari against Roman gives WER 1.0 with `mismatch` true while negation and action checks still agree; spelling folding is opt-in |
| Privacy | No transcript word appears in the JSON output, and inputs are unchanged |

All test transcripts are short synthetic sentences. The numbers they produce check the arithmetic and say nothing about Whisper's accuracy.

**Speed** (synthetic input, this laptop): 0.50 s for 900 words, which is about 300 s of speech, and 4.7 s at the 3000-word cap. The alignment table grows with the square of the word count, which is why longer excerpts are refused.

## Limitations

- **WER depends on the reference conventions.** Spelling, script choice, and how fillers and repetitions are written all change the score. The scorer cannot tell a real ASR error from a different but valid spelling, unless you pass `fold_spelling=True`, which also hides some real errors.
- **Mixed-script references.** If the reference writes Hindi in Devanagari and Whisper writes it in Roman letters, every such word counts as a substitution. That is reported through `scripts.mismatch` and never fixed by guessing.
- **The meaning-level counts inherit `classify` errors.** The `classify` rules are tuned on synthetic sentences only. A unit whose reference itself is misclassified yields misleading counts. The `units` labels let you spot this without exposing text.
- **Fixed counterpart spans.** Insertions just outside a unit's aligned words are not included in its observed counterpart. Large boundary disagreements can therefore move an inserted "mat" into the neighbouring unit.
- **Unit grouping comes from `group_segments`.** It relies on pause and keyword heuristics, so how a reference is split into segments can change the number of units.
- **No timing score.** Segment times are used only to order words. There is no word-level time alignment and no timestamp-error measure.
