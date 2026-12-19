# Recipe reader focus (Sprint 5, Section B)

## Changed files

- `web/src/components/RecipeView.tsx` (edited). Props, exports, existing CSS classes and focus behaviour are unchanged. It adds the `reader5` class on the root and exports `MOMENTS_SHOWN` (8).
- `web/src/components/reader5.css` (new). Every rule is scoped under `.reader5`. Cook-along sizes are left to `styles.css` (`:not(.recipe--cook)`).
- `web/src/test/reader5.test.tsx` (new, 6 tests).

No shared styles or existing tests were edited.

## What changed for the reader

- **Instruction first, cue second.** The step instruction is now larger than the recipe title (title `clamp(1.6rem, 4.6vw, 2.3rem)`, instruction `clamp(1.9rem, 6.4vw, 2.7rem)`, capped at 22ch). The cue follows directly: a serif line at 1.2 to 1.4rem with a forest left rule. Its label is now one of three:
  - "Move on when" for full recipes;
  - "What to check" for cooking notes;
  - "Family cue" when family edited it, drawn in saffron.
- **Spoken, seen and family are told apart.** Under the cue, chips show what the step rests on:
  - "What the cook said", in terracotta;
  - "What the model saw", in forest with a dashed border;
  - "What family changed", in saffron, shown only when an instruction, cue or answer was edited.

  The evidence drawer keeps its existing Spoken and Seen badges and origin lines.
- **The cook's original wording sits inline.** When family edited the instruction or cue, the cook's original text appears right under it as "The cook’s draft: …" or "The cook’s draft cue: …". It used to sit in the side column, which is far below the step on a 390px phone. The side column now says briefly that pan checks are off for edited steps, and offers "Replay this instruction" when there is a video.
- **Less repetition.**
  - The draft note is now "Cooking notes, not a complete recipe. {status sentence} Steps or amounts may be missing."
  - The side column's check-the-recording text is one sentence, and the no-video version no longer repeats the "only the text was saved" line.
- **Long moment lists collapse.** If a clip cites more than 8 moments, the list starts hidden behind a native button, "Show all N moments" / "Hide the moments list", with `aria-expanded` and `aria-controls`. The 6-moment recording still shows its full list, so existing behaviour and tests hold.
- **Mixed text.** Instruction and cue text use `dir="auto"`, and Devanagari falls back to local system fonts only.

**Kept unchanged:** the four recording notes, playback and seek, the visible credit, tab notes, family answers and edits, the sample's s2 checkpoint, "Go to step 2", cook-along with keyboard and swipe, the initial matched step 4 with its evidence open, and focus moving to each new step heading.

## Checks

```powershell
cd web
npm.cmd test -- src/test/reader5.test.tsx src/test/recording.test.tsx src/test/family-flow.test.tsx src/test/flows.test.tsx src/test/editor.test.tsx
#   Test Files 5 passed (5)   Tests 36 passed (36)
npx.cmd tsc --noEmit -p tsconfig.json     # exit 0, no errors
```

`reader5.test.tsx` covers:
- `/recording` opening on step 4 with its evidence open, the said and seen chips, no family chip, the cue directly after the instruction, the player and the credit;
- keyboard navigation with step dots, Back and Next, with focus on the new instruction;
- a saved upload with no video: no player or timeline, plain "At m:ss" times, no play buttons;
- unedited and corrected steps: no family marks on unedited steps; a family cue with Hindi text, the cook's draft cue and the original evidence on a corrected step; an answer-only step marked as a family change without "Edited by family";
- the collapsible moments list by keyboard, including choosing a moment;
- the halwa sample checkpoint.

I did not run a full build, because other sessions are working at the same time.

## Limitations and remaining issues

- **No browser check.** The 390px and 1366px layouts, Devanagari rendering and contrast of the new chips have not been checked in a real browser; jsdom has no layout. Codex should check them.
- **The generic draft cue still gets emphasis.** For speech-only notes, the backend's cue ("Replay the cook’s words to confirm this instruction.") is data, so it is still shown prominently under the "What to check" label. Rewording it belongs to the agents side.
- **The moments threshold is a guess.** 8 was not tuned on real clips. A collapsed list also hides rows from screen readers until it is expanded, which is intended.
- **One fixed list id.** The timeline list uses `id="timeline-list"`, like the existing fixed `timeline-title`, so two RecipeViews on one page would clash. No current page does this.
