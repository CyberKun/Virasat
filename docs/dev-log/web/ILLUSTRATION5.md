# Offline illustrated walkthrough (Sprint 5, Section C)

## Import names

```ts
import { illustratedRecipe, illustratedCheck } from "../lib/illustration";
// also exported:
import { SAMPLE_CHECKS, parseIllustratedRecipe, parseIllustratedCheck } from "../lib/illustration";
```

- `illustratedRecipe(signal?: AbortSignal): Promise<Recipe>` is the offline replacement for `getDemo()`.
- `illustratedCheck(kind: SampleCheck, signal?: AbortSignal): Promise<CheckResult>` is the offline replacement for `getSampleCheck(kind)`. `kind` is one of `"wet" | "ready" | "dry" | "blur"`.
- `SAMPLE_CHECKS` lists those four kinds. `parseIllustratedRecipe` and `parseIllustratedCheck` are the strict validators, exported for tests.

## Behaviour

- **Data source:** the module imports `contracts/demo.json` and `contracts/checks.json` locally, the same way `lib/recording.tsx` imports `contracts/pasta.json`. It makes no `fetch`, no `XMLHttpRequest` and no model call. I did not create or change any example data.
- **Snapshot:** the JSON is cloned and deep-frozen when the module loads. Each call validates a fresh clone, so callers can change the result freely, and later changes to the imported module objects cannot leak in.
- **Validation runs in two layers:**
  1. A strict key check. Each object must be a plain object whose own, enumerable string keys are all on an allow-list. Anything else is **rejected, not stripped**: unknown keys, keys inherited through a prototype (including a polluted `Object.prototype`), symbol keys, non-enumerable keys, and extra properties on arrays.
  2. The existing `parseRecipe` and `parseCheck` from `lib/api.ts`. Their rules are unchanged.
- **Allowed keys:**
  - recipe: `title, sample, steps, draft`
  - step: `id, instruction, cue, evidence, question`
  - evidence: `source, at, text`
  - check: `decision, reason, action`
  - check table: the four kinds
- **Sample label:** `illustratedRecipe` requires and returns `sample: true`, so the walkthrough always stays labelled as an illustrated example.
- **Errors:** invalid data, or a kind that is not one of the four (such as `"toString"` or `"__proto__"`), throws `ApiError` with status `0`, because no server was involved. `messageOf()` gives readable text for these.
- **Abort:** a signal that is already aborted, or one aborted before the result is delivered, rejects with `DOMException("…", "AbortError")`. `isAbort()` recognises it.
- **Asynchronous like the HTTP version:** results always resolve after at least one microtask.

## Tests

`npm.cmd test -- src/test/illustration.test.ts` (from `web/`): **13 tests, passed.** A project typecheck (`tsc --noEmit`) reports no errors in these files.

What the tests cover:
- all four example checks match `checks.json` (continue, proceed, correct, uncertain)
- the recipe content and the `sample: true` label
- mutation isolation for both functions
- unknown keys at the recipe, step, evidence and check levels
- inherited, symbol, non-enumerable and array-extra properties
- a polluted `Object.prototype` causing rejection rather than being read
- `sample: false` rejected
- the existing validators still applied: empty evidence, a bad source, a bad decision, non-objects
- prototype-name kinds rejected
- an already-aborted signal, an abort before delivery, and a signal that is never aborted

`fetch` and `XMLHttpRequest` are stubbed to fail in every test, and each test asserts that neither was called.

## Changed files

- `web/src/lib/illustration.ts` (new)
- `web/src/test/illustration.test.ts` (new)
- `web/ILLUSTRATION5.md` (new)

`lib/api.ts`, real uploads, live photo checks, pages and the server are untouched.

## Limitations and remaining issues

- **Not wired in.** Codex needs to replace `getDemo` and `getSampleCheck` calls on the walkthrough pages.
- **Bundle size.** The JSON is bundled into the client, so edits to `contracts/demo.json` or `checks.json` need a rebuild to appear.
- **Fails closed on new keys.** If someone adds a key to the contracts, for example a future `draft`-like field on steps, these functions reject until the allow-list is updated. This is intentional.
- **Pollution check covers only this module.** A polluted `Object.prototype` breaks the walkthrough rather than hiding it, and nothing outside this module is protected.
- **`SampleCheck` must stay in sync.** If the type in `lib/api.ts` gains a fifth kind, `SAMPLE_CHECKS` and `checks.json` need it too. A test compares `SAMPLE_CHECKS` with the keys in `checks.json`.
