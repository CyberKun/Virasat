# Family corrections editor (Sprint 4, Section B)

## Files

- `web/src/components/FamilyEditor.tsx`: the component, with named exports `FamilyEditor`, `collectEdits` and `LIMITS`.
- `web/src/components/family-editor.css`: styles scoped to `.feditor`, using the existing palette tokens and `.btn` classes. No global rules.
- `web/src/test/editor.test.tsx`: 10 tests.

No other file was touched.

## Interface

```tsx
import { FamilyEditor } from "../components/FamilyEditor";
import { initialEdits } from "../lib/family";

<FamilyEditor
  original={recipe}                        // never mutated
  initial={entry?.edits ?? initialEdits(recipe)}
  onSave={(edits) => saveEntry({ ...entry, edits, updatedAt: Date.now() })}
  onCancel={() => setEditing(false)}
/>
```

Mount it inline only while editing. It does no storage, routing or downloads.

## What it does

**Fields.** It shows the recipe title, an optional cook name (max 120 characters) and an optional family memory (max 1000), then one step at a time with Previous and Next. For each step you can edit the instruction and the "What to watch for" cue (max 2000 each). An answer field appears when the step has a `question`, labelled with that question, or when an earlier answer exists.

**Original material stays read-only.**
- Each step shows its original evidence: a Spoken or Seen badge (the existing `SourceBadge`), the time and the quoted text. Evidence cannot be edited.
- The draft status is shown as a label and never changed.
- An edited field gets a "Family edit" mark, a saffron left border, an "Original wording: …" line and a "Restore original" button. The step header and the "N steps edited" counter also show which steps changed.
- Edits are kept when moving between steps.

**What `onSave` receives.** It gets a `FamilyEdits` with:
- the trimmed title, cook and memory;
- one `StepEdit` per changed step, in step order, keyed by the original `stepId`;
- an instruction or cue only if it differs from the original after trimming, so retyping the original text is not an edit;
- an answer only if it is not blank.

Steps with no changes are left out, so there are no duplicates. A test passes the output through `parseFamilyEntry` to confirm it is accepted.

**Validation and saving.**
- The title, every instruction and every cue are required. On Save, an error list appears (`role="alert"`) with buttons that jump to each problem, switching steps if needed and focusing the field. Invalid fields get `aria-invalid`.
- `onSave` is called once per valid submit. If it throws, the editor shows "Your corrections were not saved: … They are still here, so you can try again." and keeps every edit.
- After a successful save, the button reads "Saved" and is disabled, which guards against double submits.

**Keyboard and focus.** On mount, focus goes to the editor heading. Next and Previous move focus to the new step heading. Everything is a native control, so Enter submits and Tab follows reading order. Text fields use `dir="auto"`, and Devanagari falls back to local system fonts only (Nirmala UI, Noto Sans Devanagari, Mangal).

**Layout.** It is mobile first: at 390 px the buttons wrap and long text breaks with `overflow-wrap: anywhere`, and it switches to inline buttons from 720 px.

## Checks

```powershell
cd web
npm.cmd test -- src/test/editor.test.tsx      # 1 file, 10 tests passed
npx.cmd tsc --noEmit -p tsconfig.json         # exit 0 (strict); the editor files are included
```

The tests cover:
- the draft label, the one-step view, read-only evidence and the disabled Previous button at step 1;
- edits kept across steps, with the exact diff emitted and accepted by `parseFamilyEntry`;
- no changes and blank answers giving `steps: []`;
- the Family edit label, Restore original, and retyping the original;
- Hindi title, cook, memory, answer and cue, with ids and evidence preserved and the original not mutated;
- prefilled existing edits round-tripping;
- the required-field errors list, jumping to a field on another step, and recovery;
- Cancel;
- a throwing `onSave` followed by a successful retry, with no double save after success;
- the keyboard path and `maxLength` values matching `family.ts`.

I did not run a full build or the other test files, because other sessions are working concurrently.

## Remaining risks

- **No browser check yet.** The 390 px phone layout, Devanagari rendering and focus outlines have not been checked in a real browser. jsdom has no layout, so this is a visual assumption.
- **Focus after saving.** After a successful save the editor stays mounted, showing a disabled "Saved" button until Codex unmounts it. Codex should move focus to the updated recipe.
- **Edit marking ignores whitespace.** Fields are compared after trimming, so a whitespace-only change is not an edit. Changes in letter case or Unicode form (for example NFC against NFD) do count as edits.
- **Answers need a question.** An answer field appears only for steps with a `question`, or with an answer already saved. Family notes on other steps are not offered, because `family.ts` has no separate note field.
- **Limits are duplicated.** The length limits are copied from `family.ts` into `LIMITS`. If `family.ts` changes, update both.
