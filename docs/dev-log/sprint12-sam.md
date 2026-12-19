# Sprint 12 · Session 3 · SAM-gated asynchronous local inference

Date 20 December 2026. Base `main` at `8d4b241`, still HEAD. I made no Git writes, installs, image pulls, model downloads, deployments, AWS calls or server, container or model starts. `RecordedMoment.tsx`, `SPRINT-7-WINTER.md` and other sessions' uncommitted work (`agents/*`, `integrations/opensearch/s12_*`, `integrations/cedar/`, `web/src/lib/s12Search.ts`) are untouched.

One slip happened and was fixed. A PowerShell edit ran in the wrong working directory and created an empty `s12_jobs.py` at the repo root. I confirmed it was 0 bytes and created by me, then removed it.

## Changed files

New:
- `integrations/sam/s12_jobs.py`: the host job manager, plan verifier and `--probe` CLI. Standard library only.
- `integrations/sam/src/virasat_sam/planner.py`: the SAM-side planner handler.
- `integrations/sam/tests/_s12.py`, `test_s12_jobs.py`, `test_s12_planner.py` and `test_s12_live.py`.
- `web/src/lib/s12Jobs.ts` and `web/src/test/s12Jobs.test.ts`.
- `docs/dev-log/sprint12-sam.md` (this file).

Modified (all inside `integrations/sam/`):
- `src/app.py`: routes `rawPath == /api/local-jobs/plan` to the planner. Everything else still goes to the unchanged `Adapter`.
- `template.yaml`: adds a fifth `HttpApi` event, `POST /api/local-jobs/plan`. It is still one function, with no new environment variables and no policies, storage or outputs.
- `prepare.py`: adds `virasat_sam/planner.py` to the allowlist (now 6 files).
- `sam-local.ps1`: adds a `probe` action. It sends synthetic metadata to the running planner and never starts anything.
- `README.md`: adds the Sprint 12 section, runbook and rollback.
- `tests/test_template.py`: the route set now includes the planner route, and the original four are still asserted.
- `tests/test_package.py`: checks the six-file allowlist. The clean `-I -S` probe now also gets a real plan from the staged package.
- `tests/test_sam_cli.py`: the opt-in container test also invokes a freshly generated plan event.

`adapter.py`, `operations.py`, `events/` and the four original routes are unchanged.

## Interface

### Host routes (mounted by Codex)

| Route | Request | Success |
|---|---|---|
| `POST /api/local-jobs/analyze` | Raw video body with `Content-Type` `video/mp4\|webm\|quicktime` and `Content-Length` ≤ 200 MiB. Same headers as `/api/analyze`: `X-Virasat: 1`, `X-Virasat-Mode` (default `quick`) and `X-Virasat-Language` (`auto\|hi`). Optional `X-Virasat-Duration`, a number with 0 < s ≤ 300 | `202 {"id","key","status":"planning"}` |
| `POST /api/local-jobs/check` | `application/json` `{"step","jpeg"}`, ≤ 8 MiB. Needs JPEG start and end markers and `core.words(step.cue)` | `202` as above |
| `GET /api/local-jobs/{id}` | `X-Virasat: 1`, `X-Virasat-Job-Key: <key>` | `200 {"id","status","active","elapsed", "plan"?, "result"?, "error"?, "code"?}` |
| `DELETE /api/local-jobs/{id}` | Same headers | `202 {"status":"cancelling"}` while the worker runs, `200 {"status":"removed"}` after it stops |

- **Statuses:** `planning` and `running` are active. The terminal statuses are `done`, `failed`, `timeout` and `cancelled`.
- **`active`:** stays `true` until the worker thread actually stops, even after a timeout or cancel.
- **`code` values:**
  - 503: planner unavailable, or the same models-unavailable message as the sync route
  - 422: planner denial, no spoken directions, or invalid input or result
  - 502: the plan could not be verified
  - 504: timeout
  - 499: cancelled
  - 410: abandoned
  - 500: the result was too large, or another processing failure
