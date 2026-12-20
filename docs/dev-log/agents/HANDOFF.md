# Section C handoff: agents/

> **Recipe analysis update:** `local_pipeline.assess` now uses the plain-text Cooking Rescue path in `rescue.py`, and malformed photo checks abstain instead of raising. See `implementation.md`, which supersedes the `assess` notes below.

## Status

- `agents/local_pipeline.py` is the module the server imports. It uses Strands Agents with a local Ollama model on loopback.
- `agents/pipeline.py` runs on Bedrock Nova 2 Lite. It is kept for later use and is disconnected: it raises `RuntimeError` unless `VIRASAT_ALLOW_CLOUD=1`. Nothing imports it automatically.
- Both modules expose `build_recipe(observations, workdir)` and `assess(step, jpeg)`. Each also takes an optional keyword `provider=` for test doubles.
- No cloud request, paid call, credential access or model download happened during this work. Ollama is not installed on this machine, so no live local inference has been run. Every test result below comes from injected fakes.

## Architecture

```
local_pipeline.py ─┐                       ┌─ ollama_local.py  (loopback check, model check, OllamaModel)
                   ├─ engine.py (stdlib) ──┤
pipeline.py ───────┘   prompts, grounding, └─ bedrock.py       (gated BedrockModel, disconnected)
                       policy, budgets            │
                                          strands_provider.py (Strands Agent / Model.structured_output)
                                          schemas.py          (pydantic output schemas)
```

A provider is any callable `(role, system, content) -> dict`. The content is a list of Strands content blocks. `engine.py` contains all decisions and uses only the standard library. The adapters only move data to and from a model.

### `build_recipe`: three roles, at most 3 model calls

1. **Observe and align** (multimodal, skipped when no usable frames exist). Labelled frames (`F1 at 22 s`) and the transcript (`S1..Sn`) go in. Out come per-frame notes (quality, visible state, free liquid, colour, texture, action, amount gesture) and speech-to-frame relations (`supports` / `contradicts`).
2. **Compose** (text). Out comes a draft title and steps. Each step cites evidence only as `{segment_id, quote}` and frame ids.
3. **Verify** (text). Each step gets a verdict of `supported` or `unsupported`, plus any conflict and the most important clarifying question.

The code checks every model answer deterministically:
- **Timestamps never come from the model.** A speech citation is kept only if the quote is a verbatim substring of the cited segment. `at` is set to that segment's `start`. A visual citation is kept only for a frame that was actually sent and was not marked unusable. Its `at` is that frame's exact timestamp.
- Steps with no valid evidence are dropped. If no step survives, the call raises `ValueError`. There is no fabricated fallback.
- **Units and durations.** If an instruction or cue contains a quantity unit (g, ml, cup, spoon/chammach, katori, minutes, degrees and so on) that the cited speech never mentions, the step is dropped. A visible spoonful can never become grams.
- **Missing quantities.** Amount words such as `itna/itni`, `andaaz` or "to taste", or an observed amount gesture, add a question when the verifier supplied none.
- **Conflicts.** Observe-stage `contradicts` relations and verifier conflicts are written into the step `question` ("Speech and video disagree here (…). Which one matches what you do?").
- Text is cleaned and length-bounded. Safety or doneness claims remove the step, or replace the title. The output goes through `core.validate` before it is returned.

### `assess`: at most 1 model call

- The input must be JPEG bytes of at most 8 MiB, read through the SOF header. Photos under 120 px on the short side get `uncertain` with no model call.
- The model reports `shows_food_in_pan`, `matches_step_dish`, `image_quality`, `quality_issues`, free liquid, colour, texture, moisture, consistency, `cue_met`, `problem` and a decision.
- Policy, in order:
  1. No food, or a different or unclear dish: `uncertain`.
  2. Unusable image, steam, blur or darkness: `uncertain` with a retake action.
  3. Unclear cue: `uncertain`.
  4. The decision must agree with the checks: `problem` gives `correct`, `cue_met=yes` gives `proceed`, and anything else gives `continue`. A mismatch gives `uncertain`.
