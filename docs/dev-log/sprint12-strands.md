# Sprint 12 · Session 1 — Strands Agents and inference reliability

Scope: a process-only `VIRASAT_LOCAL_ENGINE=prefer-strands` policy that serves Full recipe and Cooking Rescue through the Sprint 11 `strands-compact` route when its prerequisites are met before generation, and otherwise keeps the prior local route with a logged reason. The work also covers SDK failure mapping, per-role Agent turn accounting, grounding for cut-off sentences and descriptive chatter in the compact Agent compose step, and a repeatable sequential comparison command.

Base: merged `main` at `8d4b241`, checked before editing. `RecordedMoment.tsx`, `SPRINT-7-WINTER.md` and other sessions' work (`integrations/`, `web/`) were left alone. I made no Git writes, installs, downloads, model runs, server or container starts. Unset and `auto` behave as before. Quick, Detailed, Speech, `strands` and injected providers are unchanged.

## Evidence categories

| Category | What it covers |
|---|---|
| **Mocked** | All new tests and both `--offline` commands. The compact Windows runner is replaced by `agents/s12_fakes.FakeRunner`, which answers the same `/v1/chat/completions` requests in process. Every socket connection is refused and recorded. |
| **In-process (real code)** | Strands Agents 1.70.0 `Agent` with the `LocalCompletion` model, `CompactLocal`, `AgentCompact`, `CompactVision.predict`'s request and checks, `engine.build_recipe_with`, `core.validate`, `rescue.rescue_with`, `media.directions.classify`. |
| **Independently observed runtime** | None in this session. No live inference was run, because the assignment reserves model runs for Codex after parallel work. The prefer-strands route is therefore **not verified live**. The opt-in live test was skipped. |

## Changed files

| Path | Change |
|---|---|
| `agents/local_pipeline.py` | `_setup` handles `prefer-strands`. The auto branch moved unchanged into `_prior()`, and the compact Agent construction moved into `_compact_agent()`. Strict `strands-compact` now uses the new tracer and SDK check. |
| `agents/s11_strands.py` | `ENGINES` adds `prefer-strands`. The error message lists it. `_emit` accepts integer counts (`sdk_turns`). Docstring updated. |
| `agents/strands_compact.py` | `AgentCompact` records completed Agent turns, maps SDK failures to `ValueError` or `RuntimeError`, maps review lookup `KeyError` to `ValueError`, and runs the new grounding step around `_compose`. |
| `agents/s12_engine.py` | New. Policy constants, `sdk_missing()`, `open_agent()`, `selection()` and `traced_agent()`. |
| `agents/s12_grounding.py` | New. Sentence splitting, fragment detection, chatter filtering and the review question (English or Hindi). |
| `agents/s12_fakes.py` | New. In-process fake runner and `open_model` replacement. Used by tests and `s12_compare --offline` only. |
| `agents/s12_compare.py` | New. `--offline` (MOCK) and `--live` (sequential child processes) comparison of auto, prefer-strands and strands-compact. |
| `agents/tests/test_s12_strands.py` | New. 37 tests (36 offline, 1 opt-in live). |
| `docs/dev-log/sprint12-strands.md` | This report. |

`agents/s11_strands_check.py` and `agents/tests/test_s11_strands.py` did not need changes. Their existing tests pass.

## Interface

### Selection (`VIRASAT_LOCAL_ENGINE`, read per request, process-only)

| Value | Full recipe and Cooking Rescue |
|---|---|
| unset, empty, `auto` | Unchanged. Direct compact runner (startup limit 24 s) if `open_model` accepts the install, else `ollama_local.provider`. Never consults the new policy (tested). |
| `prefer-strands` | Decided before generation. **SDK present and runner started:** compact Agent route, the same as `strands-compact`. **SDK missing:** the auto route, reason `sdk-missing`. **Runner unavailable** (other platform, configuration, bundle missing or startup failed): `ollama_local.provider` with the auto deadlines and frame limit, reason `unsupported-platform` or `verified-runner-unavailable`. The runner is not started a second time. A preflight failure (Ollama unreachable, model missing or remote) raises as it does under auto. |
| `strands-compact` | Strict. A missing SDK raises `RuntimeError` naming `strands-agents`. A missing runner raises `RuntimeError` "requires the verified local Windows model bundle". There is no fallback. |
| `strands` | Unchanged Sprint 11 OllamaModel route. |
| anything else | `RuntimeError: Local model configuration error: VIRASAT_LOCAL_ENGINE must be unset, auto, strands, strands-compact or prefer-strands`. |

