# Spoken stopping cues (`agents/cues.py`)

## Interface
`spoken_cue(text: str) -> str | None`

Returns the cook's own description of the change to watch for, as an exact, contiguous slice of `text`. The slice keeps the original case, script, spelling, conditional word and any negation inside the cue. Anything else returns `None`. The function needs only the standard library, `media.directions.normalise`/`skel` and `agents.engine.has_banned_claim`. It makes no model calls, and `draft.py` is unchanged.

```python
>>> spoken_cue("Ghee daal ke bhuno jab tak ghee alag na ho jaye.")
'jab tak ghee alag na ho jaye'
>>> spoken_cue("Jab aisa ho jaaye tab cheeni daalna.")   # "like this" is not a description
None
```

## How it decides
1. **Whole-instruction abstain.** It returns `None` for questions (a `?`, or opening words such as *kya, kab, how*, or *when do*), unsafe claims (`has_banned_claim`), non-strings, blank input and input over 2,000 characters.
2. **Candidate clauses.** These are found on the original text with character offsets:
   - English *until/till*, and *when/once/after/as soon as*.
   - Hindi/Hinglish *jab tak …*, ending at the last subjunctive word such as *jaye, ho, lage* or *जाए*.
   - *jab … tab/to*.
   - The *<state> hone tak* form, in Roman or Devanagari script.

   A clause ends at punctuation, *then/phir/tab*, a reason (*because, before*), a duration tail (*about 5 minutes*), a heat phrase (*on low heat*), or a new command. In unpunctuated speech, that means *… crackle add the onions*.
3. **Observable test.** A candidate is kept only if it names a visible, audible or tactile change from a fixed vocabulary:
   - colour: golden, brown, *sunehra*, *लाल*
   - texture: soft, thick, glossy, *naram*, *gaadha*, *नरम*
   - liquid behaviour: pooling, bubbling, boiling, *ubalna*, *उबलना*
   - fat separating: *alag*, *tel chhodna*, *छोड़ना*
   - sound: sizzle, crackle, splutter, *chatakna*
   - sticking or leaving the sides, springing back

   These are **not** observable on their own: durations, whistle counts (treated as durations, as in `media/directions.py`), heat settings, *done*, *ready*, *garam*, *aisa* (like this), and smell.
4. **Negation.**
   - Negation inside the cue is kept, as in *na ho jaye* and *no longer sticks*.
   - A negated main clause is allowed for *until / jab tak / hone tak*, because *Don't add sugar until …* and *Sugar mat daalna jab tak …* both mean "wait for this".
   - It abstains for *when/once/jab … tab*, where a negation usually turns the clause into a warning (*Don't add salt when the oil is smoking*).
   - Any cue about burning or blackening is rejected.
5. **Ambiguity.** Nested candidates collapse to the widest one. If zero or two or more separate cues remain (*Fry until golden and then cook until soft*), the result is `None`.

## Tests
Run from the repository root:

`.\.venv\Scripts\python.exe -m unittest agents.tests.test_cues`

Result: 7 test methods, **OK**. They cover 46 distinct synthetic sentences:
- **23 with a cue:** English, Romanised Hindi, Hinglish and Devanagari, including punctuation-free speech and negated commands.
- **23 without:** durations, whistle counts, heat settings, *aisa*, vague quantities, questions, safety claims, chatter, plain commands, burning, two competing cues, a fragment, and empty input.

Every returned value is checked to be a literal substring of its input. These results are on synthetic cases only and say nothing about accuracy on real transcripts.

## Limitations
- The vocabulary is a fixed list, so unlisted descriptions (*until it looks like lava*) return `None`. That is by design: the function would rather say nothing than invent a stopping point.
- *garam* (hot oil), smell and pressure-cooker whistles are excluded, even though cooks use them. Codex may decide to accept audible whistles.
- The start of a *hone tak* span is a heuristic: up to 4 words back, stopping at a postposition such as *ko*. It can include the subject (*masala tel chhodne tak*) or drop it (*gajar ko naram hone tak* gives *naram hone tak*).
- Only one instruction is handled at a time. Whisper segments should be grouped first, for example with `media.directions.group_segments`.
- English *when/once* clauses rely on punctuation or a recognised command verb to end. Long unpunctuated run-ons over 14 tokens return `None`.

## Example integration (for Codex)
In `draft.extract_steps`, after building `text`, call `cue = spoken_cue(text)`. When the result is not `None`, it can replace the generic cue "Replay the cook's words…", because it is a verbatim quote that is already covered by the step's speech evidence.
