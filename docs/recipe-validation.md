# Recipe generation and evidence validation

20 December 2026 · Baseline revision [d3100df](https://github.com/CyberKun/Virasat/commit/d3100dfd4193159345b9198e149126852056ab66)

**What changed for a cook.** Full generation retained all 58 previously cited speech windows and added the paneer passage at 126.95 s about butter and heat. Its quantity still needs the cook’s confirmation. Three incomplete Hindi passages now ask for context without claiming the entire recording ended. Speech recognition and the number of specific sensory checkpoints were unchanged on these five recordings.

## Scope and method

- We compared the new results with the [previous validation run](baseline-validation.md). Its local Python sources in agents and media, core and server matched the merged archive after line-ending normalization. This is a historical comparison, not randomized timing trials.
- Ran the final local code in fresh Python processes with the same Chromium flow, inputs, gallery JPEGs, step selection and models. The four original Hindi videos passed the saved SHA-256 checks. Used the 75-second licensed pasta clip, Whisper Tiny, IndicConformer Hindi, Tesseract and local Qwen3-VL 2B. Cloud inference was disabled. No deployed infrastructure, cloud processing or new AWS resources.
- Ran one browser and local inference job at a time with the default auto engine. Repeated paneer, pasta and chai after refining the Hindi fragment logic. All final measurements below use the final code. The other two runs already used those changes. Verified the six changed production source files against the tested copy. The data and logs remain outside version control.
- [Browser procedure](full-validation.md) at 390 × 844 using qa_full.py with Full, the listed photo times and Hindi enabled for the four Hindi inputs. The browser asserts actual API results, a non-sample recipe without a draft flag, the displayed photo decision and bilingual edits. Each run saved and reopened original evidence, searched, sorted, cancelled deletion, removed the entry and verified persistence. Gallery input was tested. No physical camera test.

## Measured results

Each pair reads Baseline → Current. Timings in seconds are from the browser. Runner and API working sets are recorded separately.

| Recording | Photo time | Steps | Full | Photo | Sample word errors in both |
|---|---:|---:|---:|---:|---:|
| Pasta | 68.50 | 2 → 2 | 39.6 → 34.3 | 21.9 → 15.3 | No Hindi reference |
| Paneer | 5.54 | 13 → 14 | 126.1 → 133.4 | 20.0 → 17.7 | 15/42 |
| Chai | 142.97 | 16 → 16 | 114.8 → 100.7 | 20.1 → 17.3 | 3/36 |
| Dal | 116.15 | 16 → 16 | 162.0 → 141.3 | 20.7 → 19.5 | 8/79 |
| Paratha | 92.53 | 11 → 11 | 106.7 → 97.5 | 19.0 → 20.9 | 11/76 |
| **Total** | | **58 → 59** | **549.2 → 507.2** | **101.7 → 90.7** | **37/233** |

Both versions completed 5/5 Full workflows. Combined measured time was 650.9 → 597.9 seconds, 53.0 seconds lower in this pass. Paneer generation and paratha photo latency increased. Startup, Windows memory pressure, process scheduling and cache warmth vary. These data do not establish a sustained speedup.

| Peak working set in MiB | Baseline | Current |
|---|---:|---:|
| Python API through both requests | 873.5 | 873.1 |
| Temporary Full model runner | 2566.0 | 2616.6 |
| Temporary photo runner | 2583.9 | 2586.7 |

Measured with Windows GetProcessMemoryInfo. Peaks can occur at different times. Browser, Vite, resident Ollama and system memory are excluded. No demonstrated memory saving.

## Accuracy and coverage

- **Speech.** All five final transcripts, including segment times, matched the saved baseline transcripts. Hindi WER stayed at 15.9% on eight development excerpts. These references have not been independently human-verified. Paneer remained weakest at 35.7%.
- **Quantities.** The same baseline scorer found two explicit number-and-unit pairs in the eight excerpts. Both matched in their respective windows in both versions. This sample is too small for a general quantity accuracy estimate. All nine reviewed paneer OCR events matched the prior reference, including amounts, units, repeated confirmations, cashew range and optional honey. The pasta excerpt still does not establish the split quantity in Full.
- **Completeness.** All 59 speech citations matched transcript text at their timestamps. Of 87 speech windows, 58 → 59 were cited. The same baseline rules flagged 40 affirmative action windows and both versions cited all 40. Those rules cannot identify all cooking instructions. Existing instructions, cues and evidence remained intact when compared by speech time. Question count rose from 28 to 30. Questions changed at 66.80 s in paneer, 74.35 s in dal and 105.35 s in paratha. A count of steps or questions is not a measure of whether a beginner could recreate a dish.
- **Sensory cues.** Both versions produced six specific checkpoints after excluding generic review prompts. These comprised four bubbling cues in chai, one softening cue in paneer and one crackling cue in dal. A sound cue alone cannot be judged from a photo. Accepted action frames remained pasta 68.50 s, chai 142.97 s and paratha 92.53 s. There was no additional visual match for paneer or dal.
- **Photo decisions.** Both versions returned `uncertain` for all five automatically selected steps. The model could not confirm food in a pan for pasta, chai or paratha, could not confirm the expected food for paneer and flagged blur for dal. These explanations reflect the model’s interpretation of the photos.
- **Controlled comparisons.** With [manually specified cues](full-validation.md#photo-controls-after-the-first-pass), both versions matched all four expected decisions on the first attempt. Foamy tea and golden oil returned `proceed`. Both mismatched dough examples returned `uncertain`. The controls test photo interpretation separately from step selection. We measured no improvement in photo decisions.

## Integration and regression checks

The local changes guard Hindi retry facts, separate competing measurements, recognize additional sensory expressions, compare required visual states and clean up failed runner starts. Integration fixed identical verbatim instructions collapsing across separated speech windows. Each occurrence now receives its own review. Other fixes distinguish a vague duration from a missing quantity, avoid connecting remote speech windows and prevent a partial appearance or a Hindi prohibition from authorizing a step.

- New targeted tests against both implementations passed 35/69 → 69/69. Speech 8/16 → 16/16, visual 3/11 → 11/11, Full and lifecycle 24/42 → 42/42. These are defect-focused tests on synthetic inputs and include mocked runner behavior.
- Python discovery with the real local Whisper tests enabled passed 565 tests and skipped two optional cases. Both passed separately, including the no-Pillow test and the live local prefer-strands test in 35.66 seconds.
- TypeScript, 248 frontend tests across 19 files, an isolated static production build and 27 local Edge checkpoints passed at 320, 390 and 1366 px. These were local tests. Neither public site was updated.

## Remaining limitations

A confirmed quantity split between independent speech windows still requires clarification when the evidence cannot support the association. The same-source verifier intentionally refuses to invent the connection. Prioritize human-reviewed Hindi references and video frames explicitly paired with pan appearances. Physical camera access, user success cooking a dish, and repeated cold/warm performance under controlled memory pressure remain untested.
