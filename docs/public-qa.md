# Static frontend checks

The static build offers an interactive walkthrough, setup instructions and a cookbook for entries saved in that browser on that origin. The walkthrough uses the licensed excerpt and its previously extracted evidence. It has no inference service.

From `web` with Node.js 24 and dependencies installed, run `npm run build:sites` for root hosting or `npm run build:pages` for the `/Virasat/` base. Both replace `dist-pages`. Serve the output at the matching base. For the root build run `python -m http.server 4188 --bind 127.0.0.1 --directory dist-pages`.

From the repository root with Python Playwright and Edge installed, run `python qa_public.py http://127.0.0.1:4188 local`. Include the subpath when checking a subpath build. Screenshots go to `private/qa/local`. Use a new output name to retain previous runs.

The check uses disposable browser profiles at 320, 390 and 1366 pixels. It verifies navigation, setup links, notices, retired bookmarks, empty states and legacy saved text. It checks that media loads only after opening the walkthrough, tests caption loading and playback at cited times, and saves and reopens a personal answer. Use [the local walkthrough](demo-runbook.md) to verify actual uploads.

<details>
<summary>Historical QA for the retired design</summary>

## Results

The same Playwright script passed against the local export and public HTTPS deployment in headless Microsoft Edge.

| Viewport | Input | Local | HTTPS |
| --- | --- | --- | --- |
| 320 × 680 | Emulated touch | Pass | Pass |
| 390 × 844 | Emulated touch | Pass | Pass |
| 1366 × 768 | Mouse and keyboard | Pass | Pass |

The script checks seven screens per viewport for horizontal overflow, uncaught page errors and HTTP error responses. It switches the landing illustration, checks the step 6 timestamp and seven labels, advances in cook-along mode, adds a step 8 note and reopens the saved copy after a reload. It also exercises both scripted pan outcomes and seeks the licensed pasta recording.

The updated mobile layout keeps the counter on one line and makes room for the instruction. On short screens, scroll for the full step. The Vault explains browser storage. Opening a saved winter recipe no longer downloads the pasta clip. Clearing site data removes saved copies. Copies remain on the browser and site where they were saved.

These checks cover Chromium on Windows. Physical phones, Safari, Firefox and playback on the external YouTube page remain untested. Each run uses disposable browser contexts.

## Version 4 checks

The browser script also opens the credits file and checks that the vault warns about shared browser profiles. These checks passed locally and over HTTPS at all three sizes. All 15 deployed assets matched the local export byte for byte. Cloudflare added a challenge script to the HTML response. The static site displays reviewed results. New extraction and evidence checks run in the local Python service.

The local suite passed 95 frontend tests. Python discovery ran 318 tests with 317 passes and one environment-specific skip. The skipped case passed separately with `python -S -m unittest agents.tests.test_rescue.WithoutPillow`. Real Whisper Tiny checks included the licensed pasta clip, synthetic speech and a tone. The Hindi check replayed saved observations and retained 14 steps, seven measurements and ten questions. These checks do not measure model accuracy.

</details>
