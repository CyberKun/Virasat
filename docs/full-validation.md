# Local full-recipe validation

For the latest five-recording results, see [Sprint 14 validation](sprint14-validation.md).

Run the [local API and web app](../README.md#running-the-real-pipeline-locally) with the installed offline models. Use a Python environment with Playwright and Chromium available for the browser test. Supply a local recording and a JPEG taken from it. Set `--at` to the frame time in seconds. Omit `--hindi` for the default speech recognizer.

```powershell
python qa_full.py "path\clip.mp4" "path\frame.jpg" --at 42.5 --hindi
```

The test opens a fresh Chromium profile at 390 × 844, uploads the video through the local page and checks the real API responses. It fails on a sample or draft fallback, missing step evidence, missing photo answers, or a mismatch between the decision and the UI. It chooses the step nearest the supplied time, uploads the JPEG through the gallery input, saves a family copy and reloads it. It checks the original evidence for every step, the absence of a video player after reload and horizontal overflow. It does not test physical camera access.

## Local inference

With the default verified Windows Qwen installation, the app starts a short-lived offline runner on loopback. Full mode uses the detailed inference allowance of 210 seconds unless overridden with `VIRASAT_OLLAMA_DEADLINE`. Extraction and startup add time. The photo allowance defaults to 120 seconds. Set `VIRASAT_COMPACT_VISION=0` before starting the server to use the existing Ollama adapter instead.

The compact model selects source segments and checkpoints for Hindi, generates a title and reviews support in a separate pass. Hindi steps preserve the words in the transcript, including possible speech recognition errors. The review uses the same local model. A supported step still needs a cook's judgment. Questions about timing, quantities or heat alone cannot establish a visual endpoint.

## Local sample runs

The four original clips and extracted frames were kept out of version control. Times are individual browser runs on the development machine, including upload and local processing. Screen readings count repeated labels, not every quantity in the recipe.

| Clip | Generation | Steps | Screen readings | Frame time | Step checked | Photo response |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Paratha | 150.0 s | 11 | 0 | 92.53 s | 8 | 32.9 s |
| Paneer | 169.8 s | 13 | 9 | 5.54 s | 2 | 37.1 s |
| Masala chai | 114.1 s | 15 | 0 | 142.97 s | 12 | 18.8 s |
| Dal | 136.7 s | 16 | 0 | 116.15 s | 12 | 25.6 s |

All four recipes opened with live checks enabled and retained their evidence after save and reload. All four gallery checks in this first pass returned `uncertain`. The nearest speech timestamp may not align with a visible change. These runs demonstrate the workflow and persistence. They do not measure recipe accuracy or establish that the checker can reliably judge doneness.

## Photo controls after the first pass

The initial classifier sometimes reported an empty pan even when it named the contents. The compact runner now asks for the vessel, ingredient and appearance separately. The checker requires a pot or pan, a matching food description and supporting evidence for the cue before recommending that the cook move on.

These separate checks used the same source frames with manually written cues over the local `/api/check` endpoint. They isolate photo interpretation from speech recognition and step selection.

| Frame | Requested appearance | Decision | Time |
| --- | --- | --- | ---: |
| Chai | Foamy tea | proceed | 15.8 s |
| Paratha dough | Foamy tea | uncertain | 15.7 s |
| Paneer preparation | Golden oil | proceed | 15.1 s |
| Paratha dough | Smooth lentils | uncertain | 14.8 s |

The subsequent end-to-end chai retest generated 15 steps in 103.3 seconds. The original frame against the generated step 12 returned `uncertain` in 16.8 seconds. The saved evidence matched after reload. Only chai was rerun through the full browser flow after the classifier change.

The result concerns the visible cue alone. It cannot establish a safe temperature or whether the food is safe to eat.

## Winter frontend integration

Two fresh browser runs used the local Hindi recognizer, Full recipe and the gallery photo input. Paneer generated 13 steps and nine screen readings in 148.8 seconds. Masala chai generated 15 steps in 147.3 seconds. Both photo requests returned `uncertain` for the nearest generated step. Both family copies retained their original evidence after reload.

The expanded [browser test](../qa_full.py) also ran on chai. It changed the title to a bilingual one, checked the original title and measurements after reload, searched by Hindi text, selected title sorting, reopened the result, cancelled removal, then removed the test copy and checked the empty state after reload. All changes were confined to the disposable browser profile.