- A reason or action that mentions safety, guarantees, doneness or a time or temperature is replaced with text built from the observed fields. Any malformed field raises `ValueError`.

### Prompt injection and data handling

- System prompts are fixed strings in `engine.SYSTEM`. The transcript, visual notes, draft steps and step cue are sent as JSON inside `<…_data>` tags. `<` and `>` are escaped, so data cannot close its tag. The prompt tells the model to treat tagged content and images as data.
- The agents get no tools (`tools=[]`) and no file or shell access. The only output path is the schema, and every id and quote is checked against the observations.
- Frame paths must be relative and resolve inside `workdir`. Absolute paths, `..` and symlinks that escape raise `ValueError`. Missing or non-JPEG frames are skipped.
- Logs contain counts and exception type names only. They never contain transcript text, prompts or image bytes. A test checks this.

## Model configuration

| | Local (served) | Bedrock (disconnected) |
|---|---|---|
| Strands class | `strands.models.ollama.OllamaModel` | `strands.models.BedrockModel` |
| Model | `qwen3-vl:2b` (1.9 GB in the Ollama library) | `us.amazon.nova-2-lite-v1:0` |
| Structured output | `native`: `Model.structured_output`, which sends the JSON schema as Ollama `format` in 1 request. `agent` (optional): `Agent(structured_output_model=…)` with tool calling | `Agent(structured_output_model=…)`. Nova 2 Lite supports tool calling but not Bedrock native structured outputs |
| Bounds | `num_predict` 2000/2000/1000/500 for observe/compose/verify/assess, temperature 0, thinking off | `max_tokens` 3000/3000/1500/700, temperature 0, non-streaming, Strands `Limits(turns=2, structured_output_attempts=1)`, at most 2 botocore attempts |
| Frames sent | 6 by default (`VIRASAT_OLLAMA_MAX_FRAMES`), spread evenly | up to 24, with at most 20 MB of frames in total |

`native` is the default for the 2B model. Constrained decoding is more reliable than tool calling at this size, and it makes exactly one HTTP request per role.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `VIRASAT_OLLAMA_HOST` | `http://127.0.0.1:11434` | Must be a literal loopback IP over http. `localhost` is pinned to 127.0.0.1. |
| `VIRASAT_OLLAMA_MODEL` | `qwen3-vl:2b` | Lowercase local tag. Names containing `cloud` and other registries are refused. |
| `VIRASAT_OLLAMA_MODE` | `native` | `native` or `agent` |
| `VIRASAT_OLLAMA_MAX_FRAMES` | `6` | 0–24 frames for the observe call |
| `VIRASAT_OLLAMA_NUM_CTX` | `16384` | Ollama context size |
| `VIRASAT_OLLAMA_TIMEOUT` | `300` | Seconds per request |
| `VIRASAT_OLLAMA_THINK` | `0` | `0` sends `think=false`, `1` sends `think=true`, `omit` leaves the field out |
| `VIRASAT_ALLOW_CLOUD` | unset | Bedrock only. **Leave unset under the zero-spend budget.** |
| `VIRASAT_BEDROCK_MODEL_ID`, `VIRASAT_BEDROCK_REGION` / `AWS_REGION` | `us.amazon.nova-2-lite-v1:0`, `us-east-1` | Bedrock only |

The local client ignores proxy environment variables (`trust_env=False`) and does not follow redirects. Before inference, the adapter calls `show` on the local server. A missing model, an unreachable server, a model without the `vision` capability, or a model reported as remote raises `RuntimeError`, which the server returns as 503. The adapter never calls `pull`.

## Dependency installation (free, local)

```powershell
# from the repo root; the uv cache stays inside agents/ (gitignored)
$env:UV_CACHE_DIR = "$PWD\agents\.uv-cache"
uv venv agents\.venv --python 3.12
uv pip install --python agents\.venv\Scripts\python.exe -r agents\requirements.txt
```

To run the model locally, install Ollama yourself and download the model yourself. Both are free, and the model download is about 1.9 GB:

```powershell
ollama pull qwen3-vl:2b
ollama serve        # listens on 127.0.0.1:11434 by default
```

