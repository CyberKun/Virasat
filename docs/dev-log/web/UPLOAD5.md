# Upload page · Guided experience (Session 1)

## Changed files
- `src/pages/UploadPage.tsx` (rewritten; same export, same API calls)
- `src/pages/upload5.css` (new; everything scoped under `.upload5`, using the existing tokens, with no global styles)
- `src/test/upload5.test.tsx` (new)

## What changed
- **Two clear steps.** **1 Choose a clip**, then **2 Start**. Before a file is chosen, "Choose a video" is the primary button. The start button is full width on phones and at least 16 rem wide on laptops.
  - **Layout:** at 900 px and above, the intro and tips sit on the left and the upload panel on the right. Below that, the order is intro, panel, tips.
- **Limits up front.** "MP4, WebM or MOV · up to 5 minutes · up to 200 MB".
- **Default mode: Cooking notes.** This is the `quick` mode, with the line "Notes + one action check · suggested". The explanation says one frame is checked by a local vision model against what the cook says.
- **Other modes behind a disclosure.** A native `<details>` labelled "Other options" inside the same fieldset holds **Spoken notes only** (no vision) and **Full recipe · experimental** (at most one frame, may miss steps, falls back to spoken notes when it can).
  - When an alternative is selected, the summary says so.
  - Each mode is tagged **Notes** or **Recipe**.
  - A line under the start button, linked with `aria-describedby`, says what you'll get: "cooking notes, not a complete recipe" or "a full recipe (experimental)".
- **No speed claims.** "Fastest" and "can take minutes" are removed. Processing shows elapsed time only.
- **Kept:** real upload progress in bytes, Cancel, Try again with status hints, the privacy note, the link to the finished example, and drag and drop.
- **Replacing a clip while its length is read:**
  - Each clip's length is measured from its own short-lived object URL, which is revoked afterwards. The page gives up after 8 s, and the server still enforces the limit.
  - A late result from a replaced clip is ignored, so it can't show a stale "too long" error. A valid replacement clears an earlier error.
  - Tapping the start button before the length is known waits for it, then sends only if that clip is still the chosen one and isn't too long. A double tap sends once.
- **Accessible names kept for existing tests:** "Choose a video" / "Choose a different video", the group "What should Virasat make?", three radios, a default radio name containing "Notes + one action check", "Spoken notes only", "Make the recipe", "Try again", "Cancel".

## Checks
`npm.cmd test -- src/test/upload5.test.tsx src/test/flows.test.tsx src/test/recording.test.tsx` gives **3 files, 24 tests passed**. The 7 new tests cover:
- the default mode, the disclosure and the mode header sent
- limits, privacy, the absence of speed claims, and the start button disabled before a file is chosen
- a replaced clip's late "too long" result being ignored
- a too-long error cleared by a valid replacement
- a tap before the length is known, a double tap and a replacement sending only the new clip once
- a too-long result after the tap sending nothing
- byte progress, Cancel (the request is aborted) and starting again

`tsc --noEmit` reports no errors. I didn't run a full build or open a browser, as instructed.

## Limitations and remaining issues
- **Button name:** the start button is still called "Make the recipe", because existing tests depend on that name. In the default notes mode that wording is inaccurate. The line under the button says what you'll actually get. Codex may want to rename it, for example to "Start", and update `flows.test.tsx` and `recording.test.tsx`.
- **Disclosure in tests:** jsdom doesn't hide closed `<details>` content, so the existing tests still find the hidden radios. Real browsers hide them until "Other options" is opened. That is the intended behaviour, but it hasn't been checked in a browser.
- **Layout:** the 390 px and 1366 px layouts are reasoned from the CSS, not rendered.
- **Unused global CSS:** the global `.upload*`, `.dropzone*` and `.analysis-options` rules in `styles.css` are no longer used by this page. I left them in place because I'm not allowed to change global styles, so Codex can remove them.
- **Length timeout:** if the browser never reports metadata, the page waits up to 8 s on the first tap before sending.