- **Rejections on the request itself:**
  - 403 for a missing header or a request that is not same-origin loopback
  - 404 for an unknown route, an unknown job or a wrong key (all three look the same)
  - 409 busy, 413 size, 415 media type, 422 invalid input
  - 429 with `Retry-After: 1` for polling too fast
  - 503 when the manager is shutting down
- Every response sends `Cache-Control: no-store`, `nosniff` and no CORS headers.
- **Same-origin check:**
  - The client address must be loopback.
  - The `Host` header must name `127.0.0.1`, `localhost` or `::1`, with no userinfo.
  - If an `Origin` header is present, it must equal `http://` + Host.
  - If `Sec-Fetch-Site` is present, it must be `same-origin`.
  - The Vite proxy (`changeOrigin: false`) passes these checks.
- When `VIRASAT_SAM_JOBS` is not `1`, every route under `/api/local-jobs/` answers `404 Unknown route`.

### Handler signature

```python
s12_jobs.HostOperations.from_core(core, NoDirections) -> HostOperations   # analyze, check, words, no_directions
s12_jobs.LocalJobs.from_env(slot: BoundedSemaphore, ops: HostOperations) -> LocalJobs
LocalJobs.handle(request: http.server.BaseHTTPRequestHandler) -> bool   # True = response written
LocalJobs.shutdown(timeout: float = 5.0) -> int                        # workers still running
```

`handle` uses `request.command`, `path`, `headers`, `rfile`, `wfile`, `client_address`, `connection.settimeout`, `send_response`, `send_header` and `end_headers`. It returns `False` for any path outside `/api/local-jobs`.

### Planner (SAM, `POST /api/local-jobs/plan`)

- **Request:** exactly the keys `version`, `jobId`, `operation`, `mode`, `language`, `size`, `seconds`, `nonce`, `issuedAt` and `expiresAt`.
  - `jobId` is 22 base64url characters and `nonce` is 43.
  - For a photo check, `mode`, `language` and `seconds` must all be `null`.
  - The validity window must be 10 to 300 s. The planner allows 60 s of clock skew and rejects an expired window.
  - The body is ASCII JSON of at most 4 KiB. `NaN` is rejected.
- **Allow response:** `{"version":1,"decision":"allow","binding","plan":{…echoed fields, steps, limits:{maxSeconds,maxResultBytes}},"issuer":{"kind":"sam-local","function","requestId"}}`.
- **Deny response:** a 4xx with `{"version":1,"decision":"deny","error":"<fixed label>"}`. It never echoes the input.
- **Binding:** `sha256("virasat-s12-plan\n" + canonical_json(request))`. The same function exists on both sides, and a test checks that they match.

### Host verification before dispatch

The host rejects the plan unless every check below passes:
- HTTP 200 with `application/json`, and a response of at most 16 KiB
- exact top-level, plan, limits and issuer key sets
- `decision == allow`, with an integer version
- a binding that matches under a constant-time compare
- every echoed field equal to the request after canonicalisation, so `30.0` does not match `30`
- steps equal to the fixed list for the operation
- integer limits in range. The host keeps the smaller of the plan's limit and its own.
- the current time not past `expiresAt` (stale)
- a nonce that has not been seen before (replay)

Plans issued for another job fail the binding check. The planner is called once per job and never retried. There is no fallback to the synchronous route.

### Host defaults (`Limits`)

| Limit | Default |
|---|---|
| Upload size | Video 200 MiB, check 8 MiB |
| Upload read timeout | 60 s, same as `server.py` |
| Run time | Analyze ≤ 900 s, check ≤ 240 s. The planner tightens analyze per mode: speech 420 s, quick and detailed 600 s, Full 900 s |
| Result size | Analyze 1 MiB, check 16 KiB |
| Polling | At least 0.25 s apart, at most 4000 polls per job |
| Abandonment | No poll for 90 s |
| Retention | Finished records are kept 600 s |
| Records | At most 8. The oldest finished record is evicted first |
| Planner | HTTP timeout `VIRASAT_SAM_PLAN_TIMEOUT` (default 90 s, clamped to 1–240). Port `VIRASAT_SAM_PORT` (default 3001, must be 1024–65535). The host `127.0.0.1` is fixed |

