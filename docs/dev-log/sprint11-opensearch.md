# Sprint 11, session 2: cookbook search and optional local OpenSearch

Base: `main` at `53ef692`. I made no git state changes. `RecordedMoment.tsx`, `SPRINT-7-WINTER.md` and the other sessions' files (`agents/…`, `integrations/sam/`, `docs/dev-log/sprint11-sam.md`) were left alone.

## Changed paths

| Path | Change |
| --- | --- |
| `web/src/lib/s11Search.ts` | New. Pure projection, normalization, aliases, per-entry index and matcher. |
| `web/src/pages/VaultPage.tsx` | Search integration only: uses `s11Search`, builds the index once per load, new placeholder, a "Found in …" span in the card's existing meta line. No layout, style or storage changes. |
| `web/src/test/s11Search.test.ts` | New. Fixture parity, projection, normalization and negation tests. |
| `web/src/test/s11Search.page.test.tsx` | New. Vault page search, sort, clear, focus, removal while filtered and index-once tests. |
| `integrations/opensearch/` | New. `virasat_search.py`, `smoke.py`, `fixtures/synthetic_cookbook.json`, `test_virasat_search.py`, `test_live_local.py`, `README.md` (runbook). |
| `docs/dev-log/sprint11-opensearch.md` | This report. |

Storage keys (`virasat:family:v1:<id>`), the `FamilyEntry` schema, `family.ts`, `vault.ts`, CSS, manifests and lockfiles are unchanged.

## Design decisions

**Projection.** `projectEntry(entry)` returns only `id`, `title` (edited), `originalTitle`, `cook`, `memory`, `ingredients` (`"<amount> <unit> <ingredient>"` from measurements), `instructions`, `cues` and `answers`. If a step has an explicit edit, the edited instruction or cue replaces the original text, so a corrected-away word stops matching. Evidence text, timestamps, questions, source, draft flags and `updatedAt` are excluded. URL-like substrings (`http(s):`, `blob:`, `data:`, `file:`, `www.`) are stripped. The entry object is never mutated. A test asserts this with `structuredClone` equality.

**Existing results preserved as a superset.** The old rule is kept verbatim: `NFKC + toLocaleLowerCase` substring over edited title, cook, memory and original title. Every query the old vault matched still matches the same recipes. The existing `vault.test.tsx` passes unchanged.

**New fields use whole words only.** Query words must each match a whole normalized word somewhere in the projection (AND across words). There is no stemming, prefix or fuzzy matching. So "salt" does not find "unsalted", "gold" does not find "golden", and "चिनी" does not find "चीनी". Negation is never interpreted: "not paneer" and "nut-free" just look for those words and find nothing in the fixture. A match means the text is present. The UI makes no free-from claim, and the "Found in ingredients / steps / cues / family answers" label shows which hidden field matched.

**Normalization.** NFKC, then lower case. Zero-width characters (U+200B–U+200D, U+2060, U+FEFF) and apostrophes (`'`, `’`, `ʼ`) are removed. Devanagari digits map to ASCII (`२` → `2`), and the nukta (U+093C) is dropped so ज़ीरा = जीरा. Vowel signs and virama are kept. Words are runs of `\p{L}\p{M}\p{N}`.

**Aliases.** 14 reviewed groups, all single tokens, symmetric, with no "-free", "-less" or "without" forms: paneer/पनीर; chai/chay/चाय; ghee/घी; dal/daal/दाल; aloo/alu/आलू; gajar/carrot/गाजर; chini/cheeni/sugar/चीनी; doodh/dudh/milk/दूध; elaichi/ilaichi/cardamom/इलायची; jeera/zeera/cumin/जीरा; haldi/turmeric/हल्दी; adrak/ginger/अदरक; halwa/halva/हलवा; kheer/खीर.

**Performance.** `VaultPage` memoizes `all.map(indexEntry)` on the loaded entry list. Each keystroke only does `Set` lookups. A test spies on `indexEntry` and confirms typing "winter evening" adds no index calls.

**Adapter.**
- `virasat_search.CookbookIndex` takes the same projection and recomputes `tokens` (sorted unique words) and `legacy` (folded substring text) with a Python mirror of the browser normalizer.
- The mapping is explicit with `dynamic: strict`. Each field is `text` with analyzer `virasat_en` (standard tokenizer plus lowercase) and a `.hi` subfield (`virasat_hi`: lowercase, decimal_digit, indic_normalization, hindi_normalization). `tokens` is a keyword and `legacy` is a keyword without doc values. The analyzers have no stemmer and no stop words, because the built-in `english` analyzer drops "no" and "not".
- The query is a bool filter: either a `wildcard *<escaped folded query>*` on `legacy`, or a `terms` filter on `tokens` for every query word (with aliases). `multi_match` on the analyzed fields only ranks results. There is no `query_string`. Limits: 120 characters, 16 distinct words, at most 100 results, `_source: false`, 1 MB response cap.
- Index ownership: names must match `virasat-s11-test-*`. `create()` fails on `resource_already_exists_exception` instead of reusing the index. Every other operation, including `drop()`, is refused unless this object created the index.
- Transport: `https` with default certificate verification, plus an optional CA file. The host must be loopback (`localhost`, `127.0.0.0/8`, `::1`; `0.0.0.0` is refused). There are no proxies, no redirects, no userinfo or path in the URL. Basic credentials come from the environment and never appear in `repr` or messages. Plain `http` requires an explicit flag and is still loopback-only.
- Errors: disconnects map to `Unavailable`, timeouts to `SearchTimeout`, and non-JSON, oversized, malformed or bad-id responses to `InvalidResponse`. `search(known_ids=…)` drops stale and duplicate ids.

