# Virasat SAM local API harness

A self-contained AWS SAM project that runs the Virasat API adapter as a Python 3.12 Lambda handler behind a local HTTP API (payload format 2.0). It is for **local emulation and portability testing only**. It has no deployment command, no `samconfig`, no outputs and no cloud services. The Windows development server (`server.py`, port 8765) and the Vite proxy are unchanged and remain the way to run Virasat.

## Layout

| Path | Purpose |
|---|---|
| `template.yaml` | One function, four `HttpApi` routes, `PayloadFormatVersion: "2.0"`, `CodeUri: build/package/` |
| `src/app.py` | Lambda entry point `app.handler` |
| `src/virasat_sam/adapter.py` | Event parsing, routing, limits, errors. No inference logic |
| `src/virasat_sam/operations.py` | Lazy calls into `core.analyze`, `core.check`, `core.validate` |
| `prepare.py` | Copies an explicit allowlist (`core.py` plus the files above) into `build/package/` and verifies hashes |
| `events/` | Synthetic events, `expected.json` and `generate.py` that rebuilds them |
| `tests/` | Offline tests. `test_sam_cli.py` is opt-in and skipped by default |
| `sam-local.ps1` | Local SAM helper: `check`, `prepare`, `build`, `invoke`, `start` |

`build/` and `.aws-sam/` are ignored by `integrations/sam/.gitignore`.

## Routes

| Route | Behaviour |
|---|---|
| `GET /api/health` | `{"status":"ok"}`. Says nothing about models |
| `POST /api/analyze` | Same headers, modes (`speech`, `quick`, `detailed`, `full`), languages (`auto`, `hi`) and media types as `server.py`. Body capped at 3 MiB decoded |
| `POST /api/check` | JSON `{"step":…, "jpeg":"<base64>"}`, JPEG start/end markers and a non-empty cue, as in `server.py`. Capped at 1 MiB |
| `POST /api/validate-evidence` | SAM-only. JSON `{"recipe":…, "observations":…}` checked by the real `core.validate`. Returns `consistent` (200) or `inconsistent` (422) and never echoes the input. Capped at 256 KiB |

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

## Future asynchronous upload design (documentation only)

The development server accepts up to 200 MiB in one synchronous request and can take minutes. A Lambda proxy event caps the request at about 6 MB and an HTTP API integration at 30 s, so a hosted version would need a different flow. Nothing below is implemented or provisioned.

1. `POST /api/uploads` validates type, declared size (≤ 200 MiB) and duration intent, creates a job ID and returns a short-lived (≈ 5 min) presigned single-part `PUT` URL to a private, encrypted bucket prefix such as `uploads/{jobId}/input.video`. Multipart upload is only needed above 5 GB.
2. An object-created notification queues the job. Processing runs where the models are, such as a GPU or CPU container task with its own time limit (Lambda stops at 15 minutes and has no GPU). It downloads to request-local scratch storage and deletes it in a `finally` block.
3. Job state lives in a table keyed by job ID with a TTL of about 24 h: `queued`, `running`, `done`, `failed`, plus the sanitized error text. `GET /api/jobs/{id}` returns state and, once done, the recipe JSON. Clients poll with backoff.
4. Raw uploads are deleted when processing ends, with a bucket lifecycle rule (≈ 1 day) as a backstop. Results expire with the job. Nothing is public.
5. The same `X-Virasat`, size, media-type and no-store rules apply, plus authentication, which the loopback server does not need.

A local container run says nothing about deployment readiness: IAM, networking, cold starts, quotas, model hosting and cost are untested.

## Rollback

Delete `integrations/sam/` and `docs/dev-log/sprint11-sam.md`. No other file depends on them.