Do not set `OLLAMA_HOST=0.0.0.0` for the server. Do not use `*-cloud` model tags, because they run on ollama.com and need an account.

## Commands

```powershell
# full suite, including the Strands adapter tests
agents\.venv\Scripts\python.exe -m unittest discover -s agents/tests -t . -v
# engine-only run in the stdlib root venv (adapter tests skip)
.\.venv\Scripts\python.exe -m unittest discover -s agents/tests -t .
```

## Test results (this machine, Python 3.12.13, offline)

- `agents\.venv`: **55 tests, OK.**
- Root `.venv`: **55 tests, OK, 13 skipped** (Strands not installed there).
- The root `test_contract` suite still passes: 5 tests, OK.

The tests cover:
- a valid multimodal recipe, including the frame bytes reaching the model
- timestamps the model invented, or ids that don't exist
- quotes the cook never said
- missing evidence
- unusable frames
- invented units and durations, and spoken units that are kept
- malformed provider responses and verifier output
- contradictory speech and video
- prompt injection through the transcript and the step cue
- path traversal
- non-JPEG frames
- invalid observations
- the call budget
- logs that stay free of private content
- pan checks: continue, proceed, steam/dark/blur, tiny photo with no call, other dish or irrelevant image, recovery (`correct`), inconsistent decision, safety or time claims, malformed output
- the real Strands `Agent` tool-call structured output with a fake model, including the bounded repair attempt
- the real Strands `OllamaModel` request shape (loopback host, `trust_env=False`, schema `format`, image bytes, `num_predict`, `num_ctx`, `think`)
- a missing model with no download, a text-only or remote model, and the server not running
- loopback host and model-name rules
- the Bedrock gate, checked in a fresh interpreter to prove boto3 and Strands are never imported

## Estimated inference considerations

- **Local:** no monetary cost. One recipe uses at most 3 requests (1 with images) and one pan check uses 1. A 2B model on CPU may take tens of seconds to minutes per request. This has not been measured, because Ollama is not installed here. The server sets a 60 s socket timeout on the upload connection, so `VIRASAT_OLLAMA_TIMEOUT` and frame count may need tuning once real timings exist.
- **Bedrock (not enabled):** Nova bills a flat 230 input tokens per image according to the Nova 2 user guide. 24 frames come to about 5.5k image tokens, plus the transcript and prompts, for each observe call. The compose and verify calls resend the transcript and notes. Output is capped at 3000+3000+1500 tokens per recipe and 700 per pan check. `us.amazon.nova-2-lite-v1:0` from `us-east-1` routes to us-east-1, us-east-2 or us-west-2. No price figures are stated here. Check https://aws.amazon.com/bedrock/pricing/ before any future enablement, and only with verified credits.

## Known limitations

- There has been no live run with `qwen3-vl:2b`. Recipe quality, Hindi/Hinglish handling and the reliability of the 2B model's JSON are unverified. Strands' Ollama formatter sends each text and image block as a separate chat message, which the model may handle less well than interleaved content.
- The grounding checks prove that evidence exists and that units were spoken. They do not prove that an instruction, cue or visual description is correct.
- The unit and amount-word lists are heuristic, covering English, romanised Hindi and a few Devanagari words. An unlisted unit can slip past them. A spoken unit permits any number with it, because "do" should allow "two".
- A speech quote that differs from the transcript only in spacing or case is replaced by the full verbatim segment.
- Dropping an unsupported step can leave a gap in the recipe. The remaining steps still cite real evidence.
- `assess` has no dish allow-list. "Unsupported dish" means the photo does not match the step, as judged by the model.

## Integration notes (for Codex)

- `core.local_provider()` imports `agents.local_pipeline`. Install `agents/requirements.txt` into whichever environment runs `server.py`. The root `.venv` currently lacks Strands and pydantic, so a real call there raises `ImportError`, which the server returns as 503.
- Errors: `RuntimeError` covers a disabled or unreachable model, a missing model and bad local configuration (503). `ValueError` covers malformed input or model output and ungrounded results (422).
- Step ids are `s1..sN`. `question` appears only when needed. Evidence is sorted by time.
- `workdir` must exist, and frame paths in observations must be relative to it.
