# Engine routing, search and local jobs

Based on main at `8d4b241`. AWS cloud inference stayed disabled. No deployment,
cloud API calls for processing, or credit use. The [AWS budget](aws-demo-budget.md)
is a proposal. Private S3 upload and Amazon Transcribe are future work.

## What ran

The server now mounts opt-in local jobs and cookbook search. The public pages
build keeps the static walkthrough and browser storage. The synchronous
routes and default `auto` engine remain available without Docker.

| Local check | Result |
|---|---|
| Cedar via cedarpy 4.12.2 | 13 passed, including genuine policy evaluation |
| OpenSearch 2.19.3 | 63 passed, including a real node with disposable indices |
| Browser search at 390 px | Four synthetic entries, no requests before consent, title-only sync, correct halwa ID, confirmed erase and browser fallback |
| SAM CLI 1.175.0 | 99 of 102 passed with three host inference checks skipped in the suite. The unavailable-planner negative control passed separately |
| Static build | Typecheck and build passed. All 27 Edge checkpoints passed at 320, 390 and 1366 px |
| Python discovery | 416 of 418 passed. The separate live Agent test then passed in 49.7 s. The remaining case requires Pillow to be absent |
| Frontend tests | All 248 passed across 19 files after correcting the cookbook privacy wording |

### Full recipe and photo

The real mobile-width Chromium test ran through Vite, the host job manager
and two Docker SAM plans. The host executed the local models. The Lambda
handler received only metadata. Both results identified the planner as
VirasatLocalFunction. One Agent turn completed for each of observe, compose,
verify and rescue. The app preserved evidence on reload and passed bilingual
editing, search, sorting, cancel and deletion. This was a separate end-to-end
test from the two skipped host unit cases.

| Licensed 75-second clip | Full | Photo | Outcome |
|---|---:|---:|---|
| Direct auto | 54.16 s | 22.05 s | Three steps, uncertain photo |
| Initial direct prefer-strands | 49.11 s | 21.86 s | Rejected Full output, speech draft, uncertain photo |
| After review fix, browser through SAM | 72.4 s | 46.4 s | Two steps, uncertain photo |

Before the fix, peak Python working sets were 246.9 and 248.8 MiB for auto
and prefer-strands. Temporary runner peaks for Full were 2161 and 2427 MiB.
The second run failed the Full check despite four successful SDK calls.
These measurements do not establish a speed, accuracy or memory improvement.
The final browser run also includes planning, polling and media processing.

The verifier rejected both steps when it had too little context for
“Combine them.” Review now receives bounded earlier speech for pronouns,
separate from eligible evidence. The accepted command at 68.43 s aligned
with the visual at 68.50 s. The last instruction at 71.78 s remains an
incomplete quote with a review question. The split quantity is omitted.
This is a short excerpt, not evidence of a complete recipe or improved Hindi
accuracy. On this machine the verified Windows runner also failed to start
once under memory pressure. Keep the new policy opt-in.

## Reproduction

Run heavyweight checks separately. Start the local planner following the
[SAM instructions](../integrations/sam/README.md). In the host shell set
`VIRASAT_SAM_JOBS=1`, `VIRASAT_LOCAL_ENGINE=prefer-strands`,
`VIRASAT_ALLOW_CLOUD=0` and the local Whisper model path. Start
`.\local.ps1`. Start Vite from web with `VITE_VIRASAT_SAM_JOBS=1`.
Use a Playwright environment at the repo root for
`python qa_full.py web/public/laura-pasta-75.webm <jpeg-path> --at 68.5 --jobs`.
For a direct comparison use
`.\local.ps1 -m agents.s12_compare --live --photo <jpeg-path>`.

For the independent search test follow the [OpenSearch instructions](../integrations/opensearch/README.md),
install the optional Cedar runtime in an isolated environment and enable
`VIRASAT_LOCAL_SEARCH=1` in the host shell. Start Vite and run
`python qa_search.py` against a disposable loopback search node. Removing
the service flags and restarting the host and Vite restores the default paths.
Revoke search consent and confirm cleanup before stopping the node.
