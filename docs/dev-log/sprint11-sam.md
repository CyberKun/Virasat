# Sprint 11 · Session 3 · AWS SAM local API portability

Date 20 December 2026. Base `main` at `53ef692`, unchanged. No commits, stashes, deployments, installs, image pulls or AWS calls were made.

## Changed paths

All new, all inside the assigned scope.

- `integrations/sam/` — `template.yaml`, `README.md`, `.gitignore`, `prepare.py`, `sam-local.ps1`, `src/app.py`, `src/virasat_sam/{__init__,adapter,operations}.py`, `events/` (13 synthetic events, `expected.json`, `generate.py`), `tests/` (`_support.py` plus five test modules)
- `docs/dev-log/sprint11-sam.md` — this report

Ignored output created by test and prepare runs: `integrations/sam/build/package/` (5 staged files and a manifest) and `integrations/sam/build/aws-isolation/` (two empty AWS config files used by `sam-local.ps1`).

Not touched: `server.py`, `core.py`, `contracts/`, `web/`, README, manifests, lockfiles, AWS adapters, benchmarks, root files. During this session other sessions changed `agents/local_pipeline.py` and `web/src/pages/VaultPage.tsx` and added `agents/s11_strands*.py`, `web/src/lib/s11Search.ts` and `integrations/opensearch/`. I left all of them alone. The SAM code does not import any of them.

## Design decisions

- **Payload format 2.0 with `HttpApi` events.** Four routes on one function: `GET /api/health`, `POST /api/analyze`, `POST /api/check`, and SAM-only `POST /api/validate-evidence`. Python 3.12, `Timeout: 29` to sit under the 30 s HTTP API integration limit. The environment pins `VIRASAT_ALLOW_CLOUD=0`, `AWS_EC2_METADATA_DISABLED=true`, `HF_HUB_OFFLINE=1`, `OLLAMA_NO_CLOUD=1`. No `Outputs`, policies, roles, storage or `samconfig`. There is no deploy action anywhere.
- **Staged package, not the repo.** `CodeUri: build/package/`. `prepare.py` copies a five-file allowlist (`core.py` and the adapter sources), writes a SHA-256 manifest and verifies that the folder holds exactly those files with matching hashes and no forbidden path or suffix. It refuses to stage into the repo root, any ancestor of it, the SAM source folder, or a non-empty folder without a previous manifest.
- **Adapter with injected operations.** `adapter.Adapter(operations_factory)` does all HTTP work. `operations.py` imports `core` lazily and calls `core.analyze`, `core.check` and `core.validate`. No recipe or inference logic was copied. `NoDirections` from `agents.draft` is translated only after `core.analyze` raises it, so the adapter never imports `agents/`.
- **Parity with `server.py`.**
  - POST checks `X-Virasat == "1"` before the route, as the server does.
  - A POST with a query string is an unknown route, because the server compares the full target. GET ignores the query.
  - Header names are case-insensitive. `Content-Type` is parsed like `get_content_type()`, so parameters are dropped and a malformed value becomes `text/plain`.
  - The same video types, `X-Virasat-Mode` default `quick`, the same modes (a test checks them against `core.ANALYSIS_MODES`) and the languages `auto` and `hi`.
  - An empty body is 413, a bad mode or language is 422, other methods are 501.
  - The check route needs the JPEG start and end markers and `core.words(cue)`.
  - Error mapping matches the server: 503 for `ImportError`/`RuntimeError`, 422 for `NoDirections`/`KeyError`/`TypeError`/`ValueError`/`OverflowError`, otherwise 500 with only the exception class name logged. Every response has `Content-Type: application/json` and `Cache-Control: no-store`.
- **Deliberate SAM-only differences.**
  - Status 400 for a malformed event or bad outer base64.
  - Status 504 for a deadline.
  - `RecursionError` from deeply nested JSON is 422, not 503. The server would class it as `RuntimeError`.
  - `validate-evidence` rejects `NaN`/`Infinity` JSON constants.
  - The limits are smaller (below).
