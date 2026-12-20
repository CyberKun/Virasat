# Local integration benchmarks

Compared with commit `53ef692` on Windows. All inference used local weights.
No AWS deployments, remote inference or billable service calls were needed.
Docker downloaded public runtime images. The earlier Kiro notes describe the
individual sessions before integration.

## Full recipe and Cooking Rescue

One instrumented pass per configuration used the licensed 75-second pasta
clip, offline Whisper Tiny, Qwen3-VL 2B and the same JPEG from 68.5 seconds.
The reference cue was “The mixture looks smooth and evenly combined.”
The baseline imported the original core and agents from a Git archive.
The run order was compact Agent, baseline, then auto.

| Path | Full | Photo | Python peak MiB | Runner peak MiB, Full / photo |
|---|---:|---:|---:|---:|
| Original engine | 40.36 s | 18.12 s | 244.7 | 2422 / 2584 |
| Default engine | 36.68 s | 17.90 s | 244.1 | 2594 / 2555 |
| Compact Strands engine | 61.13 s | 31.42 s | 276.7 | 1696 / 2233 |

Windows peak working sets came from GetProcessMemoryInfo, separately for
Python and each temporary llama-server process. Peaks can occur at different
times. They exclude the browser and resident Ollama service. Cache warmth,
memory pressure and concurrent Docker activity varied. Earlier Full runs took
101.2 s on baseline and 47.44 s on auto. A repeat using the standalone
`--compact` diagnostic completed Full in 33.64 s and the photo in 16.89 s.
All four roles reported successful live execution. These samples establish feasibility,
with too much variability to infer a speedup or memory saving.

All three returned three steps without a draft flag. All three speech starts
(38.02, 68.43 and 71.78 s) match the licensed captions. The 68.50 s image shows
mixing with a fork. All returned the same uncertain photo decision for a glass
bowl outside the pan check's scope. The first step is descriptive and the last
sentence cuts off. Matching evidence does not establish recipe completeness or
an improvement in cooking accuracy. This sample cannot measure affirmative
photo accuracy or Hindi performance.

### Which path actually ran

* `auto` retained the direct compact runner on this installation.
* `strands-compact` used Strands Agents 1.70.0 with a custom local Model adapter.
  A wrapper delegated to the original Agent call and observed four successful
  end turns for observe, compose, verify and rescue. Each agent received the
  prompt and, when applicable, image. The runner constrained generation and
  the existing validators retained control of evidence and decisions.
* Kiro's separate `strands` path through OllamaModel timed out on observation
  after 212 s under load. Its stream returned no usable photo answer. Full
  fell back to speech notes. This remains experimental. The diagnostic now
  rejects missing roles, malformed streams and application fallback.

Use the [demo runbook](demo-runbook.md#show-aws-strands-running-locally)
to repeat the live test. Set `VIRASAT_LOCAL_ENGINE=strands-compact` in the
server process to exercise this option in the local web app. Unset it to
restore auto. A missing verified Windows bundle stops the agent path.

## Cookbook search

The 37 synthetic cases use four invented recipes. Legacy search matched the
expected IDs in 16 cases. Browser search matched 37 and real OpenSearch
2.19.3 matched 37. The engine also passed update, removal and repeat removal.
The smoke run dropped its temporary index. The test node bound to loopback
and was removed. No private cookbook was exported.

| Measurement | Earlier filter | Browser index | Local OpenSearch |
|---|---:|---:|---:|
| Four records, ms per query | 0.003 | 0.002 | 26.59 |
| 400 repeated records, ms per query | 0.272 | 0.092 | Unmeasured |
| Setup | None | 11.27 ms for 400 | 4.28 s for four |
| Additional memory | No index | 1.46 MiB heap for 400 | 912 MiB container sample |

Node 24 ran the real TypeScript matcher. Times are median batch durations
divided by 37 after five warmups. OpenSearch used the median of individual
loopback requests including HTTP. Container usage includes the JVM and
plugins. Browser heap excludes the stored entries. These measure different
costs. The browser stays independent of the search service.

Run `node --expose-gc integrations/opensearch/benchmark.mjs` and follow
the [live smoke instructions](../integrations/opensearch/README.md).

## SAM CLI

SAM CLI 1.175.0 built the allowlisted Python 3.12 package. Docker ran both
local invocation and the loopback HTTP API. Health returned 200, matching
evidence 200, inconsistent evidence 422, analysis and photo checks 503.
The minimal package excludes model dependencies. Validation checks structure
and source consistency only. Use the existing app server for inference.

On the same valid fixture, median time across five batches of 100 calls was
0.010 ms for core validation and 0.078 ms for the in-process adapter. Python
peak working set remained 19.1 MiB at both checkpoints. HTTP validation took
3.83 s including local container overhead. The initial health call took 64 s
with image preparation. SAM reported 512 MB for every invocation, identical
to its configured limit. Actual container peak memory remains unconfirmed.
See the [SAM harness](../integrations/sam/README.md).

## Regression coverage

| Check | Result |
|---|---|
| Python discovery with real-model tests and the licensed video enabled | 380 passed, one Pillow-absent case skipped |
| Browser unit and component tests | 161 passed, typecheck and static build passed |
| Local OpenSearch suite | 19 passed including the real node |
| Local SAM suite | 52 passed including container invocation |
| Built static site in Edge | 27 checkpoints passed at widths 320, 390 and 1366 px |
| Local Chromium upload at 390 × 844 | Full 39.3 s, photo 18.1 s, both HTTP 200, all four Agent roles confirmed |

The upload test used `qa_full.py` with the licensed clip and bowl photo. It
reopened the saved recipe with its original evidence, edited a bilingual title,
searched, sorted, cancelled deletion and then removed the test entry.

The static walkthrough test covers saved answers, reload and cookbook search.
The real Whisper checks included a tone, synthesized speech and the licensed clip
(11 transcript segments and 24 candidate frames). Offline SDK routing tests
used fake transport and are excluded from the live inference evidence above.
