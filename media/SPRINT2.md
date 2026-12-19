# Sprint 2 · Section B: Hindi and Hinglish directions

This sprint adds `media/directions.py`, a rule-based reader for spoken cooking instructions in Romanised Hindi, Devanagari, English and mixed text. It is pure Python with no dependencies. No model was loaded, nothing was installed or downloaded, and no external service was called.

## Changed files

| File | Change |
|---|---|
| `media/directions.py` | **New.** `classify(text) -> dict` and `group_segments(segments) -> list[list[dict]]` |
| `media/tests/test_directions.py` | **New.** 20 tests: fixture labels, negation safety, dal/daal, Unicode, grouping invariants, speed |
| `media/tests/fixtures/directions_*.json` | **New.** 153 labelled sentences in five sets (see below) |
| `media/tests/fixtures/grouping.json` | **New.** 18 Whisper-style segment sequences with the expected groups |
| `media/SPRINT2.md` | This report |

`extract()`, `pipeline.py`, `selection.py` and the existing tests are unchanged. Someone else edited `media/transcribe.py` between sprints so that it falls back to `faster-whisper-tiny` when `small` is missing. I left that edit as it was.

## Interfaces

```python
from media.directions import classify, group_segments

classify("Abhi cheeni mat daalna.")
# {'action': 'add', 'vague': False, 'negated': True, 'measurement': False}

group_segments([{"start": 10.0, "end": 11.2, "text": "Jab tak doodh"},
                {"start": 11.3, "end": 12.6, "text": "sukh nahi jaata"},
                {"start": 12.8, "end": 14.5, "text": "tab tak chalate rehna"}])
# [[<the same three dicts>]]
```

### `classify(text)`

It returns exactly four keys, in this order:

| Key | Values and meaning |
|---|---|
| `action` | `mix`, `pour`, `knead`, `roll`, `chop`, `add`, `heat`, `reduce` or `other` (a kitchen verb outside those groups, such as wash, soak, cover, serve or wait), or `None` when no kitchen verb is present ("Ek chutki elaichi") |
| `negated` | True when the text tells the cook not to do something, or to stop ("mat daalna", "do not add", "gas band kar do") |
| `vague` | True when an amount or target state is given only by an imprecise or pointing word: thoda, itna, andaze se, to taste, "aisa colour", or a range such as "ek dedh katori" or "2-3 chammach" |
| `measurement` | True when a number or article comes with a unit or a countable item: "do chammach", "ek chutki", "half a cup", "two onions", "mutthi bhar" |

How the rules decide:
- **Main clause first.** The verb of the main clause wins over a verb inside a condition: "jab tak … tab tak chalate rehna" gives `mix`.
- **Finite verbs first.** Within a clause, a finite verb wins over a participle or a "-ke" form: "kaat ke daal do" gives `add`.
- **Negation in conditions and side clauses does not count.** Until-clauses ("jab tak doodh sukh nahi jaata"), purpose or consequence clauses ("so it doesn't stick", "warna jal jayega"), "nahi to", an emphatic "na" ("daal do na") and "without" are not treated as negative instructions.
- **Negated stops and reminders are positive.** "Don't stop stirring", "gas band mat karna" and "mat bhoolna" all mean keep doing it.
- **Any negated clause makes the whole text negated.** Negative instructions are never hidden by a positive clause next to them.
- **Durations are not amounts.** "5 minute", "3 seeti", "do baar" and "thodi der" are neither measurements nor vague amounts. Flame levels ("kam aanch") are not vague amounts.
- **A measurement is not a standard amount.** `measurement=True` only means an amount was stated; katori, glass and chammach sizes vary between households.
- **Input errors.** Non-string input raises `TypeError`. Text beyond 4000 characters is ignored.

### `group_segments(segments, *, max_pause=2.0, max_span=25.0, max_segments=6)`

It returns the caller's own segment dicts in their original order, each exactly once. Flattening the groups gives back the input list (the same objects), so no text or timestamp is rewritten, merged, invented or duplicated. Malformed input raises `ValueError`: a non-list, a missing text string, a non-finite or boolean time, or an end before its start.

A segment starts a new group when any of these hold:
- the pause before it is longer than `max_pause`;
- the group would go over `max_segments` segments or `max_span` seconds;
- it begins with a step opener: "ab", "phir", "then", "uske baad", "sabse pehle", and the Devanagari equivalents;
- the previous group is a complete instruction and the new segment is one too.

A segment joins the previous group when any of these hold:
- the group ends on an open word (ko, aur, mein, jab tak, the, and, into);
- the group is only a condition still waiting for its main clause;
- the segment can't start an instruction (tab, warna, nahi to, until, so that);
- it supplies the verb for a verbless lead-in ("Abhi cheeni" + "mat daalna");
- it is a verbless tail after an instruction that has no end punctuation ("daal do" + "thoda sa").

### Unicode handling

Matching uses a private copy of the text: NFKC, Latin accents removed, Devanagari nukta and chandrabindu folded, zero-width characters and apostrophes removed, case folded, and Devanagari or full-width digits converted to ASCII. Common Romanised spelling variants are also folded: cheeni/chini, daal/dal, doodh/dudh, zyada/jyada, warna/varna, phir/fir, chammach/chamach. The ASR text itself is never normalised, and a test checks that a string NFC would change is returned unchanged.

### Lentils (dal) versus adding (daal do)

Both spellings fold to `dal`. The bare word counts as a lentil when:
- a lentil name comes before it (moong, masoor, chana, toor, urad, …), or
- a postposition or noun comes after it (ko, ki, mein, aur, chawal, makhani, …).