There is no queue. Each job holds the shared `server.slot` from before the upload until its worker stops, so the sync and async routes share one-at-a-time execution, and a busy slot answers 409. Cancel, timeout, abandonment and shutdown only stop the result from being returned. Python cannot interrupt `core.analyze`, so the worker keeps the slot and its input folder until it returns. Then it deletes the folder (`mkdtemp` `virasat-job-*`) and releases the slot exactly once. Late results are discarded.

Logs contain only a 6-character job ID prefix, states, error keys and exception class names. They never contain the key, nonce, media, cue text or paths.

### TypeScript client (`web/src/lib/s12Jobs.ts`)

The module has no imports. `createJobClient<R, C>({enabled, parseRecipe, parseCheck, makeError, fetch?, createXhr?, sleep?, now?, poll?})` returns `{enabled, analyzeVideo(file, handlers), checkPhoto(step, jpeg, handlers)}`.

- **Handlers:** `JobAnalyzeHandlers` extends the current `AnalyzeHandlers` with `seconds?` and `onProgress?({stage: "uploading"|"planning"|"running", elapsed})`.
- **Enabling:** `jobsEnabled(import.meta.env)` is true only when `MODE !== "pages"` and `VITE_VIRASAT_SAM_JOBS === "1"`.
- **Polling:** starts at 500 ms and multiplies by 1.5 up to 3 s. It honours `Retry-After`. It gives up after 20 min or 1200 polls, and after 3 consecutive network errors.
- **Cleanup:** an abort, timeout or terminal failure sends a keepalive `DELETE`. A `done` result also sends `DELETE` to remove the record.
- **Key handling:** the key stays in memory and travels only in the request header.

## Commands (repository root)

```powershell
.\local.ps1 -m unittest discover -s integrations/sam/tests
cd web; npm.cmd test -- s12Jobs --maxWorkers=1; npm.cmd run typecheck; cd ..
try { .\integrations\sam\sam-local.ps1 probe } catch { $_ }   # negative control when SAM is not running
```

I ran the Python suite with process-only `VIRASAT_ALLOW_CLOUD=0`, `AWS_EC2_METADATA_DISABLED=true`, `HF_HUB_OFFLINE=1`, `OLLAMA_NO_CLOUD=1`, `OTEL_SDK_DISABLED=true` and `SAM_CLI_TELEMETRY=0`. `sam-local.ps1` sets the same variables itself, plus an empty AWS configuration.

## Results

| Suite | Tests | Pass | Skip | Fail |
|---|---:|---:|---:|---:|
| `integrations/sam/tests` discovery | 102 | 95 | 7 | 0 |
| ↳ Sprint 11 (`adapter` 32, `evidence` 7, `package` 6, `template` 6, `sam_cli` 1) | 52 | 51 | 1 | 0 |
| ↳ `test_s12_jobs` | 36 | 36 | 0 | 0 |
| ↳ `test_s12_planner` | 8 | 8 | 0 | 0 |
| ↳ `test_s12_live` (opt-in) | 6 | 0 | 6 | 0 |
| `vitest s12Jobs` | 22 | 22 | 0 | 0 |
| `tsc -b --noEmit` (whole web project) | n/a | passed | | |

Skip reasons:
- Default runs: "set VIRASAT_S12_SAM_LIVE=1 with sam-local.ps1 start already running", and "SAM CLI not found on PATH" for the Sprint 11 container test.
- With `VIRASAT_S12_SAM_LIVE=1` and nothing listening: all 6 live tests skip with "SAM local API not reachable on 127.0.0.1:3001". I observed this.

### Kinds of evidence