## Commands and results (run from the stated directory)

| Command | Result |
| --- | --- |
| `cd web; npm.cmd run typecheck` | Pass, no errors |
| `cd web; npm.cmd test -- s11Search vault family-flow` | 4 files, **64 passed**, 0 failed, 0 skipped (47 of them are `s11Search*`) |
| `.\local.ps1 -m unittest discover -s integrations/opensearch -p "test_*.py"` (repo root) | **19 run: 18 passed, 1 skipped**, 0 failed. Skip reason: "No local OpenSearch configured (set VIRASAT_OPENSEARCH_LIVE=1 and VIRASAT_OPENSEARCH_URL); real indexing remains unverified." |
| `.\local.ps1 integrations/opensearch/smoke.py --run` (repo root, nothing configured) | Prints "Not run: VIRASAT_OPENSEARCH_URL is not set. Real indexing remains unverified." and exits 2. `local.ps1` then reports "Virasat exited with code 2". That is expected; nothing was contacted. |

The process environment had `VIRASAT_ALLOW_CLOUD=0`, `AWS_EC2_METADATA_DISABLED=true`, `HF_HUB_OFFLINE=1` and `OLLAMA_NO_CLOUD=1`. No server, container, model or benchmark was started. I did not run `vite build`, because it writes shared output folders.

### What each layer proves

| Layer | Status |
| --- | --- |
| Browser search (`s11Search.ts`, `VaultPage`) | **Verified locally** in jsdom: 37 fixture cases, page flows, storage unchanged. |
| Python normalization parity | **Verified locally**: Python `projection_tokens` equals the token lists in the fixture, and the TS test checks the same lists. Both alias tables equal the fixture's. |
| Adapter query logic | **Simulated**: an in-memory evaluator of `match_all`/`bool`/`terms`/`wildcard` (`SimulatedEngine` in the test file) returns the expected ids for all 37 cases plus update, delete and stale ids. This is not OpenSearch. |
| Adapter error handling | **Mocked transport**: disconnect, timeout, invalid JSON, wrong shapes, bad ids, non-200, oversized query (never sent), existing index (left untouched), foreign index names. |
| Real OpenSearch indexing, analysis and search | **Unverified.** No local engine is configured. The live test is skipped. |

## Exact synthetic search results