An injected `provider=` still wins for every value.

### Compact Agent route (prefer-strands and strands-compact)

- `open_model(cfg, stack, startup_limit=60)`. This is the existing installation check: Windows, default loopback host and model, `think` off, native mode, `VIRASAT_BRIEF` unset, verified `llama-server.exe` and blob. One runner per request scope, closed by the `ExitStack` on success or failure (tested). The limit is also capped at half of `VIRASAT_OLLAMA_TIMEOUT`.
- One `strands.Agent` per role with an explicit `LocalCompletion` model (`model_id` qwen3-vl:2b), `tools=[]`, `callback_handler=None`, `ModelRetryStrategy(max_attempts=1)` and `limits={"turns": 1}`. No Bedrock or other provider is built (tested).
- Shared deadline: Full uses `settings(detailed=True)["deadline"]` (210 s default) across observe, compose and verify. Rescue uses `VIRASAT_RESCUE_DEADLINE` (120 s). The request timeout is the remaining allowance.
- Frames: `min(VIRASAT_OLLAMA_MAX_FRAMES, 1)`, so a zero setting stays zero and observe is skipped. Rescue makes one call (`CallBudget(…, 1)`).
- Error mapping inside `AgentCompact._turn`. Transport `ValueError`, `RuntimeError` and `httpx.HTTPError` pass through to the existing mapping. `TimeoutError` becomes `RuntimeError`. `KeyError`, `IndexError`, `TypeError`, `MaxTokensReachedException` and `StructuredOutputException` become `ValueError`. Any other SDK exception becomes `RuntimeError("Local Strands agent failed")`. A stop reason other than `end_turn`, a model call count other than one or a missing text block raises `ValueError`. `core.analyze` therefore keeps its visible `draft: vision-unavailable` fallback rather than a 500, and `core.check` raises `RuntimeError` (existing 503) or abstains on `ValueError`.

### Observability

- Per role, on logger `agents.s11_strands` (`extra={"s11": …}`): `engine, role, path=strands-compact-agent, status, elapsed, sdk_turns`. `traced_agent` requires exactly one completed Agent turn per executed role. Otherwise it logs `unobserved` and raises `RuntimeError` without a retry.
- Per request scope, on logger `agents.s12_engine` (`extra={"s12": …}`): `engine, scope (full|rescue), selected=strands-compact-agent, actual, fallback`. A fallback logs at WARNING, for example `Local engine prefer-strands fell back before inference: scope=full actual=compact reason=sdk-missing`.
- Under prefer-strands, fallback role records keep their real path (`compact` or `default-strands-provider`) with `engine=prefer-strands`.
- Logs contain no transcript, step text or image data (tested).

### Grounding in the compact Agent compose step

The step runs before the model is asked, in `s12_grounding.prepare`:

1. Each segment is split into sentences. Only actionable sentences are shown to the model, using the existing rule: an action, a measurement or an `until`/उबाल-style cue. Descriptive chatter such as "you can see it's very light so it's very great for pasta" is not shown.
2. A last sentence is a fragment when it ends in an ellipsis, or ends on a dangling word (English, Devanagari or Hinglish list), or has no full stop in a mostly punctuated Latin-script transcript. Hindi without a danda is not treated as cut off by punctuation alone.
3. A fragment with a quantity or without an action is withheld from the model and dropped. In the pasta clip this drops "We're going to do two cups of", whose ingredient sits in the next segment.
4. A fragment with an action is kept but flagged. The instruction is the cook's own words, never the model's completion, and the step gets a review question: "The recording cuts off mid-sentence here. What exactly do you do in this step?" or "रिकॉर्डिंग में यह वाक्य अधूरा है। इस चरण में आप ठीक क्या करते हैं?". Verify can still reject it.
5. After compose, every step's quote is restored to the full original segment text. Verify sees that same text. Timestamps stay at the segment start, and engine grounding, the quantity checks (`ungrounded_units`, digit rejection) and `core.validate` are unchanged.

Photo decisions use the existing compact `_photo` and `rescue.decide` rules. A schema-valid answer with `match: unclear` gives `uncertain` ("does not clearly show"), with trace status `ok`. Missing, duplicated (conflicting), out-of-schema, truncated (`finish_reason: length`) or non-JSON answers give `uncertain` ("unreadable answer"), with trace status `invalid`. A runner HTTP error raises `RuntimeError`, with status `unavailable`.

