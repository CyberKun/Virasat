# Virasat SAM local API harness

A self-contained AWS SAM project that runs the Virasat API adapter as a Python 3.12 Lambda handler behind a local HTTP API (payload format 2.0). It is for **local emulation and portability testing only**. It has no deployment command, no `samconfig`, no outputs and no cloud services. The Windows development server (`server.py`, port 8765) and the Vite proxy are unchanged and remain the way to run Virasat.

## Layout

| Path | Purpose |
|---|---|
| `template.yaml` | One function, five `HttpApi` routes, `PayloadFormatVersion: "2.0"`, `CodeUri: build/package/` |
| `src/app.py` | Lambda entry point `app.handler`. Sends `/api/local-jobs/plan` to the planner, everything else to the adapter |
| `src/virasat_sam/planner.py` | Sprint 12. Validates job metadata and issues a bound execution plan. Never sees media |
| `s12_jobs.py` | Sprint 12. Host-side job manager loaded by `server.py`. Not part of the Lambda package |
| `src/virasat_sam/adapter.py` | Event parsing, routing, limits, errors. No inference logic |
| `src/virasat_sam/operations.py` | Lazy calls into `core.analyze`, `core.check`, `core.validate` |
| `prepare.py` | Copies an explicit allowlist (`core.py` plus the files above) into `build/package/` and verifies hashes |
| `events/` | Synthetic events, `expected.json` and `generate.py` that rebuilds them |
| `tests/` | Offline tests. `test_sam_cli.py` is opt-in and skipped by default |
| `sam-local.ps1` | Local SAM helper: `check`, `prepare`, `build`, `invoke`, `start`, `probe` |

`build/` and `.aws-sam/` are ignored by `integrations/sam/.gitignore`.

## Routes

| Route | Behaviour |
|---|---|
| `GET /api/health` | `{"status":"ok"}`. Says nothing about models |
| `POST /api/analyze` | Same headers, modes (`speech`, `quick`, `detailed`, `full`), languages (`auto`, `hi`) and media types as `server.py`. Body capped at 3 MiB decoded |
| `POST /api/check` | JSON `{"step":…, "jpeg":"<base64>"}`, JPEG start/end markers and a non-empty cue, as in `server.py`. Capped at 1 MiB |
| `POST /api/validate-evidence` | SAM-only. JSON `{"recipe":…, "observations":…}` checked by the real `core.validate`. Returns `consistent` (200) or `inconsistent` (422) and never echoes the input. Capped at 256 KiB |
| `POST /api/local-jobs/plan` | Sprint 12, SAM-only. Job metadata in, bound execution plan out (200) or `{"decision":"deny"}` (4xx). Capped at 4 KiB. See below |

`validate-evidence` is a **structural consistency check**. It confirms that each quote sits inside a transcript segment at the cited time, that visual evidence points at a listed frame, that IDs are unique and that times fall within the duration. It cannot tell whether the observations or the recipe are true.

All POST routes require `X-Virasat: 1` and answer with `Content-Type: application/json` and `Cache-Control: no-store`. Error bodies are the same sanitized `{"error": …}` messages as `server.py`. Additional SAM-only statuses: 400 for a malformed event or outer base64 body and 504 when the local deadline passes.

### Inference in the package

The staged package contains `core.py` but not `agents/`, `media/` or any model. `/api/analyze` and `/api/check` therefore answer **503 Processing unavailable**, which is the truthful result. They never return a fabricated recipe or photo decision. Successful analyze and check flows are covered only by tests with injected fakes labelled `FAKE`.

A Lambda container's `127.0.0.1` is the container itself, not the Windows host, so it cannot reach the host's Ollama server. This harness does not add host networking, weaken loopback checks or call any AWS SDK.

## Limits

Synchronous Lambda invocation accepts at most 6 MB of request payload including the event envelope. Base64 adds a third. The adapter rejects an encoded body over 4 MiB with 413 before decoding, then checks the decoded size per route. Work runs in a worker thread with a request-local `TemporaryDirectory` under the system temp folder. The deadline is the smaller of `VIRASAT_SAM_DEADLINE` (25 s) and Lambda's remaining time minus 2 s. On timeout the caller gets 504, the slot stays busy (409) until the worker finishes, and the worker removes its own directory.

## Commands (from the repository root)

```powershell
# Offline tests, no SAM CLI or container needed
.\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_*.py"

# Stage and verify the package
.\integrations\sam\sam-local.ps1 prepare

# Prerequisite report (looks for commands only; does not contact a container daemon)
.\integrations\sam\sam-local.ps1 check
```

Build needs SAM CLI and Python 3.12. Invocation and HTTP serving also need a running container runtime and a cached Python 3.12 Lambda image for x86-64. The helper sets `SAM_CLI_TELEMETRY=0`, `AWS_EC2_METADATA_DISABLED=true`, a dummy region and empty AWS files. It clears credential variables for the command and restores the original environment afterwards. SAM uses `--skip-pull-image` to skip refreshes. First use can still require an architecture-specific image and a local emulation image build.

