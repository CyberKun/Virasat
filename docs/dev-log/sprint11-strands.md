# Sprint 11 · Session 1 — Opt-in local Strands engine

Scope: an explicit, process-only `VIRASAT_LOCAL_ENGINE=strands` path for Full recipe and Cooking Rescue that runs the installed Strands SDK `OllamaModel` against the validated local `qwen3-vl:2b` on loopback. The default compact Windows path, Quick and Detailed notes, the public walkthrough and saved recipes are unchanged.

Base: `main` at `53ef692`. `RecordedMoment.tsx` and `SPRINT-7-WINTER.md` were untracked at the root and were left alone. Other sessions' files (`web/src/pages/VaultPage.tsx`, `integrations/`, `web/src/lib/s11Search.ts`, `web/src/test/s11Search*.ts*`, `docs/dev-log/sprint11-sam.md`) appeared during this session and were not touched. No git state changes, installs, downloads, server or model restarts.

## Changed paths

| Path | Change |
|---|---|
| `agents/local_pipeline.py` | Reads `VIRASAT_LOCAL_ENGINE` next to the existing settings. `strands` routes to the new provider. The default branch is unchanged except for a logging wrapper that names the path (`compact` or `default-strands-provider`). +14/−2 lines. |
| `agents/s11_strands.py` | New. Engine selection, one-model-per-request `OllamaFactory`, `TracedStrandsProvider` (subclass of the shared `StrandsProvider`), per-call trace logging. |
| `agents/s11_strands_check.py` | New. Diagnostic CLI: `--offline` (mocked transport, labelled MOCK) and a live smoke run for Codex. |
| `agents/tests/test_s11_strands.py` | New. 31 offline tests. |
| `docs/dev-log/sprint11-strands.md` | This report. |

## How selection works

| `VIRASAT_LOCAL_ENGINE` | Full recipe | Cooking Rescue |
|---|---|---|
| unset, empty, `auto` (any case) | Unchanged: compact runner if `local_compact.open_model` accepts the install, otherwise `ollama_local.provider` (shared `StrandsProvider`, honours `VIRASAT_BRIEF`) | Unchanged, same rule |
| `strands` (any case, trimmed) | One Strands `OllamaModel`; observe → compose → verify through `OllamaModel.structured_output` (default) or `strands.Agent` (`VIRASAT_OLLAMA_MODE=agent`) | Same single model, `OllamaModel.stream`, plain text |
| anything else (`bedrock`, `cloud`, `openai`, …) | `RuntimeError: Local model configuration error: VIRASAT_LOCAL_ENGINE must be unset, auto or strands…` before any model work | Same |

An injected `provider=` argument still wins for both engines, so existing tests and `test_integration.py` keep working.

## Design decisions

