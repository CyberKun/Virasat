# Virasat web: Section A handoff

React 19 + TypeScript + Vite 8, mobile first. Everything lives in `web/`. Nothing outside `web/` was modified.

## Budget and privacy
- Zero cost. No cloud calls, deployment, paid APIs or paid assets. Fonts are the free, self-hosted `@fontsource` packages, bundled at build time, so there are no CDN requests.
- The browser talks only to `/api/*` on the Vite dev server, which proxies to `http://127.0.0.1:8765` (loopback `server.py`). Videos and photos go nowhere else.
- All tests use mocked `fetch` and `XMLHttpRequest`. They make no network calls.

## Implemented functionality
| Route | What it does |
|---|---|
| `/` | Landing page. The first screen has the headline "Every family has a recipe that was never written down.", the **Try the sample** and **Upload your video** buttons, and the interactive "When do I add the sugar?" card. The card shows the original Hinglish cue "Jab aisa ho jaaye tab cheeni daalna." with our labelled translation. It also has an original SVG pan, labelled "Illustration", with a **Too wet / Ready** toggle and a range slider that draws the spatula through. When too wet, milk floods back into the trail. When ready, the strip of pan stays clear. Lower sections cover said versus seen, cook along, the pan check, missing quantities and rescue. |
| `/demo` | Fetches `GET /api/demo` and opens directly at step `s2` with the checkpoint and evidence drawer visible. A banner says "Illustrative sample · hand-written, not from a real recording". The three buttons **Example: too wet / ready / steamy photo** call `GET /api/demo/{wet,ready,blur}`. A note above them says they are fixed example answers and that no photo is checked, and each result carries an "Example answer" tag. Other sample steps link back to step 2 rather than showing answers that don't apply to them. |
| `/upload` | File picker plus drag and drop. Before sending, it checks the type (mp4, webm, quicktime), size (200 MiB or less, not empty) and duration (300 s or less, read from local metadata). It previews the video from a local object URL. During upload it shows real bytes sent, taken from XHR upload events. While the server works it shows elapsed time only and says plainly that no estimate is available. Cancel aborts the request. Errors show the server's `{error}` text plus a hint for statuses 0, 409, 413, 415, 422 and 503, with **Try again** and **Try the sample instead**. |
| `/recipe` | The recipe returned by `POST /api/analyze`, held only in memory for this tab. The local video plays from an object URL. Each evidence item has a **Play from m:ss** button that seeks and plays. The pan check offers **Take a photo** (camera capture) or **Choose a photo**. The photo is resized to a JPEG of at most 1280 px, sent as raw base64 to `POST /api/check` with the full step object, and the reply is shown. If nothing was uploaded in this tab, the page explains why and links to upload and the sample. |

The recipe view, shared by `/demo` and `/recipe`:
- Shows one step at a time, with step dots, **Back / Next** (a sticky bar on phones), and focus moved to the new step heading.
- Each step shows the instruction and a "Move on when" cue.
- The evidence drawer separates **What the cook said** (speech) from **What the camera showed** (visual).
- An optional `question` appears under "Not said in the video" with a labelled textarea. Notes are kept in `sessionStorage` for this tab only, and the page says so.
- **Cook along** mode uses larger type and buttons, ← → keys on desktop, and the Screen Wake Lock API where supported. It reports honestly whether the screen will stay on.
- **Checkpoint and Cooking Rescue.** The four decisions map to: `proceed` → "Ready for the next step" with **Go to next step**; `continue` → "Not yet. Keep going."; `correct` → "Cooking rescue / Something needs fixing" with "Do this now"; `uncertain` → "Can't tell from this photo" with **Retake the photo**. Every result except proceed also offers **Watch how the cook did it** when a video exists. Every result shows the server's own `reason` and `action`. The app never invents result text. A note says the check can't confirm food is cooked through or safe.
- Responses are shape-checked on the client (`parseRecipe`, `parseCheck`). A malformed reply shows an error instead of a broken page.

## API use (exactly as [the original brief](../docs/dev-log/WORK.md))
- `GET /api/demo` and `GET /api/demo/{wet|ready|blur}`.
- `POST /api/analyze`: the raw `File` body, with `Content-Type` set to the file's type, `X-Virasat: 1`, and `xhr.timeout = 0`.
- `POST /api/check`: `application/json` `{step, jpeg}` with `X-Virasat: 1`. The 8 MiB limit is checked before sending.
- No other endpoints. `/api/health` exists on the server but is unused.
- The Vite proxy for `/api` sets `timeout: 0` and `proxyTimeout: 0`, in both `dev` and `preview`.

## Files created
```
web/
  package.json, package-lock.json, tsconfig.json, vite.config.ts, index.html, .gitignore, HANDOFF.md
  public/favicon.svg
  src/main.tsx, App.tsx, styles.css
  src/lib/api.ts            API client, types, response validation, XHR upload
  src/lib/media.ts          file and duration checks, photo → JPEG base64, formatting
  src/lib/router.tsx        small history router (4 routes)
  src/lib/session.tsx       in-memory upload state, useObjectUrl (creates and revokes)
  src/components/           Chrome, SugarDemo, RecipeView, Checkpoint, Evidence, QuestionNote
  src/illustrations/        PanIllustration.tsx (wet/ready + trail), Spot.tsx (spoon, phone, recording, icons)
  src/pages/                Landing, DemoPage, UploadPage, RecipePage
  src/test/                 setup.ts, helpers.ts, api.test.ts, flows.test.tsx
```
`web/.tools/` is git-ignored. It holds a local screenshot script (`shots.mjs`), its `playwright-core` install, and the screenshots. It is not part of the app and can be deleted.

