# Static frontend checks

The [public walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) lets you replay a licensed recording, add a note and find it again in **My cookbook**. Use the same site and browser profile to reopen it. [Run the app locally](../README.md#running-the-real-pipeline-locally) to analyze a new video or photo.

## Winter Kitchen version 8

[Public site](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/) · [Walkthrough](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=walkthrough) · [Deployed revision](https://github.com/CyberKun/Virasat/commit/b745117c258ac9d22b4ece696f082c17633e7f48)

On 20 December 2026, the published build passed all 27 checkpoints locally and again over public HTTPS. All 16 deployed assets checked separately matched the build byte for byte. The host added a script to the HTML.

| Edge viewport | Input | Local build | Public version 8 |
| --- | --- | --- | --- |
| 1366 × 768 | Keyboard and mouse | 9/9 | 9/9 |
| 390 × 844 | Emulated touch | 9/9 | 9/9 |
| 320 × 680 | Emulated touch | 9/9 | 9/9 |

The checks covered Home, setup, the empty cookbook, two legacy saved recipes, action replay, note entry, reopening and search. Version 7 missed a match for “cups” in the saved family answer. Version 8 found it at all three sizes. These tests used Edge on Windows. Physical phones, Safari and Firefox were outside this run.

![Search finds the saved family answer on Winter Kitchen](screenshots/cookbook-search.png)

## Repeat the checks

From the repository root with Python Playwright and Edge installed, run `python qa_public.py https://virasat-winter-kitchen.aditya-2896.chatgpt.site/ kitchen-live` to check the public deployment.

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
