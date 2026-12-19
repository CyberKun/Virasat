# Sprint 12, session 2: optional local OpenSearch with Cedar for My cookbook

Base: `main` at `8d4b241` (checked with `git rev-parse HEAD`). I made no Git writes. `RecordedMoment.tsx`, `SPRINT-7-WINTER.md` and the other sessions' uncommitted files (`agents/…`, `integrations/sam/…`, `web/src/lib/s12Jobs.ts`, their tests and dev logs) were not touched. No server, container, model or OpenSearch node was started. Nothing was installed or downloaded.

## Changed files

| Path | Change |
| --- | --- |
| `integrations/opensearch/s12_api.py` | New. `dispatch()`, `LocalSearchService`, `SessionIndex`, `from_env()`. |
| `integrations/opensearch/test_s12_api.py` | New. 44 tests (25 run offline, 19 opt-in). |
| `integrations/opensearch/README.md` | Added a Sprint 12 section. |
| `integrations/cedar/policies.cedar` | New. Three policies, deny by default. |
| `integrations/cedar/schema.cedarschema.json` | New. Cedar JSON schema. |
| `integrations/cedar/virasat_cedar.py` | New. cedarpy and cedar-policy-cli evaluators, `load_evaluator()`, fail-closed `Authorizer`. |
| `integrations/cedar/policy_mirror.py` | New. Simulated Python mirror of the policies, for tests only (`genuine = False`). |
| `integrations/cedar/test_virasat_cedar.py` | New. 13 tests (8 offline, 5 opt-in). |
| `integrations/cedar/README.md` | New. Runtime setup and scope. |
| `web/src/lib/s12Search.ts` | New. Gate, consent, consented projection and the `LocalSearch` client. |
| `web/src/lib/s12SearchReact.ts` | New. `useLocalSearch(entries, query)` hook. |
| `web/src/components/S12SearchPanel.tsx`, `S12SearchPanel.css` | New. Opt-in panel with scoped styles (`.s12-panel`). |
| `web/src/pages/VaultPage.tsx` | Renders the panel on the local app, adds service matches to browser matches, `all` is memoized, the search box has `enterKeyHint="search"`. |
| `web/src/test/s12Search.test.ts`, `s12Search.page.test.tsx`, `s12Search.public.test.tsx`, `s12SearchFake.ts` | New. 65 tests and a mocked service. |
| `docs/dev-log/sprint12-search.md` | This report. |

`web/src/lib/vault.ts` is unchanged. I did not need it. The `virasat:family:v1:<id>` schema, `family.ts`, `s11Search.ts`, `virasat_search.py` (including `CookbookIndex` and its `virasat-s11-test-*` rule), shared CSS, Vite config and `server.py` are unchanged.

## How it works

**Gate.** `localSearchAllowed()` returns false when `publicDemo` (from `site.ts`) is true, or when the page host is not loopback (`localhost`, `127.0.0.0/8`, `[::1]`). The panel and client do not exist on the Pages build. On the local app, nothing is sent until the person ticks at least one field group, ticks "I understand…" and presses "Turn on local search". Consent is stored as `virasat:search-consent:v1` = `{version: 1, fields, at}`, outside the vault prefix.

**What is sent.** `consentedDoc(entry, fields)` returns `{id}` plus the chosen fields of `s11Search.projectEntry(entry)`, so the existing projection, edits-win rule and URL stripping apply. Media, raw entries, evidence, transcripts, questions, timestamps, source labels and credentials never leave the browser. The panel's field groups are: recipe titles (`title`, `originalTitle`), cook's name, family memory, ingredients and amounts, steps, cooking cues and family answers. Nothing is preselected.

**Panel text.** The panel says what is never sent and that each copy belongs to the tab and lasts at most 30 minutes. It says the copy is deleted when the person leaves My cookbook, turns local search off or the copy expires. It explains that browser search always runs. It also says this is a single-person convenience, not a shared or protected account. Status updates use `aria-live="polite"`. Pending cleanup uses `role="alert"` and a "Try deleting again" button. All controls are native buttons and checkboxes with labels, at least 44 px tall, and full width under 480 px.

