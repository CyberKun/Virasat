# Section C · Sprint 2 report

## Summary

- `local_pipeline.assess` now uses **Cooking Rescue** (`agents/rescue.py`). It makes one plain-text call with one image and fixed decision rules. It no longer asks for 14-field JSON, the same structured approach that timed out at six frames and returned empty output at two.
- `proceed`, `continue` and `correct` each need visual evidence that is explicit and consistent. Everything else is `uncertain` with a specific retake instruction.
- When the model is unreachable or misses its deadline, the call raises `RuntimeError` (503). No assessment is produced without a model answer.
- Full-recipe generation now validates evidence ids and container types, and fails closed on empty or truncated output. It also collapses duplicate steps and refuses to cite "unseen" frame notes. The positive-verdict rule is unchanged.
- Every real model call has a wall-clock deadline and logs `role`, `outcome` and `elapsed` only.
- No live model was run and no Ollama or Whisper weights were loaded. All results below come from injected fixtures and say nothing about real accuracy.

## Findings that shaped the design

- The architect's runs showed structured JSON failing on CPU: six frames took over 300 s and two frames gave empty output. One-frame plain-text streaming worked and recognised stirring. The photo check therefore uses the working pattern: one image, short text, Strands `Model.stream`.
- A 2B model cannot be trusted to pick the decision. It is asked for eight labelled observations (`VIEW, FOOD, MATCH, LIQUID, LOOK, CUE, PROBLEM, SEEN`), and the code decides. A `DECISION:` line from the model is ignored.
- For the halwa milk step, free liquid is the deciding evidence. The cue mentions a spatula trail and milk rushing back. When a cue concerns liquid or reduction (`milk`, `trail`, `pool`, `dry`, `thick`, `doodh`…), the liquid fields and the `SEEN` sentence must agree with the cue answer before the check returns `proceed` or `continue`.

## Changes (agents/ only; `draft.py` untouched)

| File | Change |
|---|---|
| `rescue.py` (new) | Photo preparation, a lenient but conservative line parser, and the decision rules below. |
| `strands_provider.py` | New `rescue` role: a bounded `Model.stream` call returning `{"text", "truncated"}`, capped by tokens, by 1200 characters and by the deadline. New optional `deadline` covers native, agent and brief calls. Each call logs role, outcome and elapsed time. |
| `engine.py` | Adds the `rescue` role. Empty provider results raise `ValueError`. `norm_id` accepts `s02`, `segment 2` and `F-1`, but the target must still exist and the quote must still be verbatim. A non-list `steps`, `frames` or `alignments` raises `ValueError`. Duplicate instructions are collapsed. A frame note saying the frame is unclear or nothing is visible is not citable, and neither is a frame described twice differently. Structured `assess` (the Bedrock path) now abstains on malformed output instead of raising. |
| `brief.py` | The one-frame observation is capped at 64 tokens and 400 characters. `<think>` blocks are stripped, and "can't tell", "blurry" or "too dark" answers are marked unusable. The interface used by `draft.py` is unchanged. |
| `ollama_local.py` | `MAX_TOKENS["rescue"]=120`, rescue `num_ctx` capped at 4096. New settings `deadline` (`VIRASAT_OLLAMA_DEADLINE`, default 300 s) and `rescue_deadline` (`VIRASAT_RESCUE_DEADLINE`, default 120 s). `provider(..., deadline=)`. Loopback, cloud-name, no-pull and vision-capability checks are unchanged. |
| `local_pipeline.py` | `assess` runs `rescue_with` with the rescue deadline. Signatures are unchanged. |
| `requirements.txt` | Documents `pillow==13.0.0`, the same pin as `media/`. **Not installed into `agents/.venv`**, following the Sprint 2 "use installed dependencies" rule. |
| `tests/` | New `test_rescue.py` and `test_reliability.py`. Assess tests updated for the abstain policy, and a streaming fake added for the Ollama tests. |

### Cooking Rescue rules (`rescue.decide`)

**Before any model call:**
- An unreadable JPEG raises `ValueError`.
- A photo under 120 px on the short side gets `uncertain`.
- With Pillow installed, these also get `uncertain`:
  - very dark photos (mean luma < 35)
  - washed-out photos (mean > 235)
  - flat or fogged photos (luma standard deviation < 10)
- With Pillow, the photo is EXIF-transposed, shrunk to a 448 px long side and re-encoded, which drops EXIF and location data.
- Without Pillow, only photos up to 640 px are sent. Larger ones raise `RuntimeError` rather than sending a full-size phone photo.

**After the single call**, the checks run in order. The first that fails gives `uncertain`:
1. Conflicting duplicate lines.
2. `VIEW` other than `clear`, with an action matched to the cause: steam, blur, dark, far or unrelated.
3. A missing required field (`VIEW`, `FOOD`, `MATCH`, `CUE`, `SEEN`). This also covers empty, garbage, truncated and echoed-template replies.
4. `FOOD` other than `yes`.
5. `MATCH` other than `yes`, which handles unsupported dishes such as pasta: "Check you are on the right step…".
6. A `SEEN` description that is too short, says it can't see, contains safety or doneness claims, or contains a URL.