1. **Bypass every shortcut, no fallback.** With `strands`, `local_compact.open_model`, `ollama_local.provider`, `MotionModel` and the rule-based `brief.generate` are never reached (tests patch each to raise). `VIRASAT_BRIEF=1` is ignored on this path because brief compose and verify are rules, not model calls. If the SDK is missing, the call fails with `RuntimeError` naming `strands-agents`; it never switches to the compact runner.
2. **Native structured output by default.** Strands 1.70.0 marks `OllamaModel._supports_structured_output = False`, so an `Agent` with `structured_output_model` forces a tool call. `OllamaModel.structured_output` instead sends the schema as Ollama's `format` field in one request. Earlier CPU runs showed the 2B model is weaker at tool calling, so `native` stays the default, matching `VIRASAT_OLLAMA_MODE`'s existing default. `agent` remains available as an opt-in.
3. **Agent mode without retries.** The shared provider's `_agent` uses `ModelRetryStrategy(max_attempts=2)`. The subclass overrides it with `max_attempts=1`, an explicit `OllamaModel` (checked with `isinstance`, never the SDK default model), `tools=[]`, `callback_handler=None` and the existing `Limits` (two turns, one structured-output attempt). The shared `StrandsProvider` and the Bedrock adapter are unchanged.
4. **One model per request.** `OllamaFactory` runs `ollama_local.preflight` once, builds one `OllamaModel` and calls `update_config(max_tokens=…)` per role, keeping `MAX_TOKENS` (observe 2000, compose 2000, verify 1000, rescue 120). Rescue uses `RESCUE_CTX` (4096). Host and model go through `loopback_host` and `local_model_name`. Client args come from `ollama_local._client_args` (`trust_env=False`, no redirects). Roles outside the request (for example `assess`) are refused.
5. **One shared deadline.** The existing `_shared_budget` wraps the provider. Full recipe uses `settings(detailed=True)["deadline"]` (210 s, or `VIRASAT_OLLAMA_DEADLINE` when set), the same allowance the default compact runner gets for Full recipe. Rescue uses `VIRASAT_RESCUE_DEADLINE` (120 s). Native and stream calls are cancelled by `asyncio.wait_for`. Agent mode uses the existing thread-bounded wait, so a late HTTP request can finish in a daemon thread after the request has failed.
6. **Same contract and rules.** `engine.build_recipe_with` (three-call budget, id-only evidence pointers, grounding, verdicts, `core.validate`) and `rescue.rescue_with` (`prepare_photo` abstention, labelled-line parser, conservative `decide`) are reused unchanged. Photos rejected by `prepare_photo` never build a model, because `_setup` still runs inside the rescue callback.
7. **Observed paths only.** `TracedStrandsProvider` records a path only after the SDK call returned: `strands-native` after `structured_output` produced an output, `strands-stream` after `stream` finished, `strands-agent` after `Agent(...)` returned structured output. Failures are recorded with the intended path and status `invalid`, `timeout` or `unavailable`. Each record is logged on `agents.s11_strands` as `engine, role, path, status, elapsed`. Nothing else is logged.
8. **No telemetry.** No OpenTelemetry exporter is configured. The CLI also sets `OTEL_SDK_DISABLED=true` in its own process.

## Which path served a request

| Label | Meaning | Where it appears |
|---|---|---|
| `strands-native` | `OllamaModel.structured_output` returned a validated object | strands engine, observe/compose/verify, default mode |
| `strands-agent` | A `strands.Agent` returned structured output (internally it streams through `OllamaModel.stream`) | strands engine with `VIRASAT_OLLAMA_MODE=agent` |
| `strands-stream` | `OllamaModel.stream` finished | strands engine, rescue |
| `compact` | Request-scoped compact runner (`CompactLocal`) | default engine on a compatible Windows install |
| `default-strands-provider` | Shared `ollama_local.provider` | default engine elsewhere |

Direct inference (`MotionModel` posting to `/api/generate`) only occurs in Quick and Detailed notes (`agents/draft.py`), which this session did not change. The default path labels name the provider dispatched to. They do not inspect which SDK method ran inside it.

**Unchanged modes:** Speech, Quick and Detailed notes (`draft.build`), `show_strands.py` and its runbook trace, the default Full recipe and Rescue routes, the public walkthrough and saved recipes.

**Application fallback:** `core.analyze(mode="full")` catches `ValueError`, `RuntimeError` and `ImportError` from `build_recipe` and returns speech notes with `"draft": "vision-unavailable"`. That still happens with the strands engine. It is visible in the response and in the trace, where the failed role has a non-`ok` status. No other model is substituted. `core.check` does not fall back: a Rescue `RuntimeError` reaches the server.

## Commands (repository root)

Process-only guards used for every run:

```powershell
$env:VIRASAT_ALLOW_CLOUD='0'; $env:AWS_EC2_METADATA_DISABLED='true'; $env:HF_HUB_OFFLINE='1'; $env:OLLAMA_NO_CLOUD='1'
```

| Command | Result |
|---|---|
| `.\local.ps1 -m unittest discover -s agents/tests -p "test_s11_strands*.py"` | 31 run, 31 pass, 0 fail, 0 skip |
| `.\local.ps1 -m unittest agents.tests.test_adapters agents.tests.test_engine agents.tests.test_reliability agents.tests.test_rescue agents.tests.test_local_compact test_budget` | 130 run, 129 pass, 0 fail, 1 skip |
| `.\local.ps1 -m unittest discover -s agents/tests` | 211 run, 210 pass, 0 fail, 1 skip |
| `.\local.ps1 -m agents.s11_strands_check --offline` | exit 0, four MOCK calls served, 0 socket attempts |