## Dependencies (all free, installed locally, lockfile committed)
- Runtime: `react`, `react-dom` 19.3; `@fontsource-variable/fraunces` (headings) and `@fontsource-variable/source-sans-3` (body).
- Dev: `typescript` 7.1, `vite` 8.4, `@vitejs/plugin-react` 6.3, `vitest` 5.1, `jsdom`, `@testing-library/react`, `user-event`, `jest-dom`, `@types/react(-dom)`.
- No router, state, UI or CSS framework.

## Commands (run in `web/`)
```
npm install          # or: npm ci
npm run dev          # http://127.0.0.1:5173, proxies /api to 127.0.0.1:8765
npm test             # vitest run (jsdom, mocked HTTP)
npm run typecheck
npm run build        # tsc -b && vite build → web/dist
npm run preview      # serves dist with the same proxy
```
The backend runs separately from the repo root: `.\.venv\Scripts\python.exe server.py`.

## Test and build results (this machine: Windows, Node 24.14.1)
- `npm run typecheck`: passes with no errors.
- `npm test`: 2 files, **19 tests passed**. They cover:
  - Parsing the real `contracts/demo.json` and `checks.json`, and rejecting empty evidence, unknown sources and unknown decisions.
  - The documented routes, `X-Virasat` and the exact `/api/check` body.
  - The raw upload body, headers and zero timeout.
  - Server error text and the unreachable server.
  - The landing headline, toggle and CTA, which goes to `/demo` at step 2.
  - The sample wet, blur and ready examples, the "Example answer" tags, **Go to next step**, the session note, and back and jump navigation.
  - Demo load failure and retry, and cook along with arrow keys.
  - Upload: unsupported file rejected; 503 then 409 errors with hints and retry; success → `/recipe` with the video, evidence seeking, and a real photo check showing the rescue result.
  - The empty `/recipe` page.
- `npm run build`: passes. JS bundle 264 kB (82 kB gzip), CSS 22 kB, plus self-hosted font files.
- Manual check against the **real** `server.py` through the Vite proxy, in Edge via `playwright-core`, at 1440×900 and 390×844:
  - Landing, sample, every example answer, step 3 note, cook along and upload all render with no console errors.
  - On phones, the sugar question, the Hinglish cue and the Too wet / Ready toggle all fit in the first screen.
  - Uploading a dummy `.mp4` correctly shows the server's real 503 "Processing unavailable…" message with the setup hint. Local models were not set up here, and the app shows no fake success.

## Known limitations
- The real upload-to-recipe path and the real `/api/check` path were verified only with mocked responses, because the local media and model pipeline wasn't available in this environment.
- The server works synchronously and reports no progress, so the UI shows upload bytes followed by elapsed time only. Cancelling stops the browser from waiting, but `server.py` may finish the clip it started. The UI says this.
- Some browsers can't read a duration for certain WebM or MOV files. The client check is then skipped and the server enforces the 300 s limit.
- Photo conversion needs the browser to decode the image. Some HEIC photos may fail in non-Safari browsers, and the UI shows an error for them.
- The uploaded recipe and notes don't survive a reload. This is by design: no storage and no accounts.
- Sample photo answers are shown only on step `s2`, because `checks.json` describes that step's cue. The id `s2` is a constant in `RecipeView.tsx` (`SAMPLE_CHECK_STEP`).
- The landing page's "Said · 0:18 / Seen · 0:22" text is fixed copy that mirrors `demo.json`. It is labelled as coming from the illustrative sample.

## Integration requirements
- `server.py` must listen on `127.0.0.1:8765` and keep the contracts in the original brief. Error bodies should stay `{error: string}`, because the UI shows that text directly.
- For a production or static build, serve `web/dist` with an SPA fallback to `index.html` for `/demo`, `/upload` and `/recipe`. Proxy `/api` to the API with no short timeout. `server.py` itself does not serve static files.
- If `analyze` ever returns `sample: true`, the UI labels the result as a sample.

## Replacing the illustrations
`PanIllustration` (props `state: "wet" | "ready"` and `progress: 0–100`) and the spot art in `Spot.tsx` are self-contained. Replace them with authentic, consented cooking stills or video loops without changing the callers. Keep the "Illustration" tag or relabel it honestly, for example "Photo from …".

## Recommended improvements
- Replace the drawings with real, consented footage of the wet and ready stages.
- If the API adds a status route, use it for real processing stages instead of elapsed time.
- Add a Hindi interface toggle, keeping the cook's quotes untranslated.
- Add Playwright end-to-end tests in CI against a stubbed `server.py`.
- Offer an export of a finished recipe with its notes as a printable family recipe card.