**Decisions:**
- **correct:** `PROBLEM` is `burnt` or `stuck` **and** `SEEN` describes it without negation ("not burnt" does not count). The action is to lower the heat and stir from the bottom.
- **Unclear problem:** an unclear or missing `PROBLEM` blocks `proceed`. Only `continue` is still allowed.
- **Unclear cue:** `CUE: unclear` gives `uncertain`, with an action asking for a photo that shows the step's own cue.
- **Reduction cue, proceed:** `CUE yes`, `LIQUID none`, `LOOK dry/moist`, and `SEEN` does not mention liquid (negation-aware).
- **Reduction cue, continue:** `CUE no` with pooling, wet or a little liquid, unless `SEEN` describes only dryness.
- **Reduction cue, otherwise:** any other combination is a contradiction and gives `uncertain`.
- **Other cues:** `CUE yes` with `PROBLEM none` gives `proceed`, and `CUE no` gives `continue`.
- **Wording:** every reason quotes the model's observation ("The check saw: “…”"). `continue` actions point back to the recipe's own cue, so guidance is not invented. There are no times, temperatures or safety claims.

## Tests

| Command | Result |
|---|---|
| `agents\.venv\Scripts\python.exe -m unittest discover -s agents/tests -t .` | **115 tests, OK.** 3 skipped because Pillow is not in `agents/.venv` |
| `.\.venv\Scripts\python.exe -m unittest discover -s agents/tests -t .` (root env has Strands and Pillow) | **115 tests, OK.** 1 skipped, the no-Pillow-only test |
| `.\.venv\Scripts\python.exe -m unittest test_contract test_draft test_integration test_review` | **14 tests, OK**, after these changes |

The scenarios are injected text replies imitating short small-model answers:
- **Halwa, step s2:** wet halwa gives `continue`, dry trail gives `proceed`, and a little milk left gives `continue`.
- **Image problems:** steam, blur, dark, too far, irrelevant or no food, and pasta for a halwa step all give `uncertain`.
- **Contradictions:** cue met with pooling, cue unmet with a dry pan, a description that disagrees with the fields, duplicate conflicting lines, and an unclear cue all give `uncertain`.
- **Recovery:** burnt or stuck gives `correct` only when described. A negated burn ("not burnt") gives `uncertain`.
- **Step s1:** proceed and continue for its glossy-shreds cue, which is not about liquid.
- **Malformed replies:** empty, garbage, JSON, `None`, a non-object, an echoed template, and truncated replies where the cut line is dropped.
- **Formatting the parser handles:** markdown bold, numbered lines, `=` and `-` separators, `<think>` blocks.
- **Injection and limits:** prompt injection in the step cue, a model-supplied `DECISION:` line, a single call with one image, `RuntimeError` when unavailable, and a tiny photo needing no call.
- **With Pillow:** dark, bright and flat photos need no call. Photos are shrunk to ≤448 px with no EXIF.
- **Strands with a fake Ollama client:** the rescue request is a plain stream with no `format`, `tools=[]`, `num_predict=120`, `num_ctx=4096` and one image. Length-truncated and empty streams abstain. A 5 s slow model is stopped by a 0.2 s deadline on both the rescue and structured paths. The timing log has no content.
- **Recipe reliability:** id variants, empty observe, compose and verify output, wrong container types, truncated output, strict `supported` verdicts (`"Supported"` and missing verdicts are rejected), duplicate steps, unseen or conflicting frame notes.
- **Brief observation:** token cap, `<think>` stripping, unsure answers marked unusable, negated actions, runaway output, exactly one frame.

## Remaining risks and limitations

- **No live measurement.** Latency, token counts and how often qwen3-vl:2b follows the eight-line format are unknown. The 120 s rescue deadline and 120-token cap are educated defaults to tune from the architect's benchmarks. The parser drops ambiguous values, so a model that hedges will produce many `uncertain` results. That is the intended conservative failure.
- **Accuracy is untested.** A 2B model may misjudge pooling milk or call a halwa photo something else. The rules catch internal contradictions but not consistent mistakes, and correctness on real photos is unverified.
- The brightness and contrast thresholds are heuristic and untested on real kitchen photos. There is no blur detector beyond the model's own `VIEW`.
- When a deadline is hit in the brief or agent paths, the worker thread is abandoned rather than cancelled, so Ollama may keep computing until its own timeout. The rescue and native paths cancel the HTTP read.
- **Full recipes still depend on structured JSON**, which failed live at two and six frames. The changes make failures fast (deadline), explicit (`ValueError`/`RuntimeError`) and grounded, but do not make the 2B model succeed. `core.analyze` already falls back to speech notes.
- The default `VIRASAT_OLLAMA_MAX_FRAMES=6` is unchanged because `core.analyze` uses it for extraction. Lowering it is Codex's call.
- Without Pillow in the serving environment, photos over 640 px raise `RuntimeError`, which the server returns as 503.

## For Codex to integrate

1. The serving environment needs Pillow. It is already in the root `requirements.txt` via `media/`.
2. `/api/check` now returns `uncertain` instead of 422 for malformed model output, and 503 on a missing model, timeout or unreachable server. The response shape is unchanged.
3. Live benchmark of one photo check: watch the `Model call role=rescue outcome=… elapsed=…s` log line. Tune `VIRASAT_RESCUE_DEADLINE` and, if needed, `rescue.PHOTO_SIDE` and `ollama_local.MAX_TOKENS["rescue"]`.
4. For a live photo check, try one wet and one dry halwa photo against `contracts/demo.json` step `s2` and compare with `contracts/checks.json` (`wet` → continue, `ready` → proceed, `blur` → uncertain).
5. `draft.py` still works unchanged. `brief.generate` now caps its own output tokens.