The three named suites ran 22 (`test_adapters`), 41 (`test_engine`) and 14 (`test_reliability`) tests, all passing. The skip is pre-existing: `test_rescue.WithoutPillow.test_large_photo_is_refused_rather_than_sent_raw` runs only without Pillow. There were no pre-existing failures. The `Model call failed for …: TimeoutError/ConnectionError` lines on stderr come from tests that inject timeouts and outages on purpose.

When PowerShell redirects stderr (`2>&1`), `local.ps1`'s `$ErrorActionPreference='Stop'` treats those log lines as errors and aborts. Run the commands without `2>&1`.

Offline harness output:

```text
MOCK transport: the Strands SDK runs, Ollama replies are in-process fakes. Not a live integration.
MOCK engine=strands role=observe  path=strands-native   status=ok          0.02s
MOCK engine=strands role=compose  path=strands-native   status=ok          0.00s
MOCK engine=strands role=verify   path=strands-native   status=ok          0.00s
MOCK engine=strands role=rescue   path=strands-stream   status=ok          0.00s
MOCK recipe steps=3 rescue decision=continue ollama requests=4 socket attempts=0
MOCK routing check passed.
```

## What the tests cover

All tests use the installed Strands 1.70.0 classes (`OllamaModel`, `Agent`, `ModelRetryStrategy`). Two boundaries are mocked: `ollama.AsyncClient` inside Strands and `httpx.Client` for the `/api/show` preflight. `socket.socket.connect`, `connect_ex` and `socket.create_connection` refuse and record connections. Every boundary test fails if a connection was attempted. The only exception is asyncio's in-process Windows `socketpair`.

| Area | Tests |
|---|---|
| Default routing | unset/empty/`auto` call `open_model` then `ollama_local.provider` with the old deadlines (120 s), never `open_provider`. The compact runner is preferred and keeps its 210 s allowance. An injected provider wins under both engines. |
| Explicit routing | One `OllamaModel` built per request. Request order is Observe → Compose → Verify, with per-role `num_predict`, `num_ctx` 16384, `think` false and one image. Preflight runs once. Rescue is one streamed request with no tools, 120 tokens and 4096 context. `VIRASAT_BRIEF=1` is ignored. Compact, `MotionModel`, brief and the default provider are never called. |
| Agent mode | Three real `Agent` instances, each with an explicit `OllamaModel`, `tools=[]` and `max_attempts=1`. Tool-call requests are traced as `strands-agent`. Rescue stays on the stream. |
| Dependency absence | `strands.models.ollama` unavailable gives a `RuntimeError` naming `strands-agents`, with no compact or default fallback. |
| Cloud and remote | Remote, `https` and `0.0.0.0` hosts and `-cloud` or foreign-registry model names are rejected before any request. `remote_host` or `remote_model` metadata and text-only models are refused. Proxy variables are ignored (`trust_env=False`). `VIRASAT_LOCAL_ENGINE=bedrock` is rejected with `VIRASAT_ALLOW_CLOUD=1` set. `BedrockModel` is never built. A missing model gives "not installed", no pull and no chat request. |
| Timeout | A 5 s model against a 0.3 s shared deadline fails in under 4 s for both Full recipe and Rescue, traced as `timeout`. |
| Malformed output | Invalid JSON is traced as `invalid` after one request, with no retry. A JSON reply to Rescue's labelled-line prompt gives `uncertain`. |
| False evidence | Invented segment and frame ids drop every step, so verify is never called and the error says no step could be grounded. All-unsupported verdicts are rejected. |
| Photo abstention | Too-small, dark, bright, flat and invalid photos give `uncertain` or `ValueError` with no model built. Steam answers abstain. |
| Logs and harness | Log lines contain only engine, role, path, status and elapsed, with no transcript words or image data. The offline CLI passes and says "Not a live integration". The live CLI reports SKIP (exit 2) when Ollama is unreachable. |

## Local, mocked and live