| Kind | What it is | Status |
|---|---|---|
| **Mocked transport** | `FakeRequest` stands in for the HTTP handler without a socket. In TypeScript, fetch and `XMLHttpRequest` are doubles. | All tests pass |
| **Synthetic handlers** | `SyntheticOps` returns fixtures labelled `SYNTHETIC`. It is used for every successful host job in the offline suite. No model ran. | All tests pass |
| **Real planner code, in-process** | `planner.handle` is called directly, both standalone and as the manager's transport. It reports `issuer.function = null` because no Lambda runtime sets it. Also covered: the staged six-file package under `python -I -S` issued a plan with the repo and site-packages excluded. | All tests pass |
| **Real transport, negative control** | `http.client` to a closed loopback port. The job ends `failed` with code 503 and the operation is never called. `sam-local.ps1 probe` against 127.0.0.1:3001, where nothing was listening, printed `analyze: plan refused (planner: ConnectionRefusedError)` and failed. | Observed |
| **Real SAM local API over HTTP** | `test_s12_live.LiveSamPlanner` expects `issuer.function == "VirasatLocalFunction"`, checks denial and refuses a replay | **Not run**: SAM CLI is not on PATH and nothing is listening on port 3001 |
| **Real host inference after a real plan** | `test_s12_live.LiveHostInference` covers: the real `core.check` on a Pillow-drawn synthetic image, the real Full `core.analyze` on `VIRASAT_S12_VIDEO`, and an unavailable-SAM negative control using the real core | **Not run**: heavy, needs SAM, models and an operator-supplied clip |
| `sam local invoke` of the plan event | Added to `test_sam_cli.py` | **Not run** |

Nothing in this report verifies live SAM or live inference.

Offline cases covered include:
- disabled routes, and the `from_env` flag and port fallback
- planner field, window, expiry and event validation
- binding parity between host and planner
- malformed plans (16 mutations plus bad JSON, `NaN`, oversize, content type, 500 and deny)
- stale plans, replay, and a plan meant for another job
- unavailable, denied, malformed and error-status planners, each with no dispatch
- oversize, zero, non-decimal and missing lengths, never read from the body
- media type, mode, language and duration
- bad photo bodies, including deep JSON nesting
- a truncated upload, with cleanup
- origin cases: cross-site `Origin`, `null`, port mismatch, `Sec-Fetch-Site`, DNS-rebinding Host, userinfo and a non-loopback client
- wrong, missing or other-job keys, a key in the query string, path traversal and unsupported methods
- poll rate and count limits
- shared slot use with the sync route
- six parallel submissions: exactly one 202, five 409, one execution
- cancel while planning (never dispatched) and cancel while running (slot and input kept until the worker stops, then cleaned up and the result discarded)
- timeouts seen by a poll and by the worker, abandonment, shutdown, retention and eviction
- error mapping for six exception types
- result size, result type and `NaN` in a result
- log redaction

## Dependencies

- **Host and planner:** standard library only. The live photo test uses the Pillow already in `.venv`.
- **SAM CLI:** missing from PATH on this laptop today, although Sprint 11 validation used SAM CLI 1.175.0. I did not install it.
- **Container runtime:** the Docker CLI is present. I did not contact the daemon or check images.
- **Live runs need:** SAM CLI, a cached `public.ecr.aws/lambda/python:3.12` x86-64 image, `sam-local.ps1 build` and `start`, and for inference the installed local models.

## Known limits

- **Planner trust:** the planner is a policy gate, not authentication. Any process that owns the loopback port could issue a well-formed plan. The binding proves a response was made for this exact request and nonce, and nothing more. There is no shared secret, because the brief excludes host secrets in Lambda.
- **Function name:** the `AWS_LAMBDA_FUNCTION_NAME` value that SAM local injects is assumed to be the logical ID `VirasatLocalFunction`. That is unconfirmed until a live run.
- **Cold start:** the first plan after `start-api` can take about 60 s while the container starts, which is why the default planner timeout is 90 s.
- **Clocks:** the plan window and skew assume the host and container clocks agree to within 60 s. Docker Desktop's clock can drift after the machine sleeps.
- **Cancel:** a cancel cannot interrupt a running model. The slot, and therefore 409 on both routes, persists until the worker finishes, up to the run-time limit.
- **Shutdown:** worker threads are daemon threads. A hard process kill during a job can leave one `virasat-job-*` temporary folder. There is no startup sweep, so that nothing outside the manager's own folders is ever deleted.
- **Duration:** `X-Virasat-Duration` is a declared hint only. The real 300 s limit is still enforced by `media.pipeline` and `core.validate`.
- **Dropped POST:** if the browser aborts during the check POST after the server has accepted the job, the job runs unobserved. It is abandoned after 90 s and its result is discarded.
- **Queue and identity:** there is no queue and no per-user identity. That fits a single-user loopback tool.

