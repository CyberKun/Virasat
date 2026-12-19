# Family recipe vault (Sprint 4 · Session 1)

## Files
- `src/lib/vault.ts`: storage module.
- `src/pages/VaultPage.tsx`: the `/vault` page, which imports `./vault.css`.
- `src/pages/vault.css`: styles, all scoped under `.vault` and using the existing cookbook tokens. No global CSS was changed.
- `src/test/vault.test.tsx`: tests.

No other file was touched: `App.tsx`, navigation, `family.ts`, `api.ts` and the existing pages are unchanged.

## Interface (`src/lib/vault.ts`)
| Export | Behaviour |
|---|---|
| `listEntries(): FamilyEntry[]` | Valid entries, newest `updatedAt` first, with the id breaking ties. |
| `getEntry(id): FamilyEntry \| null` | `null` when the entry is missing or malformed, the id is invalid, or the key and id disagree. |
| `saveEntry(entry): void` | Runs `parseFamilyEntry` (whitelist) and writes `virasat:family:v1:<id>`. The same id overwrites. |
| `removeEntry(id): void` | Removes only that key. |
| `readVault(): { entries, unreadable }` | The same list plus a count of unreadable items, used by the page. |
| `VaultError` (`kind`: `blocked` · `quota` · `invalid` · `unknown`) | Thrown with a user-readable message when storage is blocked or full, or the entry is invalid. |
| `VAULT_PREFIX` | `"virasat:family:v1:"` |

- **Reads:** every value is parsed with `parseFamilyEntry`. Malformed JSON, invalid entries and entries filed under the wrong key are skipped and counted, but **never deleted**.
- **Scope:** keys outside the prefix are never read or modified.
- **What is not done:** there is no in-memory cache, no network, no media and no automatic saving.

## Page (`VaultPage`, no props)
- **Privacy note:** text is stored only in this browser, videos are never kept, and clearing site data or private browsing removes the vault.
- **Empty state:** links to `/upload` and `/recording`.
- **Each card shows:**
  - the title, linking with the existing `Link` to `/vault/{id}`
  - "From <cook>" when the cook is set
  - the saved date (`<time datetime>`)
  - the step count
  - the family memory, up to 3 lines
  - an honest label: **Recorded example** (recording), **Cooking notes · draft** (upload with `original.draft`) or **Recipe from your video**
- **Removal:** an explicit inline confirmation, with focus on **Keep it**.
  - Cancelling returns focus to the Remove button.
  - Confirming announces "Removed …" and moves focus to the page heading.
  - If removal fails, the card stays, the error shows, and the button becomes **Try removing again**.
- **Storage problems:** blocked or unreadable storage shows an alert with **Try again**. Unreadable items get a note saying they were left in place.
- **Other tabs:** the list re-reads on `storage` events from other tabs.
- **Text and layout:** Hindi titles use `dir="auto"` and a 1.35 line height for Devanagari marks. Tap targets are at least 44 px. At 390 px the cards are a single column.

## Checks
`npm.cmd test -- src/test/vault.test.tsx` gives **13 passed**. The tests cover:
- module reload with no cached state
- stripping extras such as `file` and object URLs
- one key per entry, and other keys preserved
- newest-first order, same-title recipes, and overwriting by id
- malformed, misfiled and sample entries ignored and not deleted
- invalid writes rejected
- quota and blocked storage in the module and the page
- the empty state and the privacy text
- card details, including Hindi text
- the draft label
- remove cancel and keyboard confirm on same-title entries
- removal failure and retry
- blocked-storage recovery

`tsc --noEmit` reports no errors. I didn't run a full build, as instructed.

## For Codex to integrate
- Route `/vault` to `VaultPage`. `/vault/{id}` is for Codex to render, using `getEntry` and `familyRecipe`.
- Wrap `saveEntry` calls in `try/catch` and show `VaultError.message`, which covers quota, blocked storage and invalid text.
- Add a nav link if wanted. I didn't change navigation.

## Remaining risks
- Quota and blocked storage were simulated in jsdom. Real browser behaviour, such as Safari private mode or storage partitioning, has not been checked.
- The layout at 390 px and the Devanagari line spacing are reasoned from the CSS. I didn't check them in a browser.
- `storage` events only arrive from other tabs. Changes made by other code in the same tab need a re-render, for example by remounting the page.
- localStorage space is shared with the rest of the site. Very large recipes, up to 100 steps, could reach the quota sooner. That case shows the quota message.