- **Two base64 layers kept apart.** `decode_body` handles the outer API Gateway `isBase64Encoded` body with `validate=True`. The inner `jpeg` field is decoded separately in the check path. A test sends an outer-encoded check body and a double-encoded inner field to prove that neither layer is decoded twice or skipped.
- **Event limits.** Encoded body ≤ 4 MiB, checked before decoding. Decoded body ≤ 3 MiB for analyze, ≤ 1 MiB for check and ≤ 256 KiB for validate-evidence. Headers are limited to 64 entries and 16 KiB. A test confirms that a maximum event plus the header allowance stays under the 6 MB synchronous Lambda request limit.
- **Bounded execution and cleanup.** Each job runs in a worker thread that owns a `TemporaryDirectory(prefix="virasat-sam-")` and the single concurrency slot. The deadline is the smaller of `VIRASAT_SAM_DEADLINE` (default 25 s; invalid values fall back) and the Lambda context's remaining time minus 2 s. If less than 3 s remains, the adapter returns 503 without starting work. On timeout the caller gets 504. The slot answers 409 until the worker finishes, and the worker deletes its own directory. Neither logs nor responses include request content.
- **Evidence endpoint.** It returns only `{"status": "consistent"|"inconsistent", "scope": "structural", "note": …}`, and the inconsistent case adds a fixed `error` string. The note states that the check confirms structural consistency with the submitted observations and does not verify truth. It never runs inference.
- **Truthful package behaviour.** The package has no `agents/`, `media/` or models, so analyze and check return the server's 503 "Processing unavailable" message. Health is `{"status":"ok"}` and makes no model claim. Container loopback is not the Windows host, so a container cannot reach the host's Ollama server. No host-network workaround was added.

## Commands (repository root)

```powershell
.\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_*.py"
.\integrations\sam\sam-local.ps1 check
.\integrations\sam\sam-local.ps1 prepare
.\local.ps1 -B integrations/sam/prepare.py --verify-only
.\local.ps1 -B integrations/sam/events/generate.py      # rebuilds events; a test checks they match
```

I also ran `.\local.ps1 -B -m unittest test_contract` to confirm the existing server contract still passes. It was not modified.

## Results

| Suite | Pass | Fail | Skip |
|---|---:|---:|---:|
| `integrations/sam/tests` discovery (52 tests) | 51 | 0 | 1 |
| `test_contract` (existing, unchanged) | 5 | 0 | 0 |

The skip is `test_sam_cli.SamLocalInvoke` with the reason "SAM CLI not found on PATH".

### What each kind of test proves

| Kind | Status | Evidence |
|---|---|---|
| Direct handler tests with **mocked inference** (`test_adapter.py`, 32 tests) | Passed | Happy analyze and check paths use `FakeOps` results labelled `FAKE`. Other tests cover: malformed JSON and outer/inner base64, unsupported media, a missing or wrong header, invalid mode and language, empty and oversize bodies (413 before any operation runs), status mapping with cleanup for 11 exception types, 503 text, redacted logs and bodies, the timeout/busy/late-cleanup sequence, the Lambda remaining-time guard and reproducible event files |
| **Real offline evidence validation** (`test_evidence.py`, 7 tests) | Passed | Real `core.validate` accepts the synthetic recipe and observations and rejects the counterexample (a quote missing from the transcript and a visual time with no frame) plus 10 further mutations. No submitted text appears in responses |
| **Clean-package import** (`test_package.py`, 6 tests) | Passed | Stages to a temp folder and runs `python -I -S -B`, so PYTHONPATH, the working directory and site-packages are excluded. It asserts the repo root is not on `sys.path`, `core` loads from the package, and no `boto3`, `botocore`, `agents`, `media`, `numpy`, `av`, `requests` or `urllib3` module is imported. All 13 events give the expected package status: health 200, validate 200/422, analyze and check 503, input errors 4xx. Also covers allowlist tamper detection and unsafe-destination refusal |
| Template structure (`test_template.py`, 6 tests) | Passed | Parsed with PyYAML. This is **not** `sam validate` or cfn-lint |
| SAM build, `sam local invoke`, `sam local start-api` | **Not run** | SAM CLI is not installed. The Docker CLI exists, but I did not contact the daemon or check for images |
| Real inference through SAM | **Not applicable** | The package contains no inference code or models, by design |