```powershell
.\integrations\sam\sam-local.ps1 build
.\integrations\sam\sam-local.ps1 invoke health
.\integrations\sam\sam-local.ps1 invoke validate-consistent
.\integrations\sam\sam-local.ps1 start          # http://127.0.0.1:3001/api/health
$env:VIRASAT_SAM_CONTAINER = '1'; .\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_sam_cli.py"
```

Do not run `sam validate` (it may contact AWS), `sam deploy`, `sam sync` or `sam pipeline`.

## Sprint 12 local jobs (opt-in)

With `VIRASAT_SAM_JOBS=1` in the `server.py` process, four host routes accept Full generation and photo checks asynchronously. Media never leaves the host and models never enter Lambda.

1. The browser streams the video (or the check JSON) to `POST /api/local-jobs/analyze|check` on the host. The host applies the same `X-Virasat`, media type, size, mode, language and JPEG checks as `/api/analyze` and `/api/check`, takes the shared `server.slot`, writes the video to a private `virasat-job-*` temporary folder and answers **202** `{"id", "key", "status":"planning"}`.
2. A host worker posts only metadata (`operation`, `mode`, `language`, `size`, optional declared `seconds`, `jobId`, a random `nonce`, `issuedAt`, `expiresAt`) to the fixed loopback planner `http://127.0.0.1:3001/api/local-jobs/plan` (port from `VIRASAT_SAM_PORT`, host fixed). No media, file names, capability, cue text or credentials are sent. Lambda never calls the host.
3. The planner validates every field and window and returns a plan with fixed steps, time and result limits, and `binding = sha256("virasat-s12-plan\n" + canonical(request))`.
4. The host checks status, content type, size, exact keys, binding, each echoed field, steps, limits, issuer, expiry and nonce reuse. Only then does it call `core.analyze` or `core.check` with the configured local engine. Plan failure, denial, a stale or replayed plan or any mismatch means nothing runs.
5. The browser polls `GET /api/local-jobs/{id}` with `X-Virasat-Job-Key: <key>` and removes or cancels with `DELETE`. The key never appears in a URL.

The planner is a policy gate, not an authenticated service. Any local process that owns the loopback port could answer, which is the same trust level as the local Ollama endpoint. Run it only on a machine you control.

Runbook (local only, cached images, telemetry off, empty AWS configuration):

```powershell
# Terminal 1: build once, then serve the planner on 127.0.0.1:3001
.\integrations\sam\sam-local.ps1 build
.\integrations\sam\sam-local.ps1 start
# Terminal 2: confirm a verified plan with synthetic metadata
.\integrations\sam\sam-local.ps1 probe
# Terminal 2: run the host with jobs enabled
$env:VIRASAT_SAM_JOBS = '1'; .\local.ps1
# Opt-in checks against the running planner; add real inference only when models are idle
$env:VIRASAT_S12_SAM_LIVE = '1'; .\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_s12_live.py"
```

Remove `VIRASAT_SAM_JOBS` (or set it to anything but `1`) to disable the routes. They then answer 404 as if unmounted.

## Future asynchronous upload design (documentation only)

The development server accepts up to 200 MiB in one synchronous request and can take minutes. A Lambda proxy event caps the request at about 6 MB and an HTTP API integration at 30 s, so a hosted version would need a different flow. Nothing below is implemented or provisioned.

1. `POST /api/uploads` validates type, declared size (≤ 200 MiB) and duration intent, creates a job ID and returns a short-lived (≈ 5 min) presigned single-part `PUT` URL to a private, encrypted bucket prefix such as `uploads/{jobId}/input.video`. Multipart upload is only needed above 5 GB.
2. An object-created notification queues the job. Processing runs where the models are, such as a GPU or CPU container task with its own time limit (Lambda stops at 15 minutes and has no GPU). It downloads to request-local scratch storage and deletes it in a `finally` block.
3. Job state lives in a table keyed by job ID with a TTL of about 24 h: `queued`, `running`, `done`, `failed`, plus the sanitized error text. `GET /api/jobs/{id}` returns state and, once done, the recipe JSON. Clients poll with backoff.
4. Raw uploads are deleted when processing ends, with a bucket lifecycle rule (≈ 1 day) as a backstop. Results expire with the job. Nothing is public.
5. The same `X-Virasat`, size, media-type and no-store rules apply, plus authentication, which the loopback server does not need.

A local container run says nothing about deployment readiness: IAM, networking, cold starts, quotas, model hosting and cost are untested.

## Rollback

Sprint 12 only: unset `VIRASAT_SAM_JOBS`, remove the `server.py` and `api.ts` wiring, then delete `s12_jobs.py`, `src/virasat_sam/planner.py`, `tests/_s12.py`, `tests/test_s12_*.py`, `web/src/lib/s12Jobs.ts`, `web/src/test/s12Jobs.test.ts` and `docs/dev-log/sprint12-sam.md`, and revert the Sprint 12 edits to `app.py`, `prepare.py`, `template.yaml`, `sam-local.ps1`, `test_package.py`, `test_template.py` and `test_sam_cli.py`.

Everything: delete `integrations/sam/` and `docs/dev-log/sprint11-sam.md`. No other file depends on them.