## Required Codex wiring (shared files)

1. **`server.py`:**
   ```python
   import importlib.util, sys
   _spec = importlib.util.spec_from_file_location("s12_jobs", Path(__file__).resolve().parent / "integrations" / "sam" / "s12_jobs.py")
   s12_jobs = importlib.util.module_from_spec(_spec); sys.modules["s12_jobs"] = s12_jobs; _spec.loader.exec_module(s12_jobs)
   jobs = s12_jobs.LocalJobs.from_env(slot, s12_jobs.HostOperations.from_core(core, NoDirections))
   # first statement of do_GET and do_POST:
   if jobs.handle(self): return
   def do_DELETE(self):
       if not jobs.handle(self): self.reply(404, {"error": "Unknown route"})
   # __main__: try: serve_forever() finally: jobs.shutdown(5)
   ```
   - Registering the module in `sys.modules` is required because of the dataclasses. I verified that this snippet loads.
   - Mount after `slot` is defined. Keep `/api/analyze` and `/api/check` as they are.
2. **`web/src/lib/api.ts`:**
   - Define the client after `ApiError`, `parseRecipe` and `parseCheck`: `const jobs = createJobClient({ enabled: !publicDemo && jobsEnabled(import.meta.env), parseRecipe, parseCheck, makeError: (m, s) => new ApiError(m, s) })`.
   - In `analyzeVideo` and `checkPhoto`, delegate when `jobs.enabled` and otherwise keep the current code path.
   - Optionally pass `seconds` from `readVideoDuration` and surface `onProgress` stages in the upload UI.
   - The import direction is `api.ts → s12Jobs.ts` only.
3. **Environment and docs:**
   - Document `VIRASAT_SAM_JOBS=1` (server process) and `VITE_VIRASAT_SAM_JOBS=1` (Vite dev or build), plus the optional `VIRASAT_SAM_PORT` and `VIRASAT_SAM_PLAN_TIMEOUT`.
   - Public and `pages` builds stay disabled regardless.
4. **Cross-session tests:** add the SAM discovery command to any CI list. Root discovery does not reach `integrations/sam/tests`.

## Sequential heavy checks for Codex

```powershell
.\integrations\sam\sam-local.ps1 build
$env:VIRASAT_SAM_CONTAINER = '1'; .\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_sam_cli.py"; Remove-Item Env:VIRASAT_SAM_CONTAINER
.\integrations\sam\sam-local.ps1 start            # separate terminal, leave running
.\integrations\sam\sam-local.ps1 probe            # expect two "verified plan ... function=VirasatLocalFunction"
$env:VIRASAT_S12_SAM_LIVE = '1'; .\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_s12_live.py"
# With models idle and the server not processing:
$env:VIRASAT_S12_REAL_INFERENCE = '1'; $env:VIRASAT_S12_VIDEO = '<licensed clip path>'
.\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_s12_live.py" -v
```

After the wiring, a browser run with both flags should show `POST /api/local-jobs/analyze` answering 202, then polls ending `done`. Stop the SAM API and repeat: the job should end with 503 "Local SAM planner unavailable" and nothing should run.

## Rollback

- **Sprint 12 only:**
  1. Unset both flags.
  2. Remove the `server.py` and `api.ts` wiring.
  3. Delete the new files listed above.
  4. Revert the Sprint 12 hunks in `app.py`, `prepare.py`, `template.yaml`, `sam-local.ps1`, `README.md`, `test_package.py`, `test_template.py` and `test_sam_cli.py`.
- **Without the wiring:** nothing imports these files, so deleting them is enough.

## Status

- **Implemented:** SAM-gated host jobs, the planner, the TypeScript client, the runbook and the tests.
- **Offline:** 95 Python tests and 22 TypeScript tests pass, and the typecheck passes. 7 opt-in tests skip with stated reasons.
- **Negative control:** real loopback connection refusal blocks execution.
- **Not verified:** the real SAM plan over HTTP, the container invocation and real host inference after a plan. These wait on SAM CLI and Codex's sequential live run.