**Results.** Browser search (`s11Search`) always runs and stays authoritative. When the client is `ready` (every saved recipe's current consented projection has been confirmed indexed), the page sends the query after 200 ms. If the reply is for the same query, the same session and the same recipe version, its ids can add matches. They are intersected with the ids in this browser, shown in vault order, and labelled "Found by local search". A service reply never hides a browser match. Partial consent, lag or engine differences therefore cannot make a saved recipe disappear from results. Any timeout (1.5 s), incomplete sync, stale reply, denial or outage falls back to browser search only.

**Lifecycle in the client** (`LocalSearch`):
- Initial sync: `session` call, then batches of up to 25 documents, kept under 262,144 bytes. A recipe too large for one request stays browser-only, and the status says so.
- Saves and edits, in this tab or another (`storage` events already reload the vault): only changed documents are re-sent. Removals send `remove`.
- Turning off: increments a generation counter, aborts in-flight sync and query requests, removes consent, then calls `revoke`. Late replies from the old generation are ignored. A session reply that arrives after turning off is revoked at once, never used. Session creation is not aborted, so its capability can still be revoked.
- Unconfirmed deletion: the capability goes into `virasat:search-cleanup:v1` (at most 8). The panel shows the pending copy, and "Try deleting again" retries. A reload shows the notice but sends nothing until the person retries.
- Leaving the page (unmount): revokes this tab's copy (`keepalive`).
- Service restart (`401 unknown_session`) or expiry (`410 expired`): the client revokes the old capability, starts a new session and syncs again, at most twice before showing the fallback.
- `403 denied`, `400` or `410 revoked`: the client drops the capability, asks for deletion and stays browser-only. It never retries and never uses another remote path.
- Failed sync (`unavailable` or `timeout`): the copy keeps its capability. A sync is retried no more than every 10 s when the person searches, and "ready" is never shown until it completes.
- Consent removed in another tab: this tab revokes its own copy.

## Interface for Codex (`integrations/opensearch/s12_api.py`)

```python
status, payload = s12_api.dispatch(method: str, path: str, headers, body: bytes) -> tuple[int, dict]
```

- `headers` may be a `Mapping`, an `http.client.HTTPMessage` or a list of pairs. Names are case-insensitive. A header that appears twice is refused (400).
- `body` is the raw request bytes. The cap is **`MAX_BODY_BYTES = 262_144` bytes**, inclusive. Read at most that many bytes. Larger bodies get 413.
- It never raises. Unexpected errors return `500 {"code": "internal"}`. Replies never contain recipe text.
- Every route needs:
  - `POST`;
  - an exact path (no query string);
  - `X-Virasat: 1`;
  - `Content-Type: application/json`;
  - `Host` in the allowed list, and `Origin` exactly `http://<that Host>`;
  - `Sec-Fetch-Site`, if present, equal to `same-origin`;
  - none of `Forwarded`, `X-Forwarded-*`, `Via` or `X-Real-IP`;
  - a matching `Content-Length`, if sent;
  - a JSON object with no duplicate keys and no NaN.
- The default allowed hosts are `127.0.0.1` and `localhost` on ports 8765, 5173 and 4173. Override them with `VIRASAT_LOCAL_SEARCH_HOSTS` (comma-separated, loopback only). There are no CORS headers.
- Order of refusal: 404, 405, header and origin 403, 415, 413, 400, then `503 disabled`, `503 no_evaluator` or `503 not_configured`.

Session protocol:

| Route | Request | Success | Notes |
| --- | --- | --- | --- |
| `session` | `{"consent": {"version": 1, "fields": [...]}}` | `201 {capability, expiresAt, fields, maxBodyBytes, maxDocs}` | Creates a random session id, collection id and index `virasat-s12-session-<24 hex>`. `_meta` holds the capability's SHA-256, session id, expiry and fields. At most 16 live sessions, otherwise 429. |
| `sync` | `{"docs": [{"id", <exactly the consented fields>}, …]}` (1–25) | `200 {indexed: [ids]}` | Cedar checks that the fields written are a subset of the consented ones. A partial failure returns `indexed` so far. |
| `query` | `{"q": "<≤120 chars>"}` | `200 {ids: [...]}` | Returns only ids this session indexed, best first. |
| `remove` | `{"ids": [...]}` (1–100) | `200 {removed, missing}` | |
| `revoke` | `{}` | `200 {erased: true, found}`, or `202 {erased: false, pending: true}` | Marks the collection revoked before deleting. After a restart it finds the index by its `_meta` owner hash. |

All routes except `session` need `X-Virasat-Capability: <43-char token>`. Other replies:
- `401 unknown_session`: unknown or malformed capability.
- `410 expired` or `410 revoked`, with `erased`: the server attempts cleanup first.
- `403 denied`: Cedar refused.
- `503 unavailable` or `503 timeout`: the engine failed.

The client cannot name an owner, role, namespace or index, and unknown keys get 400.

Configuration, read only in `from_env()`, never by browser code:
- `VIRASAT_LOCAL_SEARCH=1`;
- `VIRASAT_CEDAR` (`auto`, `cedarpy`, `cli` or `off`) and `VIRASAT_CEDAR_CLI`;
- `VIRASAT_OPENSEARCH_URL`, `VIRASAT_OPENSEARCH_USER`, `VIRASAT_OPENSEARCH_PASSWORD`, `VIRASAT_OPENSEARCH_CA` and `VIRASAT_OPENSEARCH_ALLOW_HTTP`, through the existing loopback-only `LoopbackTransport` (no proxies, no redirects, 3 s timeout);
- `VIRASAT_LOCAL_SEARCH_TTL` (60–7200 s, default 1800).

**Cleanup.** `service().sweep()` deletes revoked and expired collections. Every 300 s it also checks for expired orphans from a previous process. To count as an orphan, an index must match `^virasat-s12-session-[0-9a-f]{24}$` and carry `_meta.tag == "virasat-s12-session"`. Every deletion needs Cedar's janitor permit. Indices without the tag, and all other indices, are never modified. `dispatch()` runs the sweep opportunistically, at most every 30 s.

## Cedar

The policies are in `integrations/cedar/policies.cedar`:
1. `owner-uses-own-live-collection` permits `create`, `sync`, `query`, `remove` and `revoke` when `resource.owner == principal`, both the session and the collection are live, and `resource.fields.containsAll(context.fields)`.
2. `nothing-after-revocation` forbids everything except `revoke` on a revoked collection.
3. `janitor-deletes-ended-collections` permits only `Virasat::Service::"janitor"` to `expire` a revoked or expired collection.

The principal comes from the capability. The collection's owner comes from the stored binding, kept separately, and a test corrupts the binding to show Cedar denies. Entity ids are checked against `[A-Za-z0-9_-]{1,100}` before they reach a Cedar string.

The evaluators fail closed. An answer counts as allow only when it is explicitly Allow with no diagnostics errors (cedarpy), or exit code 0 with first line `ALLOW` (CLI). Policies must validate against the schema when the evaluator loads. Exceptions, timeouts (5 s), policy errors and odd answers all deny. `Authorizer` refuses non-genuine evaluators unless a test passes `allow_simulated=True`, and `from_env()` never does. If no runtime is present, the service answers `503 no_evaluator` and external indexing stays off. Device-local vault access does not go through Cedar and is unchanged.

**Missing free dependency.** No Cedar runtime is installed on this machine: cedarpy is absent from `.venv`, and there is no `cedar` binary or cached crate. `cargo` exists, but building the CLI would download crates, so I did not. Setup for integration is in `integrations/cedar/README.md`: `pip install cedarpy` into `.venv`, or `cargo install cedar-policy-cli` and set `VIRASAT_CEDAR_CLI`. Cedar 3.0 or later is required.

## Commands and results

The process environment had `VIRASAT_ALLOW_CLOUD=0`, `AWS_EC2_METADATA_DISABLED=true`, `HF_HUB_OFFLINE=1`, `OLLAMA_NO_CLOUD=1`, `OTEL_SDK_DISABLED=true` and `SAM_CLI_TELEMETRY=0`.

| Command (from the stated directory) | Result |
| --- | --- |
| repo root: `.\local.ps1 -m unittest discover -s integrations/opensearch` | **63 run, 43 passed, 20 skipped**, 0 failed. Sprint 11: 18 passed, 1 skipped. Sprint 12: 25 passed, 19 skipped. |
| repo root: `.\local.ps1 -m unittest discover -s integrations/cedar -v` (Cedar test command) | **13 run, 8 passed, 5 skipped**, 0 failed |
| repo root: same two commands with `$env:VIRASAT_CEDAR_LIVE = "1"` | Same counts. The skips now say "No local Cedar runtime: The cedarpy package is not installed. VIRASAT_CEDAR_CLI is not set." |
| `web`: `npm.cmd test -- s11Search s12Search --maxWorkers=1` | **5 files, 112 passed** (47 s11, 65 s12), 0 skipped |
| `web`: `npm.cmd test -- --maxWorkers=1` (whole browser suite, lightweight) | **19 files, 248 passed** |
| `web`: `npm.cmd run typecheck` | Pass |

When run through `local.ps1` in Windows PowerShell 5.1, unittest's stderr output can show as a `NativeCommandError` even when the tests pass. I ran the commands via `cmd /c "powershell -File local.ps1 … 2>&1"` to read the summary. I did not run `vite build`, because it writes shared output folders.

### Every skipped runtime

| Skipped | Count | Reason printed |
| --- | --- | --- |
| `test_virasat_cedar.GenuineCedar` | 5 | Genuine Cedar not requested (`VIRASAT_CEDAR_LIVE=1`), or no runtime present. Real Cedar authorization remains unverified. |
| `test_s12_api.GenuineCedarService` (shared cases, isolation, lifecycle and consent with real Cedar) | 17 | Same reason. |
| `test_s12_api.LiveOpenSearch` (real node, session index and full service) | 2 | No disposable local OpenSearch configured (`VIRASAT_OPENSEARCH_LIVE=1` and `VIRASAT_OPENSEARCH_URL`). Real per-session indexing remains unverified. The full-service test also needs genuine Cedar. |
| `test_live_local` (Sprint 11) | 1 | No local OpenSearch configured. |

### What each layer shows

| Layer | Evidence |
| --- | --- |
| Browser gate, consent, payloads, batching, lifecycle, revocation, stale replies, timeouts, restarts, denials, cross-tab, panel, keyboard, public mode | **In-process (jsdom) against a mocked service** (`s12SearchFake.ts`). It shows what the browser sends and when. It does not exercise `server.py`, Cedar or OpenSearch. |
| Zero requests in public mode and without consent | **In-process**, with `fetch` spied. `site.ts` is mocked with `publicDemo: true`, and consent plus pending cleanup are stored. |
| `s12_api` boundary, consent, isolation, expiry, revocation race (real threads), pending cleanup, restart, orphan sweep and foreign-index safety | **In-process** with the real service code, against the **simulated** engine subset and the **simulated** policy mirror. |
| Cedar fail-closed wrappers | **Mocked** cedarpy module and CLI `subprocess.run`. |
| The 37 shared cases | Browser `LocalSearch.query`: mocked service (37 pass). `s12_api`: simulated engine (37 pass). Not run on real OpenSearch in this session. |
| Real Cedar decisions, policy and schema validity | **Unverified.** No runtime present. The opt-in table of 31 decisions is ready. |
| Real OpenSearch with `_meta`, mapping listing and per-session indices | **Unverified.** No node was configured or started. |
| Nothing was independently observed at runtime in this session. | |

## Known limits

- Neither the policy nor the schema has been parsed by real Cedar yet. A syntax or validation problem would make `load_evaluator()` return None, which keeps search off. It cannot open access.
- This is not multi-user security. The capability separates tabs on one computer. Anyone controlling the machine, the browser profile or the OpenSearch node is outside the model.
- Up to 8 pending-cleanup capabilities are kept in `localStorage` until deletion is confirmed. They only allow querying or deleting that tab's copy.
- If Cedar breaks after data was indexed, the janitor is denied too. Copies then stay until Cedar works again or an operator deletes the `virasat-s12-session-*` indices by hand.
- A non-expired copy left by a previous server process is deleted when its tab sends `revoke` (it does this after a `401`), or by the orphan sweep once it expires (at most the TTL).
- The CLI evaluator starts one process per decision. Expect tens of milliseconds per request.
- With partial consent, service matches cover only the shared fields. Browser search still covers everything.
- The CSS fallbacks are hand-picked. Real widths (320, 390, 1366 px) have not been checked in a browser.
- Vite's dev proxy is assumed not to add `X-Forwarded-*` headers (`changeOrigin: false` and the default `xfwd`). If it does, requests through port 5173 get 403.

## Required Codex wiring

1. **`server.py` mount**, before the existing `X-Virasat` and route checks in `do_POST`:
   ```python
   if self.path.startswith("/api/local-search/"):
       import importlib.util
       spec = importlib.util.spec_from_file_location("s12_api", Path(__file__).parent / "integrations/opensearch/s12_api.py")
       # cache the module after the first load
       size = self.headers.get("Content-Length", "")
       if not size.isdecimal() or int(size) > s12_api.MAX_BODY_BYTES:
           return self.reply(413, {"error": "Invalid request size", "code": "too_large"})
       status, payload = s12_api.dispatch("POST", self.path, self.headers, self.rfile.read(int(size)))
       return self.reply(status, payload)
   ```
   `s12_api` adds its own folder and `integrations/cedar` to `sys.path`. Add `do_GET` handling only if needed: `GET /api/local-search/*` already falls to 404.
2. Optionally call `s12_api.service().sweep()` on shutdown or from a timer thread.
3. Shared docs: add the opt-in, the env variables above and the runtime setup to the README or runbook.
4. Heavyweight checks, run in this order:
   - install a Cedar runtime and run both suites with `VIRASAT_CEDAR_LIVE=1`;
   - start a disposable loopback OpenSearch and run `test_s12_api.py` with `VIRASAT_OPENSEARCH_LIVE=1`;
   - run one manual pass in Edge through `server.py` and the Vite proxy (check Origin, Host and proxy headers);
   - check the panel layout at 320, 390 and 1366 px;
   - confirm the Pages build contains no `/api/local-search` request at runtime.

## Rollback

```powershell
git checkout -- web/src/pages/VaultPage.tsx integrations/opensearch/README.md
Remove-Item integrations/opensearch/s12_api.py, integrations/opensearch/test_s12_api.py
Remove-Item -Recurse integrations/cedar
Remove-Item web/src/lib/s12Search.ts, web/src/lib/s12SearchReact.ts, web/src/components/S12SearchPanel.tsx, web/src/components/S12SearchPanel.css
Remove-Item web/src/test/s12Search.test.ts, web/src/test/s12Search.page.test.tsx, web/src/test/s12Search.public.test.tsx, web/src/test/s12SearchFake.ts
Remove-Item docs/dev-log/sprint12-search.md
```

Stored recipes are unaffected. People who opted in keep two harmless keys, `virasat:search-consent:v1` and `virasat:search-cleanup:v1`. If a node was used, delete leftover `virasat-s12-session-*` indices, or let them expire under a server that still has the sweep.

## Status

- **Implemented:** the opt-in on the local cookbook, the consented-field client, the per-session service with Cedar authorization, cleanup and restart handling.
- **Tested:** in-process with mocked and simulated dependencies. All focused suites pass.
- **Not verified:** real Cedar and real OpenSearch, because neither runtime is available here. Their opt-in tests are ready and skip with clear reasons.
- **Next:** Codex mounts the routes in `server.py`.