No live integration was verified. Every successful analyze or check result in these tests is a fake.

## Runtime prerequisites for later verification

- AWS SAM CLI on PATH. It is missing on this laptop and I did not install it.
- A running container runtime. Docker Desktop was installed. This session did not check the daemon.
- `public.ecr.aws/lambda/python:3.12` already cached. All commands use `--skip-pull-image`, so a missing image fails instead of downloading.
- `sam build` without `--use-container` uses a Python 3.12 found on PATH. No `requirements.txt` exists, so nothing is pip-installed.

## Shared-file requests for Codex

None are required. Optional items:

- If you want SAM checks in CI, add a step that runs the discovery command above. Root `python -m unittest discover` does not reach `integrations/sam/tests`, because `integrations/` has no `__init__.py`. That was intentional, so the root suite is unaffected.
- If you want the README to mention the harness, a one-line link to `integrations/sam/README.md` is enough.

## Sequential checks for Codex (after integration)

```powershell
.\integrations\sam\sam-local.ps1 check
.\integrations\sam\sam-local.ps1 build
.\integrations\sam\sam-local.ps1 invoke health                # expect 200 {"status":"ok"}
.\integrations\sam\sam-local.ps1 invoke validate-consistent   # expect 200 consistent
.\integrations\sam\sam-local.ps1 invoke validate-inconsistent # expect 422 inconsistent
.\integrations\sam\sam-local.ps1 invoke check-photo           # expect 503
$env:VIRASAT_SAM_CONTAINER = '1'; .\local.ps1 -m unittest discover -s integrations/sam/tests -p "test_sam_cli.py"
.\integrations\sam\sam-local.ps1 start                        # then GET http://127.0.0.1:3001/api/health
```

`events/expected.json` lists the expected `package` status for every event. Do not run `sam validate`, `sam deploy`, `sam sync` or `sam pipeline`.

## Remaining gaps

- None of the SAM CLI or container behaviour is verified. Points to confirm:
  - whether `start-api` sets `isBase64Encoded: true` for `video/*` bodies on HTTP API v2
  - how it joins repeated headers
  - whether the `$default` stage keeps `rawPath` as `/api/...`
- The 504 path cannot stop a running `core.analyze`. It frees the caller, and the worker keeps the slot until it ends. In real Lambda, the function timeout ends the environment.
- The SAM limits are well below the server's 200 MiB and 8 MiB. Real videos will get 413 from the SAM API. Large uploads need the asynchronous design in `integrations/sam/README.md`, which is documentation only and has no resources.
- Real inference inside a container would need `agents/`, `media/` and models packaged, plus a reachable model server. That is out of scope and not claimed.

## Reproduction and rollback

Reproduction: run the commands above from the repo root with `.venv` present. Tests use only the standard library, the existing PyYAML and the repo's `core.py`. They create and remove temp folders under the system temp directory.

Rollback: delete `integrations/sam/` and `docs/dev-log/sprint11-sam.md`. No other file references them.

## Handoff

The isolated SAM harness exists under `integrations/sam/`. The 52 offline tests ran with 51 passes and 1 skip. Evidence validation runs through the real `core.validate`. The clean package imports with the repo excluded and gives truthful 503s for inference. `server.py`, `core.py`, contracts and the frontend are unchanged. Codex still needs to run SAM build, invoke and start-api once SAM CLI and a cached Python 3.12 image are available.