## Commands (repository root)

Process guards used for every command:

```powershell
$env:VIRASAT_ALLOW_CLOUD='0'; $env:AWS_EC2_METADATA_DISABLED='true'; $env:HF_HUB_OFFLINE='1'; $env:OLLAMA_NO_CLOUD='1'; $env:OTEL_SDK_DISABLED='true'; $env:SAM_CLI_TELEMETRY='0'
```

| Command | Result |
|---|---|
| `.\local.ps1 -m unittest agents.tests.test_s11_strands agents.tests.test_s12_strands` | 70 run, 69 pass, 0 fail, 1 skip (opt-in live test) |
| `.\local.ps1 -m unittest agents.tests.test_local_compact agents.tests.test_rescue agents.tests.test_rescue_conflicts agents.tests.test_engine agents.tests.test_reliability agents.tests.test_adapters` | 148 run, 147 pass, 1 skip (existing Pillow-absent case) |
| `.\local.ps1 -m unittest discover -s agents/tests -t .` | 250 run, 248 pass, 2 skip (the two above) |
| `.\local.ps1 -m unittest test_budget test_contract` | 7 run, 7 pass |
| `.\local.ps1 -m agents.s11_strands_check --offline` | **MOCK**, exit 0, four calls, 0 socket attempts |
| `.\local.ps1 -m agents.s12_compare --offline` | **MOCK**, exit 0, output below |

With `2>&1`, PowerShell turns the intentional `Model call failed …` stderr lines into errors under `local.ps1`'s `$ErrorActionPreference='Stop'`. To capture output, use `cmd /c "powershell -NoProfile -File local.ps1 … > out.txt 2>&1"`.

`s12_compare --offline` output (MOCK, in-process fake runner, not a live integration):

```text
MOCK input=pasta-transcript engine=auto actual=compact fallback=- full=0.12s steps=3 draft=- questions=3 starts=38.02,68.43,71.78 photo=0.03s decision=continue photo_status=ok roles=observe:ok/-,compose:ok/-,verify:ok/-,rescue:ok/- executed=4 py_peak_mib=n/a runner_peak_mib=n/a runners=2 closed=2 sockets=0
MOCK input=pasta-transcript engine=prefer-strands actual=strands-compact-agent fallback=- full=1.16s steps=2 draft=- questions=2 starts=68.43,71.78 photo=0.0s decision=continue photo_status=ok roles=observe:ok/1,compose:ok/1,verify:ok/1,rescue:ok/1 executed=4 py_peak_mib=n/a runner_peak_mib=n/a runners=2 closed=2 sockets=0
MOCK input=pasta-transcript engine=strands-compact actual=strands-compact-agent fallback=- full=0.05s steps=2 draft=- questions=2 starts=68.43,71.78 photo=0.01s decision=continue photo_status=ok roles=observe:ok/1,compose:ok/1,verify:ok/1,rescue:ok/1 executed=4 py_peak_mib=n/a runner_peak_mib=n/a runners=2 closed=2 sockets=0
MOCK comparison check passed.
```

The step counts come from fake model answers. They show that the grounding step withholds the 38.02 s quantity fragment, which auto still sends. They say nothing about live quality. Timings measure the fake, plus a one-time SDK import on the first Agent run.

## Test coverage (`agents/tests/test_s12_strands.py`)

