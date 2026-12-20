# Cooking Rescue · Family cookbook (Section C)

## Integration update

The review below records the original handoff. A subsequent change requires
visual state evidence for non-reduction cues. Ingredient names alone now
lead to uncertainty. This deliberately misses some valid paraphrases.

In a local experiment on 19 December 2026, the model was given a 280 px
pasta frame at 68.505 seconds and asked to assess halwa step s2 with a
constrained JSON response. It returned zero visible characters at the
120-token limit in 95.09 seconds. The app withheld advice. There was no
explicit recognition of the wrong dish. The experimental prompt and schema
were not adopted. Use the illustrated examples for demonstrations.

## Files

- `agents/rescue.py` (edited): only `decide` and the new pattern helpers changed. The prompt, fields, providers, token limit and retries are untouched. The public interface (`rescue_with`, `decide`, `parse_answer`) and the four decisions are unchanged.
- `agents/tests/test_rescue_conflicts.py` (new): 19 synthetic regression tests.
- `agents/tests/test_rescue.py` is unchanged.

## What changed in `decide`

These checks run after the existing view, completeness, food, match and blank-description checks. Each one returns `uncertain` with a specific reason:

| Case | Rule | Action given |
|---|---|---|
| VIEW `clear` but the description says the view is obscured | Steam or fog covering or hiding the food ("through steam", "foggy"); blur or out of focus; lighting words ("poorly lit", "too dark", "in shadow"); glare or "hidden by". Plain "dark brown", "dark golden" and "steam rises from" do **not** count. | Retake advice for steam, blur, dark or glare |
| FOOD `yes` but the description has no food | "empty pan/pot/kadai…", "no food", "bare pan", "without food", "nothing in", "खाली" | Photograph the food in the pan |
| Liquid fields and description disagree, on **every** step | (`LIQUID none` or `LOOK dry`) with affirmed pool/puddle/liquid/runny/watery/soupy/swimming. Or (`LIQUID pooling` or `LOOK wet`) with affirmed dry or "no liquid". Or `LIQUID pooling` with `LOOK dry`. | Default retake |
| A cue that doesn't involve liquid but describes something stopping or absent | "no longer", "not", "stops", "without", Hinglish `na`/`nahi`/`mat`, Hindi `नहीं`/`मत`. A yes/no answer cannot confirm an absence. Liquid cues such as the halwa "without milk rushing back" keep their liquid cross-check. | "Compare your pan with the cue yourself: …" |
| `CUE yes` but the description negates a cue word | For example, "The shreds are not glossy yet". With `CUE no` this remains a valid `continue`. | Compare with the cue |
| Generic description for a cue that doesn't involve liquid | The description must mention at least one content word from the cue (ASCII words compared on their first 5 letters, Devanagari words whole, stopwords removed), for both `proceed` and `continue`. "Food in a pan" or "Cooking in progress" give `uncertain`. | Retake showing the cue |
| No text at all | This happens when the model spends all 120 tokens without writing anything. The reason now reads "returned no answer" instead of "incomplete answer". | Compare with the cue yourself |

The existing problem rules were reviewed and kept:
- **Duplicate or mixed labels:** `PROBLEM` lines that conflict, or a value like "burnt, stuck", give `uncertain`.
- **Unconfirmed labels:** `burnt` or `stuck` without a matching affirmed description gives `uncertain`, and so does "not stuck".
- **Unlabelled problems:** an unlabelled burn or sticking in the description gives `uncertain`.

These valid examples still work:
- the negated absence of milk ("No milk is pooling…" gives `proceed`)
- real sticking and real burning (`correct`)
- glossy carrots (`proceed`)
- the halwa wet and dry cases
- a non-halwa onion step

## Checks

`.\.venv\Scripts\python.exe -m unittest agents.tests.test_rescue agents.tests.test_rescue_conflicts`: **58 tests, OK**, 1 skipped. The skipped test is the existing no-Pillow-only case.

I also ran `agents.tests.test_adapters agents.tests.test_engine agents.tests.test_reliability`: 75 tests, OK.

## Example

The step is `s1`, with the cue "The shreds bend easily and look glossy.":

```
VIEW: clear   FOOD: yes   MATCH: yes   LIQUID: none   LOOK: moist
CUE: yes   PROBLEM: none   SEEN: The shreds are not glossy yet.
→ uncertain: "The answer says the cue is met, but the description says it is not."
   action:   "Compare your pan with the cue yourself: The shreds bend easily and look glossy."
```

## Remaining risks

These are synthetic results only. No live accuracy is claimed.

**False negatives (too many `uncertain`):**
- **Evidence matching is by word overlap.** A correct description that paraphrases the cue ("shiny" for "glossy", "soft" for "bend easily") gets `uncertain`.
- **Mentioning the noun is enough for overlap.** Simply naming a noun from the cue ("shreds") also counts. See the false positives below.
- **Every negated cue that doesn't involve liquid now abstains**, including easy ones ("no longer raw"). Hinglish `na` is also used without negating ("alag na ho jaye"), so those cues abstain too.
- **Liquid wording is broad.** "The liquid has dried up" counts as both liquid and dryness, which is a contradiction, so it abstains. Likewise "golden onions in a little oil" is fine, but "swimming in oil" abstains on any step marked dry.
- **The obscuring list is broad.** "Hidden by" or "partly visible" abstains even when the cue area is visible.

**False positives (wrong `proceed`, `continue` or `correct`):**
- **A consistently wrong model still passes.** If the fields and the description agree but are both wrong, no rule can catch it.
- **Cue nouns pass as evidence.** For cues that don't involve liquid, mentioning a noun from the cue ("carrot shreds in a pan") passes the evidence check even if the visual state isn't described. The model's `CUE` answer is then trusted.
- **Unlisted words get through.** Obscuring phrases, empty-pan phrases and negations outside the lists ("smoke everywhere", "vessel has nothing", "hardly any") are missed. Negation only looks three words back.
- **Hindi and Hinglish descriptions are only partly covered.** The liquid, dryness and obscuring patterns are English. A Devanagari description is checked only for cue-word overlap and `खाली`.
