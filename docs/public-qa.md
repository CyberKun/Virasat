# Winter demo QA

[Open the published reader](https://virasat-winter-kitchen.aditya-2896.chatgpt.site/?view=winter). Version 4 uses a reviewed snapshot of the Hindi recording. The seven measurements and fourteen steps are bundled with the site. Timestamp links open the creator's video on YouTube. New video analysis and live photo checks require the local backend.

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

## Repeat the checks

From the repository root, use Python 3.12 in an activated virtual environment and an installed Microsoft Edge browser. Playwright is an optional QA dependency. Testing the public URL needs no model or API credentials.

```powershell
python -m pip install playwright
python qa_public.py https://virasat-winter-kitchen.aditya-2896.chatgpt.site live
```

To test a new export, use Node.js 24 and the project Python dependencies, including PyAV. Run the following from the repository root.

```powershell
python -m pip install -r requirements.txt
Set-Location web
npm ci
npm run build:sites
Set-Location ..
python -m http.server 4188 --bind 127.0.0.1 --directory web/dist-pages
```

In a second terminal with the same environment, run `python qa_public.py http://127.0.0.1:4188 local`. Stop the server with Ctrl+C. Screenshots stay under the ignored `private/qa/` directory. Publish only the contents of `web/dist-pages/` at the site root. GitHub synchronization and Sites deployment are separate operations.
