# Recipe generation baseline

**20 December 2026 · Windows · Baseline revision `09da040`**

The three local changes cover speech and OCR, frame selection and photo checks, and recipe drafts and questions. The benchmark used the default local `auto` route with cloud permission off. No AWS services were provisioned, no AWS processing was requested and no deployment was made. The opt-in cloud integration was outside the change set.

## What changed

- Keep repeated digits and mixed fractions intact. Handle more Hindi counts, ranges and ingredient links. Ignore nutrition overlays and negated or conditional screen labels. Continue to require readings from separate timestamps.
- Rank current instructions above retrospective speech and avoid frames nearer to a prohibition. Share Hindi, Hinglish and English food names between label matching and local photo checks. A cue naming carrots cannot be confirmed by onions alone. Conflicting vessel information and replay instructions lead to uncertainty. A positive bubbling cue on milk needs evidence of bubbling, not evidence of dryness.
- Preserve later repeated additions, recover independent parts of long draft groups and avoid repeated captions. Match a quantity to the food in its own speech window. Do not use a milk measurement to resolve a salt or duration question.
- Apply the existing fragment checks to default English Full generation. Retain verbatim evidence and ask the cook about an incomplete action instead of accepting a generated ending. Several question and grouping changes apply to speech drafts, Quick and Detailed only. The Full pipeline does not run draft enrichment on successful generation.

## Matched real runs

Each pair below is **Earlier build → Updated build**. Times in seconds include browser upload or gallery input through the corresponding UI result. One clean run per version and clip. The step nearest the specified frame was selected by evidence time. Every photo used a real local model and returned `uncertain` in both versions.

| Recording | Photo time | Full | Photo | Steps | Sampled Hindi errors / words |
|---|---:|---:|---:|---:|---:|
| Licensed pasta excerpt | 68.50 | 39.4 → 39.6 | 18.0 → 21.9 | 3 → 2 | No Hindi reference |
| Paneer | 5.54 | 122.7 → 126.1 | 21.7 → 20.0 | 13 → 13 | 15/42 → 15/42 |
| Chai | 142.97 | 121.0 → 114.8 | 23.6 → 20.1 | 15 → 16 | 3/36 → 3/36 |
| Dal | 116.15 | 155.9 → 162.0 | 23.6 → 20.7 | 16 → 16 | 8/79 → 8/79 |
| Paratha | 92.53 | 105.5 → 106.7 | 22.2 → 19.0 | 11 → 11 | 11/76 → 11/76 |
| **Total** | | **544.5 → 549.2** | **109.1 → 101.7** | **58 → 58** | **37/233 → 37/233** |

- **Reliability.** Both versions passed 5/5 Full runs with no sample or draft fallback. All five gallery responses matched the displayed decision. Each run passed correction with a bilingual title, save, reload with original evidence and measurements, search, sort, cancelling deletion and confirmed deletion. Each used a disposable profile. No physical camera test.
- **Speech and labels.** The extracted speech segments were identical across versions for each recording. Word error stayed at 15.9% on eight previously prepared development excerpts. These are not independently transcribed full videos. All nine paneer screen events matched the historical reviewed set exactly, including timestamps, the two oil additions, the cashew range and optional honey. The other recordings supplied no comparable OCR benchmark.
- **Grounding.** In both sets, all 58 cited speech quotes matched the source transcript at the cited time. Both had 28 questions. The same three recordings had accepted visual evidence, pasta at 68.50 s, chai at 142.97 s and paratha at 92.53 s. Selecting a candidate for paneer or dal did not establish a visual match. Quote fidelity does not establish that a recipe is complete or that the cook's words were recognized correctly.
- **Recipe differences.** The pasta result dropped commentary at 38.02 s that accompanied a cut-off amount. It kept the 68.43 s instruction with the 68.50 s stirring frame. It asks how to finish the truncated 71.78 s line. The split quantity remains unresolved. Chai gained a count-bearing passage at 31.70 s and an amount question. Its transcript is noisy and the amount needs review. Full recipe JSON for paneer, dal and paratha was unchanged.
- **Performance.** Combined time was 653.6 → 650.9 s. Full was 4.7 s slower in aggregate and photos were 7.4 s faster. The single pass per condition, process startup, Windows memory pressure, cache warmth and background work do not establish a sustained improvement.

## Memory

Peak working sets in MiB from Windows GetProcessMemoryInfo. The Python values cover each fresh API process through both requests. Each temporary llama-server peak was read before closing the process. Browser, Vite, resident Ollama and other processes are excluded. Peaks need not coincide and should not be added.

