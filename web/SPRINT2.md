# Virasat web · Sprint 2 report (Section A)

Scope: `web/` only. `web/public/laura-pasta-75.webm` was not touched. I made no git writes, started no servers, used no browser automation, made no network calls and added no dependencies.

## What changed

### Landing page: the real recording comes first
- **Hero.** The order is the headline, then the **recorded moment**, then a short key and **Upload your video**. That order holds on a 390 px phone. At 1366 px the headline and key sit on the left and the moment on the right.
- **The recorded moment** (`RecordedMoment.tsx`). It is the real pasta clip, paused at the matched cue, 68.43 s.
  - On the frame: a **Seen · AI observation** chip reading “stirring · frame at 1:08”.
  - Over the frame: a large **Play the moment, from 1:08** button. It plays the original clip inline and then shows the native controls.
  - Underneath: the spoken quote **“Combine them.”**, the line “Real recording · homemade pasta, not halwa”, the full CC BY 3.0 credit, and a link to step through all 4 notes.
  - All text is read from `contracts/pasta.json`; none is copied by hand.
- **One visual grammar for evidence** (`SourceBadge`). **Spoken** is a solid terracotta badge for the cook’s words from the transcript. **Seen** is a dashed forest-green outline for a model’s reading of a frame. The hero key teaches the two, and the same badges appear in the hero, the evidence panels and the clip timeline.
- **Halwa section.** The illustrated wet/ready interaction (`SugarDemo`) moves to the second section, under “Know *when*, not just what”, with **Try the halwa sample** as its only button. Arrow keys now work on its Too wet / Ready radio group.
- **Less on the page.** The said/seen essay, the rescue band and the repeated closing buttons are gone. One short section remains, “Made for a phone by the stove”, with one-line items for cook along, pan check with rescue, and “ask what wasn’t said”.
- **Header.** Navigation is **Real clip · Halwa · Upload**, with Upload shown as a terracotta pill so it is easy to find on every page. Sizes are tightened under 420 px so the header fits a 390 px phone.

### `/recording` and every clip-backed recipe
- **Changing steps moves the player.** Back, Next, the step dots, swipe and arrow keys all move the player to the new step’s first evidence time. A paused player stays paused; navigation never calls `play()`. A polite live region announces “Video moved to 0:20 for step 1.” The initial cue stays at **68.43 s** on metadata load.
- **Clip timeline** (“Moments in this clip”). Every cited spoken line and frame, in time order, labelled Spoken or Seen and marked as “Not a full transcript”. Choosing a moment opens its step and plays from that exact time, including the second quote of step 3 at 0:45. This is the transcript-style access; the clip has no caption track.
- **Evidence panel.**
  - It opens by default for clips.
  - Each item says where it came from: “The cook’s words, transcribed”, or “AI observation of a frame”. Sample items say “hand-written”.
  - Visual evidence shows the **actual frame** at its timestamp (`FrameThumb.tsx`). The browser decodes it from the same file the player uses; nothing is generated or uploaded.
  - **Play from m:ss** seeks and plays.
- **Layout.** At 1024 px and above, the video and timeline sit in the left column, the steps in the right. On phones the order is video, step, check or replay, then timeline; the DOM order matches.
- **Draft notice.** Notes now open with **“Cooking notes, not a complete recipe.”** before the architect’s existing draft text. That text is unchanged, and so are the “Recorded example · processed in advance” tag and the “Replay this instruction” box.
- **Cook along.** Arrow keys and Escape (unchanged), plus a horizontal **swipe** on the step for touch and pen. The swipe ignores mouse input and drags that start on buttons, links or inputs. The hint adapts: arrow-key text on fine pointers, swipe text on touch. The timeline is hidden in cook along.

### Stale notes fixed
- Notes are scoped by an explicit `notesKey`: `demo:halwa`, `recording:laura-pasta-75`, or `upload:<id>`. Before, the key was the blob URL or the title, which can repeat between clips.
- `QuestionNote` and `Checkpoint` are keyed by clip and step, so neither carries text or a result over to another clip.
- Each upload gets a unique `id`. `/recipe` remounts per upload, so a new clip never inherits the old step index. Starting a new upload deletes the previous upload’s notes from `sessionStorage`.
- `useObjectUrl` never returns a URL that belongs to a previous file, so the player can’t receive a revoked URL. `/recipe` waits one frame for the new URL.

### Upload: notes versus a complete recipe
- The three modes are kept and still sent as `X-Virasat-Mode`, with `quick` as the default. They are now cards under the heading **“What should Virasat make?”**.
- A one-line explainer: **Notes** keep the cook’s words with timestamps; a **recipe** adds steps, “move on when” cues and a pan photo check.
- Each card is tagged **Notes** or **Recipe** and has a short description that follows `core.analyze`:
  - **Spoken notes only:** transcript only, nothing read from the picture.
  - **Notes + one action check:** one frame checked by the local vision model.
  - **Full recipe · experimental:** can take minutes and falls back to spoken notes when it can.
