# Optional local OpenSearch adapter (Sprint 11 proof)

This folder holds a local proof of integration. Virasat's cookbook search runs entirely in the browser (`web/src/lib/s11Search.ts`). Nothing here is imported by the web bundle or started by `server.py`, and nothing here reads the vault in `localStorage`. The adapter only ever sees the synthetic fixture.

Run `node --expose-gc integrations/opensearch/benchmark.mjs` from the project root with Node 24 to compare the old filter and browser index. The [integration report](../../docs/sprint11-validation.md) also covers the live node.

## Files

| Path | Purpose |
| --- | --- |
| `virasat_search.py` | Adapter: normalization mirror, explicit mapping, bounded queries, loopback transport, scoped index ownership. Standard library only. |
| `smoke.py` | Opt-in CLI that runs the fixture against a preconfigured loopback engine on a disposable index. |
| `fixtures/synthetic_cookbook.json` | Shared fixture: four invented `FamilyEntry` objects, their projections and tokens, aliases, 37 query cases and an update/delete scenario. The browser tests use the same file. |
| `test_virasat_search.py` | Offline tests with a scripted transport and an in-memory simulator of the query subset. |
| `test_live_local.py` | Live test, skipped unless explicitly enabled. |

## Offline tests (no engine needed)

From the repository root:

```powershell
.\local.ps1 -m unittest discover -s integrations/opensearch -p "test_*.py"
```

The simulator evaluates only `match_all`, `bool`, `terms` and `wildcard` in memory. It shows that the adapter's query logic and normalization agree with the browser on the fixture. It does not show that OpenSearch indexes or analyzes the data the same way.

## Live check (for Codex, after integration)

Prerequisite: an OpenSearch instance that is already running, bound to loopback, with its security plugin enabled. This sprint does not install, pull or start one.

```powershell
$env:VIRASAT_OPENSEARCH_URL = "https://127.0.0.1:9200"
$env:VIRASAT_OPENSEARCH_USER = "<local user>"
$env:VIRASAT_OPENSEARCH_PASSWORD = "<local password>"
$env:VIRASAT_OPENSEARCH_CA = "<path to the local CA certificate>"   # if the cert is self-signed
.\local.ps1 integrations/opensearch/smoke.py --run
# or, as a unit test:
$env:VIRASAT_OPENSEARCH_LIVE = "1"
.\local.ps1 -m unittest discover -s integrations/opensearch -p "test_live_local.py"
```

`smoke.py` exits 0 on pass, 1 on mismatch or engine error and 2 when not configured. It creates `virasat-s11-test-<12 hex>`, refuses to proceed if that name exists, and deletes only that index in a `finally` block. Certificate verification stays on. Plain `http` needs `--allow-http` (or `VIRASAT_OPENSEARCH_ALLOW_HTTP=1` for the unit test) and is still loopback-only. Proxies and redirects are never followed. Credentials are read from the environment and never printed.

Remove the variables afterwards with `Remove-Item Env:VIRASAT_OPENSEARCH_*`.

## Matching rule (same in browser and adapter)

A recipe matches when the folded query is a substring of the edited title, cook, memory or original title, which is the earlier vault behaviour. It also matches when every query word, or one of its reviewed aliases, is a whole word somewhere in the projection. In OpenSearch, a `wildcard` on the pre-folded `legacy` keyword handles the first rule, and `terms` filters on the pre-normalized `tokens` keyword handle the second. `multi_match` over the analyzed `text` and `.hi` subfields only ranks results. The analyzers have no stemmer and no stop words, so "no" and "without" are never dropped.
