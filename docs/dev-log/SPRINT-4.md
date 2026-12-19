# Virasat Sprint 4

## Shared rules

Read your section and relevant existing code. Implement now. All sessions share one checkout. Edit only the named files. Preserve the English/Hindi landing page, sample, recording credit, API and evidence. No git writes, subagents, credentials, private files, downloads, installations, cloud, deployment, paid services or model calls. Use installed dependencies and offline tests only. Codex owns integration, routing, storage wiring into existing pages, model experiments and final builds. No extra packages. Finish with a short handoff listing files, checks and remaining risks.

Web sessions read web/src/lib/family.ts and web/src/lib/api.ts. Both are read-only. Use named exports. Keep the cookbook palette, readable Devanagari, keyboard focus and 390px phone layout. No global CSS changes. In web run npm.cmd test -- src/test/YOURFILE.test.tsx. Avoid full builds during concurrent work.

## A — Session 1. Family recipe vault

Create only web/src/lib/vault.ts, web/src/pages/VaultPage.tsx, web/src/pages/vault.css, web/src/test/vault.test.tsx and web/VAULT.md.

Export synchronous listEntries(): FamilyEntry[], getEntry(id: string): FamilyEntry | null, saveEntry(entry: FamilyEntry): void, removeEntry(id: string): void from vault.ts. Use one localStorage key per entry under virasat:family:v1:. Validate and strip extras via parseFamilyEntry on write and read. Check key and id agree. Preserve other keys. List newest first. Ignore malformed entries without deleting them. Surface storage permission/quota failures to the UI. No network, media persistence, analytics or automatic saves.

Export VaultPage with no props for /vault. Provide an inviting empty state with links to /upload and /recording. Show title, cook if present, saved date, step count and honest draft or recording labels. Open via existing Link to /vault/{id}. Explain browser-local text storage, clearing site data, and no uploaded video retention. Require explicit confirmation before removing one entry. Keep keyboard access and error recovery. Cover reload, same-title recipes, removal cancellation, corruption, quota and blocked storage. Do not touch App.tsx, existing pages or navigation.

## B — Session 2. Family corrections

Create only web/src/components/FamilyEditor.tsx, web/src/components/family-editor.css, web/src/test/editor.test.tsx and web/EDITOR.md.

Export FamilyEditor with props { original: Recipe; initial: FamilyEdits; onSave: (edits: FamilyEdits) => void; onCancel: () => void }. It will be mounted inline only while editing. No storage, routing or downloads. Codex handles persistence. Show a compact editor for recipe title, optional cook name, optional family memory and one step at a time. Allow correcting instructions and stopping cues, answering original questions, seeing original evidence and restoring the original wording. Keep edits across steps. Preserve IDs and never alter evidence, draft status or original objects. Label family edits separately. Emit only differences and nonblank answers, with no duplicate edits. Match family.ts limits. Support Hindi text, required-field errors, cancel, keyboard and focus. On save call onSave once and display a recoverable error if it throws. Add tests for these flows.

## C — Session 3. Photo advice reliability

Edit only agents/rescue.py and create agents/tests/test_rescue_conflicts.py and agents/RESCUE4.md. Read agents/tests/test_rescue.py, contracts/demo.json and check_rescue.py. The live model sometimes exhausted 120 tokens without text. Do not raise limits, alter providers, change the prompt, remove fields or add retries. Codex owns live model testing.

Strengthen decide and parsing for contradictions. Investigate cases such as clear plus a description obscured by steam, no food described despite positive flags, a dry claim plus visible pooling, a negated stopping cue, conflicting problem labels, and generic descriptions that provide no evidence for a non-reduction cue. Prefer uncertain with a helpful reason when unsupported. Retain valid examples including a negated absence of milk, genuine sticking or burning, and glossy carrots. Keep public interface and exact four decisions. No recipe-specific hardcoding or assumptions about safety. Write synthetic regressions, retain existing tests unchanged, and run .\.venv\Scripts\python.exe -m unittest agents.tests.test_rescue agents.tests.test_rescue_conflicts from the root. Report remaining false-positive or false-negative risks. Do not claim live accuracy.