| Area | Tests |
|---|---|
| Selection | `prefer-strands` accepted (case, trim). Near misses and paid names rejected. Unset/auto never call `sdk_missing`/`open_agent` and keep the auto startup limit and 6 frames. An injected provider wins. `strands` keeps `open_provider`. |
| Prefer route | Four roles traced `strands-compact-agent ok sdk_turns=1`. Selection records for full and rescue. Runner requests are exactly motion, compose, verify, rescue. One start per scope with limit 60. Both runners closed. Default provider unused. Four Agents, each tool-free, with an explicit `LocalCompletion`, one attempt and no Bedrock. |
| Frames and deadlines | Frame limit 1 sends one image from three frames. Frame limit 0 gives compose and verify only, and only those are counted. Full timeout about 210 s, rescue about 120 s. A slow compose against a 0.3 s shared deadline fails with "time budget" in under 4 s, verify is not called and the runner is closed. |
| Missing SDK or runner | SDK missing (`strands`, `agents.strands_compact` blocked): auto compact route, WARNING with `reason=sdk-missing`. Runner unavailable: shared provider at the 120 s deadline, a single `open_model` call, reason recorded. Preflight failure raises with no fallback. Strict route: SDK missing or runner missing raises, with no other engine. |
| Failure after start | Runner 503 on compose: `RuntimeError`, requests stop at compose, status `unavailable sdk_turns=0`, runner closed, no fallback. Truncated verify: `ValueError`, no retry. `EventLoopException`, `ContextWindowOverflowException`, `OSError` and `TimeoutError` map to `RuntimeError`. `MaxTokensReachedException` and `KeyError` map to `ValueError`. A non-`end_turn` stop is not `ok`. A role with no Agent turn raises `unobserved`. |
| Photo | One call and cleanup. A valid `match: unclear` answer is distinguished from missing, conflicting, out-of-schema, truncated and non-JSON answers. Runner 503 raises without a substitute. Steam, non-pan vessel and dry-versus-pooling disagreement abstain. A too-small photo never starts a runner. |
| Grounding | Fragment detection in English, Hindi and Hinglish. On the licensed pasta transcript, 38.02 s is dropped, 71.78 s is flagged and only whole original sentences are kept. With an invented "make a well…" completion, the model prompt omits the quantity fragment and the chatter, the starts are [68.43, 71.78], the fragment instruction is the verbatim words with a review question, and every quote is the exact original segment at its start time. English chatter is not shown to the model while evidence stays original. Hindi: chatter trimmed, a cut-off quantity dropped, an action fragment flagged with the Hindi question, and a complete step left unflagged. A Hinglish fragment is flagged and its invented "golden" is dropped. An invented "two cups" is dropped and all-rejected verify raises "rejected". |
| Network and logs | Every test runs with sockets refused and asserts no attempt. Logs contain no recipe or photo words or image data. |
| Comparison | `--offline` is labelled MOCK with the expected rows. A mid-run failure counts only executed roles (observe, rescue) and still closes runners. An unavailable runner is reported as `default-strands-provider` with its reason. `--live` with Ollama unreachable exits 2 and starts no child. A mode is required. |
| Opt-in live | `LiveComparisonTests` runs only with `VIRASAT_S12_LIVE=1`. It skips with the tool's SKIP reason when prerequisites are missing. |

## Live comparison for Codex (run alone, sequentially)

Prerequisites: Ollama serving `qwen3-vl:2b` on `127.0.0.1:11434` with the verified Windows bundle, `web/public/laura-pasta-75.webm`, `media/models/faster-whisper-tiny`, the repo `.venv` with strands-agents 1.70.0. No other session running inference.

```powershell
# Guards as above. Same licensed clip and the same 68.5 s JPEG used in Sprint 11:
.\local.ps1 -m agents.s12_compare --live --photo <path-to-68.5s.jpg> --out private\s12-compare-pasta.json

# Repeat for latency and reliability (each engine in its own fresh process per run):
.\local.ps1 -m agents.s12_compare --live --photo <path-to-68.5s.jpg> --repeat 3 --out private\s12-compare-pasta-x3.json

# Held-out Hindi recordings (not in the repo; keep them under private/). Full recipe only:
.\local.ps1 -m agents.s12_compare --live --hindi-clip private\<hindi-1> --hindi-clip private\<hindi-2> --out private\s12-compare-hindi.json

# Opt-in unit test (prefer-strands on the licensed clip):
$env:VIRASAT_S12_LIVE='1'; .\local.ps1 -m unittest agents.tests.test_s12_strands.LiveComparisonTests; Remove-Item Env:VIRASAT_S12_LIVE
```

Run order is input, then engine (`auto`, `prefer-strands`, `strands-compact`; change it with `--engines`). Each run is a separate `python -m agents.s12_compare --child …` process, so the Python peak working set covers one engine. Each `LIVE` line and JSON row holds: requested `engine`, `actual` route, `fallback` reason, per-role `status` and `sdk_turns`, `executed` roles, Full seconds, step and question counts, `draft` flag, speech evidence start times, visual evidence count, photo seconds, decision and status, Python peak MiB, and per runner its startup seconds and peak working set MiB, sampled with `K32GetProcessMemoryInfo` just before the runner is terminated. Inputs are labelled `pasta`, `clip-1` and `hindi-N`, never by file name. Exit 0 means every run used its intended engine with no fallback or draft. Exit 1 means at least one did not. Exit 2 means a prerequisite is missing and nothing ran.

## Dependencies