- **Local tests:** the commands above, all offline.
- **Mocked dependencies:** Ollama chat and show responses, sockets, and in one test the shortened deadline settings. The Strands SDK, pydantic schemas, engine, rescue and core validation ran for real.
- **Verified live behaviour:** only a metadata preflight (`POST /api/show`, no inference). It confirmed that `qwen3-vl:2b` is installed and served on `http://127.0.0.1:11434` with capabilities `completion, vision, tools, thinking`. **No live inference was run in this session.** The assignment reserves real inference for Codex, and only 1.2 GB of RAM was free while the other sessions were working. No accuracy or latency claim is made for the strands engine.

## Optional real-model smoke run (for Codex, run alone)

Prerequisites: Ollama already serving `qwen3-vl:2b` on `127.0.0.1:11434`, `web/public/laura-pasta-75.webm` (from `node web/prepare-clip.mjs`), `media/models/faster-whisper-tiny` (the CLI sets `VIRASAT_WHISPER_MODEL` to it when unset), and the repo `.venv`.

```powershell
$env:VIRASAT_ALLOW_CLOUD='0'; $env:AWS_EC2_METADATA_DISABLED='true'; $env:HF_HUB_OFFLINE='1'; $env:OLLAMA_NO_CLOUD='1'
.\local.ps1 -m agents.s11_strands_check
# Optional: Agent path instead of native structured output
$env:VIRASAT_OLLAMA_MODE='agent'; .\local.ps1 -m agents.s11_strands_check; Remove-Item Env:VIRASAT_OLLAMA_MODE
```

The CLI sets `VIRASAT_LOCAL_ENGINE=strands` and the local-only variables in its own process only. It runs `core.analyze(..., mode="full")` on the licensed 75-second clip, then `core.check` on the first extracted frame (or `--photo PATH`) against a fixed pasta step. It prints one `LIVE` line per call. Exit 0 means every call was served by the strands engine and the recipe did not fall back. Exit 1 means a call failed or the recipe fell back to `vision-unavailable`. Exit 2 means the runtime is unavailable and nothing ran. Record the observed timings. The 210 s Full-recipe allowance has not been measured against three sequential CPU calls. If it times out, rerun with `VIRASAT_OLLAMA_DEADLINE` raised and report both results.

## Remaining gaps

- No live verification of either strands sub-path. Whether qwen3-vl:2b returns schema-valid observe, compose and verify output in time on this CPU is unknown. Earlier sprints saw empty or invalid JSON from multi-frame structured output, so a live failure would surface as the documented `vision-unavailable` fallback.
- Agent mode depends on the 2B model's tool calling, which is unmeasured on this path.
- If the shared budget runs out before a call starts, `_shared_budget` raises before the traced provider is reached, so no trace line appears for that role. The error message still says the time budget was exceeded.
- The default path is labelled by provider, not by the SDK method used inside it.
- An agent-mode timeout cannot cancel the HTTP request; the daemon thread ends when Ollama replies or the HTTP timeout fires (existing behaviour).

## Shared-file requests for Codex

1. `docs/demo-runbook.md` and `README.md`: document `VIRASAT_LOCAL_ENGINE` (`auto` default, `strands` opt-in) and the smoke command above, next to the existing `show_strands.py` section, which still works unchanged.
2. `core.py` (optional): Full-mode fallback to `vision-unavailable` is visible only in the response. A single `log.warning("Full recipe fell back to speech notes: %s", type(exc).__name__)` in the `except` block would make it visible in server logs. No contract change needed.
3. `test_integration.py` patches `local_pipeline._setup`, so it is unaffected. Codex should rerun it during integration.

## Rollback

Delete `agents/s11_strands.py`, `agents/s11_strands_check.py`, `agents/tests/test_s11_strands.py` and this report, then restore `agents/local_pipeline.py` with `git restore agents/local_pipeline.py`. With the variable unset, the only runtime difference from `53ef692` is the per-call log line on `agents.s11_strands`.

## Handoff

`VIRASAT_LOCAL_ENGINE=strands` is implemented and passes 31 new offline tests and the 130 related existing tests (1 pre-existing Pillow skip). The default path is unchanged and still covered by its tests. Real inference with qwen3-vl:2b is the one unverified step. Run `.\local.ps1 -m agents.s11_strands_check` alone and add the `LIVE` lines to this report.