- The secondary link now goes to the finished example (`/recording`).

### Accessibility and comfort
- Base text is now 18 px and fine print 15 px.
- Tap targets stay at 44 px or more; the hero play button is 60 px.
- Focus is moved to the new step heading on every step change, and focus rings are visible on the dark hero card.
- Smooth scrolling is skipped when the user prefers reduced motion (the existing CSS rule plus a check in `play()`).
- Grids and flex children get `min-width: 0`, long text wraps, and `body` has `overflow-x: clip` as a safety net against sideways scrolling.

## Files
- **New:** `src/lib/recording.tsx` (clip data, constants, the shared `RecordingCredit`), `src/components/RecordedMoment.tsx`, `src/components/FrameThumb.tsx`, `SPRINT2.md`.
- **Changed:**
  - `src/pages/Landing.tsx`, `src/pages/RecordingPage.tsx` (same behaviour, now uses the shared credit), `src/pages/RecipePage.tsx`, `src/pages/DemoPage.tsx`, `src/pages/UploadPage.tsx`
  - `src/components/RecipeView.tsx`, `src/components/Evidence.tsx`, `src/components/Chrome.tsx`, `src/components/SugarDemo.tsx` (h3 heading and arrow keys; the architect’s copy is kept)
  - `src/lib/session.tsx`, `src/styles.css`
  - Tests: `src/test/flows.test.tsx`, `src/test/recording.test.tsx` (the architect’s test is kept unchanged as its first case).
- **Removed CSS:** rules for the deleted landing sections (said/seen, rescue band, closing, step numeral, old recipe grid). The old responsive block is replaced by a new one at the end of `styles.css`. A copy of the stylesheet as it was before my edits is in the git-ignored `web/.tools/styles.before-sprint2.css`.

## Tests
Commands, run in `web/`:
- `npm.cmd test`: **3 files, 28 tests passed**. There were 21 before this sprint.
- `npm.cmd run typecheck`: no errors.
- `npm.cmd run build`: succeeds. JS 271 kB (85 kB gzip), CSS 29 kB.

New tests, all with mocked HTTP or none:
- Back, Next and the step dots seek the paused player to 38.02, 20.58 and 30.88 s. Focus moves to the step heading. `play()` is never called.
- The clip timeline lists all 6 cited moments in time order. Choosing “each.” opens step 3 at 45.56 s.
- **Play from 1:08** plays from 68.43 s. Spoken and AI-observation labels are both present.
- Cook along: ArrowLeft steps back. Touch swipes left and right step forward and back and move the player. Short drags are ignored.
- Notes are scoped per clip, so the same step id doesn’t leak between keys. A second upload starts at step 1 with empty notes and removes the first upload’s note from `sessionStorage`.
- The upload modes form a labelled group of 3 radios with quick as the default. Choosing spoken notes sends `X-Virasat-Mode: speech` and shows “Cooking notes, not a complete recipe”.
- The landing test now also checks the play button, the quote, the AI-observation label, “not halwa”, and the header Upload link.

## Visual assumptions not verified (no live server or browser this sprint)
- The 390 × 844 and 1366 × 768 layouts and the absence of sideways scrolling are reasoned from the CSS. I didn’t render them this sprint.
- **First screen on a phone:** headline, recorded frame, play button, quote and credit should fit, with the key and Upload just below. **On a laptop:** the whole recorded card should fit at 768 px tall, thanks to a short-screen rule.
- The hero shows the frame at 68.43 s only once the browser has loaded metadata and done the seek (`preload="metadata"`). Until then the stage is a dark 16:9 box with the chip and play button on top.
- `FrameThumb` decodes the frame in a detached `<video>` and a canvas. If a browser refuses, a beige placeholder labelled “Frame · 1:08” stays and the text evidence still stands. The bundled webm codec decoding was not re-checked.
- I don’t know the clip’s aspect ratio. The players use `object-fit: contain` on a 16:9 stage, so the frame is never cropped but may be letterboxed.
- The header fit at 390 px and 360 px is estimated from text widths.

## Remaining risks
- Seeking an unloaded remote player relies on the browser applying `currentTime` once metadata arrives. That is standard behaviour, and `onLoadedMetadata` also re-applies the target.
- The timeline covers only cited lines, not the full transcript, and says so. Real captions would need the server to expose segments, which would be a new API field.
- `FrameThumb` makes a second request to the clip, a ranged read near the cited time. For uploads it reads from the local object URL.
- The sample check buttons still exist only on halwa step `s2`. That is unchanged.

## For Codex to integrate
- No API or contract changes. The client still reads `contracts/pasta.json` at build time and uses `/laura-pasta-75.webm` from `web/public/`.
- Static hosting still needs an SPA fallback for `/recording`, `/demo`, `/upload` and `/recipe`, and range requests for the webm so seeking works.
- If the media pipeline later exposes full transcript segments, the clip timeline (`RecipeView.tsx`, `moments`) is the place to show them, labelled as a transcript.