No new dependencies. The compact Agent route needs `strands-agents` (installed 1.70.0) and `httpx`. Strict `strands-compact` no longer requires the `ollama` Python package or `strands.models.ollama`, which it never used. The `strands` route still requires them. Memory sampling uses `ctypes` and is Windows only. Elsewhere it reports `n/a`.

## Known limits

- **Not verified live.** Parity, latency, memory and reliability of prefer-strands are unmeasured in this session.
- The grounding step applies only to the compact Agent route (`AgentCompact`). `auto` still uses `local_compact.CompactLocal._compose`, which I do not own. On the pasta transcript the two routes are therefore expected to differ: auto keeps the 38.02 s step, and the Agent route drops it and flags 71.78 s. That difference is a deliberate behaviour change, not parity. Codex can port it to `local_compact.py` or keep it Agent-only.
- Fragment detection is rule-based. A Devanagari line that ends on a unit with no ingredient and no danda ("फिर इसमें दो चम्मच") is not detected. Only the last sentence of a segment can be a fragment. Only last words in the list count as dangling.
- A kept fragment's instruction is the cook's literal words, which may read awkwardly ("Okay, so once you've got them all mixed together, you're going to make..."). The review question makes this explicit.
- The evidence quote is the whole original segment, so it may include the chatter that was hidden from the model.
- prefer-strands uses the 60 s startup limit of strict strands-compact, while auto uses 24 s. A failed start under prefer-strands can add up to 60 s before the shared provider serves the request.
- The SDK error mapping matches `MaxTokensReachedException` and `StructuredOutputException` by class name, to avoid import coupling with a particular SDK version.
- Runner peak memory is `None` if the runner already exited before close. The default-provider route runs in the resident Ollama service, which is not measured. Python peak includes media extraction and Whisper.
- Under `traced_agent`, a role that completes without exactly one Agent turn is discarded with `RuntimeError` after the model call, with no retry. This cannot occur with the current roles.

## Rollback

Unset `VIRASAT_LOCAL_ENGINE`, or set it to `auto`, to restore pre-Sprint 12 routing at runtime. To remove the code, delete `agents/s12_engine.py`, `agents/s12_grounding.py`, `agents/s12_fakes.py`, `agents/s12_compare.py`, `agents/tests/test_s12_strands.py` and this report, then run `git restore agents/local_pipeline.py agents/s11_strands.py agents/strands_compact.py`. Restoring `strands_compact.py` also removes the compose grounding and error mapping from strict strands-compact.

## Required Codex wiring

1. **None required in `server.py`.** The policy is read per request from the process environment. To try it in the local app, start the server with `$env:VIRASAT_LOCAL_ENGINE='prefer-strands'` in that process only.
2. **Docs** (`README.md`, `docs/demo-runbook.md`): document `prefer-strands` next to `strands-compact`, the WARNING fallback line and the `s12_compare` commands above.
3. **Live review:** run the commands above alone and sequentially, and paste the `LIVE` lines into `docs/sprint11-validation.md` or a Sprint 12 validation note. Compare speech starts, step and question counts, the photo decision, `sdk_turns`, timings and memory.
4. **Default promotion (Codex decision, after live review):** the smallest change is to map unset/empty to `prefer-strands` in `s11_strands.engine_choice` while keeping `auto` as the explicit old route. Then update `ChoiceTests.test_unset_and_auto_never_consult_the_new_policy` and `DefaultRoutingTests` accordingly. Ask this session to do it if preferred.
5. **Optional, `core.py`:** a `log.warning("Full recipe fell back to speech notes: %s", type(exc).__name__)` in the `analyze` fallback would put the draft fallback in server logs as well. This was also requested in Sprint 11.
6. **Optional, `local_compact.py`:** port `s12_grounding` into `CompactLocal._compose` if auto should get the same fragment and chatter handling.
7. Rerun `test_integration.py` and the heavyweight suites during integration. They were not run here.

## Status

`prefer-strands` is implemented. It selects the compact Strands Agent route on supported installs and otherwise falls back before inference with a logged reason. Strict routes fail closed, SDK failures map to the existing safe errors, and each executed role is counted with its completed Agent turn. Fragment and chatter grounding covers English, Hindi and Hinglish. Offline tests: 69 of 70 in the required command pass and 1 opt-in live test is skipped. Both offline diagnostics pass and are labelled MOCK. Nothing was observed live. Default promotion awaits Codex's sequential live comparison.