| Recording | API peak | Full runner peak | Photo runner peak |
|---|---:|---:|---:|
| Pasta | 254.0 → 255.3 | 2522.3 → 2514.4 | 2569.8 → 2214.1 |
| Paneer | 873.7 → 873.5 | 2559.8 → 2525.3 | 2575.9 → 2565.2 |
| Chai | 864.2 → 865.5 | 2550.7 → 2566.0 | 2528.4 → 2541.0 |
| Dal | 863.8 → 863.3 | 2517.9 → 2382.0 | 2164.9 → 2583.4 |
| Paratha | 858.6 → 858.6 | 2195.0 → 2544.5 | 2502.9 → 2583.9 |

Worst observed API peak was 873.7 → 873.5 MiB. Worst runner peak was 2575.9 → 2583.9 MiB. There is no demonstrated memory saving.

## Separating photo recognition from step selection

The generated-step checks were inconclusive even though all ten inference requests returned usable decisions. The pasta bowl is outside the supported pan/pot scope. The paneer step lacked a confirmed endpoint on the baseline and the candidate reported a food mismatch. Dal was flagged as blurred. The chai and paratha checks did not confirm food in a pan. A negative model description is not independent ground truth about a photo.

Four additional calls per version used the original JPEGs and fixed cues from [the earlier controls](full-validation.md#photo-controls-after-the-first-pass), bypassing automatic step selection. Each expected outcome is a test expectation, not a food safety judgment.

| Image and requested appearance | Earlier first pass | Earlier isolated retry | Updated first pass |
|---|---|---|---|
| Chai, foamy tea | proceed | — | proceed |
| Paratha dough, foamy tea | uncertain | — | uncertain |
| Paneer preparation, golden oil | no answer | proceed | proceed |
| Paratha dough, smooth lentils | no answer | uncertain | uncertain |

Two baseline calls returned the no-answer fallback after 101.5 and 96.3 seconds. Count those as failed inferences, even though the UI decision field was uncertain. Memory pressure and a resident local model were observed during the control batch. This does not isolate the cause. Repeating just those two calls after the resident runner exited gave the expected outcomes in 19.1 and 19.3 seconds. The updated build matched 4/4 first time, the earlier build matched 2/4 first time and 4/4 after retries. These small samples do not establish higher photo accuracy or reliability. Keep the uncertain state and the existing call limits.

## Regression checks

| Check | Result |
|---|---|
| New targeted tests applied to each version | 35/80 baseline, 80/80 integrated |
| Python discovery with real Whisper and licensed excerpt enabled | 496 passed, two optional tests skipped |
| Separate no-Pillow test | Passed |
| Separate live local prefer-strands test on licensed excerpt | Passed in 39.4 seconds |
| Frontend | Typecheck passed, 248/248 tests across 19 files |

The 80 targeted tests include 26 speech/OCR, 26 recipe, 27 vision and one compact composition test. They deliberately target previously observed defects and include an internal consistency check. A missing helper or unexpected output can cause an error on the older implementation. The pass counts measure regression coverage, not recognition accuracy.

## Reproduction and limits

- Compare an isolated copy of the baseline with the same code plus the recipe reliability changes. Use the same front end, existing Windows Python environment, verified local Qwen3-VL 2B bundle, Tesseract, IndicConformer Hindi and Whisper Tiny for the English clip. Keep `VIRASAT_ALLOW_CLOUD=0`, `HF_HUB_OFFLINE=1`, `VIRASAT_LOCAL_ENGINE=auto` and optional job/search services off. Set `VIRASAT_WHISPER_MODEL` to the existing local Tiny directory. Use one API and Vite server at a time.
- Follow [Full validation](full-validation.md) using `qa_full.py` at 390 × 844, the frame times above and `--hindi` on the four Hindi inputs. The private videos were SHA-256 checked against the saved manifest. A second server started too early during the baseline batch. The affected dal and paratha attempts and aborted candidate launch were excluded and rerun sequentially. No failed model control was discarded.
- The local comparison harness, metrics and per-run logs are under ignored `private/s13/` on the test machine. Private media and reference transcripts are excluded from Git. The timing and memory observations apply only to this machine.
- For offline tests, use `.\local.ps1 -m unittest discover -v` with `VIRASAT_REAL_MODEL_TEST=1` and `VIRASAT_REAL_VIDEO` pointing to the licensed excerpt. Run `.\.venv\Scripts\python.exe -S -m unittest agents.tests.test_rescue.WithoutPillow` and, separately, set `VIRASAT_S12_LIVE=1` for `.\local.ps1 -m unittest agents.tests.test_s12_strands.LiveComparisonTests`. In `web`, run `npm.cmd run typecheck` and `npm.cmd test -- --maxWorkers=1`.
- Priorities for further work are independently annotated quantities and cues, especially paneer, more representative pan photos, different speech-to-frame offsets and repeated cold/warm runs under measured memory pressure. No cloud or public-site claims follow from this local benchmark.