Fixture order is `fx-halwa` (Nani's gajar halwa), `fx-paneer` (Paneer bhurji), `fx-chai` (Dadi’s adrak chai), `fx-dal` (Moong daal). The browser returned exactly these ids in this order. The simulated adapter returned the same sets.

| Query | Result | Why |
| --- | --- | --- |
| *(empty)* | halwa, paneer, chai, dal | empty shows all |
| `paneer` | paneer | title substring |
| `पनीर` | paneer | alias → title/ingredient/step |
| `chai` | chai | title substring |
| `चाय` | chai | ingredient "चाय पत्ती" |
| `ghee` | halwa | edited step, measurement |
| `घी` | halwa | alias |
| `daal` | dal | title substring |
| `दाल` | dal | alias → original title "Moong dal tadka" |
| `cardamom` | chai | alias → family answer "elaichi"; halwa's *evidence* mentions cardamom but evidence is excluded |
| `salt` | — | "unsalted" is a different word |
| `grate` | — | original halwa step was edited; edit wins |
| `golden` | paneer | cue |
| `gold` | chai | cue "pale gold"; no prefix match to "golden" |
| `trail` | halwa | cue |
| `milk` | halwa, chai | halwa answer and "doodh" alias; chai step |
| `SUGAR` | halwa | case fold + alias → answer "चीनी" |
| `Nani’s` | halwa | curly apostrophe normalized to `nanis` |
| `  carrot,   ghee!! ` | halwa | punctuation/spacing; carrot → गाजर measurement |
| `carrots` | halwa | edited step |
| `2 tbsp ghee` | halwa | measurement "२ tbsp ghee" |
| `२ tbsp` | halwa | Devanagari digit |
| `biryani` | — | unrelated |
| `नानी` | halwa | cook substring |
| `winter` | halwa, chai | memories |
| `चिनी` | — | different vowel sign from चीनी |
| `जीरा` / `jeera` / `cumin` | dal | step "ज़ीरा" (nukta folded) + alias |
| `not paneer` | — | "not" is just a word; no negation logic |
| `nut-free` | — | no "nut" or "free" word; "nutty" not prefix-matched |
| `papa masala` | paneer | cook + answer |
| `papa sugar` | — | every word must match |
| `!!` | — | no words, no substring |
| `ginger` | chai | alias → "adrak" |
| `dadi` | chai | cook substring |
| `gajar` | halwa | title substring |
| update paneer answer to "Papa adds jeera off the heat.", then `cumin` | paneer, dal | full-document replace |
| delete `fx-dal`, then `cumin` | paneer | scoped delete; second delete returns not-found |
| `winter` with known ids `[fx-halwa]` | halwa | stale chai id dropped |

## Boundary: current browser behaviour vs the optional adapter

- **Production** is browser-only. The vault page searches the `localStorage` entries in memory. There is no network call, no backend, no sync and no "connected" status, and the public static site needs no search server.
- **The adapter** lives in `integrations/opensearch/`. No file under `web/src` imports it; only test files import the JSON fixture. It handles synthetic documents only and is a proof that the same projection and rule can run in a local engine.
- **Known divergence.** The browser's substring rule reads the raw entry text, while the adapter's `legacy` field is built from the URL-stripped projection. A query that is a fragment of a URL inside a memory or title can match in the browser but not in the adapter. The adapter rejects documents with URL-like text in the first place. The browser has no 16-word cap (input is limited to 120 characters), while the adapter raises `QueryTooLarge`.

## Proposal: consent-based local bridge (not implemented)

1. **Consent.** Add an explicit "Index my cookbook on this computer" control on the local (non-pages) build only, off by default, with text naming the engine address and what is sent (the projection fields above, never evidence or media). Consent is stored per browser profile under a new key outside `virasat:family:v1:`, so the vault schema stays unchanged.
2. **Path.** Browser → `server.py` (same origin, existing `X-Virasat` header check) → loopback engine. The browser never talks to the cluster. `server.py` holds the credentials from its own environment and the browser never sees them.
3. **Profile isolation.** Use one index per browser profile, `virasat-cookbook-<random profile id>`, with the profile id generated and stored in that profile. The bridge only touches indices whose ids it created and records.
4. **Sync.** Send one document on each explicit save and one delete on each explicit remove. A manual "Rebuild index" re-sends the current vault. There is no background polling. Results are always intersected with the ids currently in `localStorage` (`known_ids`).
5. **Removal.** Withdrawing consent deletes that profile's index and the consent key. Clearing site data leaves an orphan index, so the local server's settings page lists Virasat-created indices for manual removal.
6. **Fallback.** If the bridge is off, unreachable, slow (over 1 s) or returns invalid data, the page silently uses `s11Search` results and states "Searching in this browser". It never shows a connected state it did not verify.

## Shared-file requests for Codex

None are required. Optional follow-ups:
- `web/src/pages/vault.css`: optional styling for `.vault-card__found`, which currently inherits the meta-line style. This file was outside my write scope.
- `README.md` or `docs/public-qa.md`: optionally mention that cookbook search now covers ingredients, steps, cues and family answers.

## Runtime prerequisites for the live check

An already-running OpenSearch 2.x bound to loopback with security enabled. The `analysis-common` filters (`indic_normalization`, `hindi_normalization`, `decimal_digit`) are bundled with OpenSearch. Runbook: `integrations/opensearch/README.md`.

```powershell
$env:VIRASAT_OPENSEARCH_URL = "https://127.0.0.1:9200"
$env:VIRASAT_OPENSEARCH_USER = "<user>"; $env:VIRASAT_OPENSEARCH_PASSWORD = "<password>"
$env:VIRASAT_OPENSEARCH_CA = "<ca.pem>"
.\local.ps1 integrations/opensearch/smoke.py --run
$env:VIRASAT_OPENSEARCH_LIVE = "1"; .\local.ps1 -m unittest integrations/opensearch/test_live_local.py
Remove-Item Env:VIRASAT_OPENSEARCH_*
```

## Remaining gaps

- Real OpenSearch behaviour is unverified: mapping acceptance, `wildcard` on keyword, `terms` parity and Hindi filter availability.
- Browsers other than jsdom were not exercised. Physical mobile layout of the new meta span is unchecked, though it reuses the existing meta line.
- The alias list is small and hand-reviewed. Plurals ("carrot" vs "carrots") are deliberately not merged.
- JavaScript and Python Unicode tables can differ for very new characters. Fixture parity covers Latin and Devanagari only.

## Reproduce

Run the three commands in the results table, from `web` and from the repo root as shown.

## Rollback

```powershell
git checkout -- web/src/pages/VaultPage.tsx
Remove-Item web/src/lib/s11Search.ts, web/src/test/s11Search.test.ts, web/src/test/s11Search.page.test.tsx
Remove-Item -Recurse integrations/opensearch
Remove-Item docs/dev-log/sprint11-opensearch.md
```

Rollback does not touch stored recipes, because search never writes to storage.

## Handoff

The cookbook search on the vault page now finds recipes by ingredient, step, cue or family answer, in English or Hindi, with 14 reviewed aliases. Everything runs in the browser, and every search that worked before still returns the same recipes. A standalone local OpenSearch adapter with strict safety limits passes offline and simulated parity tests on a shared synthetic fixture. It has not run against real OpenSearch; Codex can do that later with `smoke.py --run`.