Otherwise, when it is followed by an auxiliary (do, dijiye, dena, …), it counts as "add". Inflected forms such as daalo, daaliye, daalna and daalkar are always "add".

Results:
- "dal daal do" gives add.
- "dal ko pakao" gives heat.
- "dal mat dalo" gives add, negated.
- "Moong dal" gives `None`.

## Offline evaluation data

All sentences are synthetic: I wrote them and labelled them myself. They are not transcripts of real recordings. The sets cover:
- Romanised, Devanagari, English and mixed text;
- household units (katori, chammach, chutki, mutthi, glass, pao), Hindi fractions (sava, dedh, dhai, paune) and English compound fractions;
- ranges and deictic amounts;
- conditionals and until-not clauses, negatives, stop instructions and double negatives;
- purpose and consequence clauses;
- English verbs inside Hindi ("add kar do", "beat karo", "boil mat karna") and context-dependent verbs ("gas chala do" is heat, "mixer chala do" is mix, "tadka lagao" is heat);
- punctuation-free and broken ASR fragments ("the sugar not now later", "chini dal do aur").

**Scoring history.** A score is only meaningful the first time a set is used, so here is each set's history. A set's later scores were reached by changing rules after seeing its failures.

| Set | Cases | When written | First-pass exact match | Now |
|---|---|---|---|---|
| `directions_holdout` | 36 | Before the code (same author, so not independent) | 36/36 | 36/36 |
| `directions_core` | 29 | After the code; the ten Sprint 2 examples × 3 scripts, plus dal/daal pairs | 28/29 | 29/29 |
| `directions_challenge` | 31 | After the code | 27/31 | 31/31 |
| `directions_blind` | 32 | After the challenge fixes | 27/32 | 32/32 |
| `directions_final` | 25 | Frozen for first scoring, then used for regression | **24/25** | 25/25 after sequence fix |
| `grouping` | 18 sequences | After the code | 18/18 | 18/18 |

**First-pass misses that led to rule fixes:**
- "keep the flame low" (no action found)
- "daalo aur" read as lentil dal
- "kaddukas karenge" (future tense not recognised)
- "jalne dena" (not recognised as a verb)
- "halka sa" not marked vague
- "gaadha hone tak pakaen" read as reduce
- "without burning" treated as a negator
- "switch off" missed
- "mat bhoolna" read as a negative
- "one to one and a half" not treated as a range

**First-pass miss, since fixed.** The parser treated "gud daalne se pehle aanch band kar dena" as adding jaggery. It now recognises turning off the heat as the main action. The first-pass score remains 24/25. The fixture retains the original prediction.

## Test commands and results

Run from the repository root:

```powershell
media\.venv\Scripts\python.exe -m unittest media.tests.test_directions -v
#   Ran 20 tests in 1.2s  OK
media\.venv\Scripts\python.exe -m unittest discover -s media/tests -t .
#   Ran 58 tests in 20.5s  OK (skipped=3)
#   (38 Sprint 1 pipeline tests + 20 new; the 3 skips are the opt-in real-model tests, not run)
.\.venv\Scripts\python.exe -m unittest media.tests.test_directions
#   Ran 20 tests  OK   (root env; directions.py needs only the standard library)
agents\.venv\Scripts\python.exe -c "import media.directions as d; print(d.classify('Abhi cheeni mat daalna'))"
#   {'action': 'add', 'vague': False, 'negated': True, 'measurement': False}
```

Besides the fixture labels, the property tests check that:
- every negated fixture sentence stays negated with a positive clause added before or after, in upper case, and with a `।` ending;
- until-not, purpose and "don't stop" sentences are not negated;
- the dal/daal pairs come out right;
- NFD, missing nukta, zero-width non-joiner and chandrabindu spellings classify the same as the standard form;
- Devanagari and full-width digits are read as numbers;
- durations and whistle counts are not measurements, and imperative "do" is not the number two;
- empty, emoji and 100,000-character inputs are handled, and non-string input raises `TypeError`;
- grouping returns the same objects without changing them and rejects invalid input;
- a 14-second unpunctuated Whisper segment that `normalize_segments` splits on word timestamps regroups into instruction-sized groups, with text and timestamps intact.

**Speed.** 0.50 ms per `classify` call (153 fixture texts × 20 runs) and 75 ms for `group_segments` on 100 segments. That is negligible next to transcription.

## Remaining risks

- **These are fixture results only.** They say nothing about accuracy on real cooks or real Whisper output. Every sentence was written by the same author as the rules, and four of the six sets were used for tuning. Expect lower accuracy on real speech.
- **Whisper output for Hinglish is unpredictable.** It may write Hindi in Devanagari, Urdu script, or mangled English ("daal do" may come out as "doll do"). Urdu script and phonetic English mishearings are not covered. Mishearings of a negator ("mat" heard as "mut" or "much") can turn a negative instruction into a positive one; the rules cannot detect that.
- **Hand-written word lists.** Any verb or unit missing from them gives `action=None` or `measurement=False`. Regional terms beyond common Hindi kitchen words (Marathi, Bengali, Tamil, Punjabi) are not covered.
- **Sequence words.** The parser recognises leading infinitives with se pehle and ke baad. More complex word orders and transcription errors remain untested.
- **Grouping limits.** Grouping uses pauses and words only. The 2.0 s pause threshold is a guess; real cooks pause mid-sentence while working. Questions ending in `?` close a group.
- **What `negated` does not cover.** `negated` reports instruction negation only. "Cheeni kam daalna" (add less sugar) is `vague` and not negated, so downstream code must not treat it as permission for a full amount.

## Integration

The draft builder uses classify and group_segments, retains original timed quotes, asks about vague quantities, and excludes negated directions from visual matching.
