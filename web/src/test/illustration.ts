/**
 * The illustrated gajar ka halwa walkthrough, served from bundled JSON.
 *
 * Same results as GET /api/demo and GET /api/demo/{kind}, but with no
 * server, no HTTP request and no model call. The example is hand-written
 * (contracts/demo.json and contracts/checks.json) and is always labelled
 * sample: true. It is not a recording, model output or a real photo check.
 *
 * Every call validates the bundled data again. Unknown keys, including
 * inherited ones, are rejected rather than stripped. Callers always get a
 * fresh copy they may change freely.
 */
import demoJson from "../../../contracts/demo.json";
import checksJson from "../../../contracts/checks.json";
import { ApiError, parseCheck, parseRecipe } from "../lib/api";
import type { CheckResult, Recipe, SampleCheck } from "../lib/api";

export const SAMPLE_CHECKS: readonly SampleCheck[] = ["wet", "ready", "dry", "blur"];

const RECIPE_KEYS = new Set(["title", "sample", "steps", "draft"]);
const STEP_KEYS = new Set(["id", "instruction", "cue", "evidence", "question"]);
const EVIDENCE_KEYS = new Set(["source", "at", "text"]);
const CHECK_KEYS = new Set(["decision", "reason", "action"]);

/** Snapshot taken at load time, so later changes to the imported module objects cannot leak in. */
const RECIPE_DATA: unknown = deepFreeze(structuredClone(demoJson));
const CHECK_DATA: unknown = deepFreeze(structuredClone(checksJson));

function deepFreeze<T>(value: T): T {
  if (typeof value === "object" && value !== null) {
    for (const child of Object.values(value)) deepFreeze(child);
    Object.freeze(value);
  }
  return value;
}

const invalid = (what: string) => new ApiError(`The bundled illustrated ${what} is not valid.`, 0);

/** Own, enumerable, string keys only, every one allowed, and nothing inherited. */
function exactObject(value: unknown, allowed: ReadonlySet<string>, what: string): Record<string, unknown> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw invalid(what);
  const proto = Object.getPrototypeOf(value);
  if (proto !== Object.prototype && proto !== null) throw invalid(what);
  if (Object.getOwnPropertySymbols(value).length > 0) throw invalid(what);
  for (const key of Object.getOwnPropertyNames(value)) {
    if (!allowed.has(key) || !Object.prototype.propertyIsEnumerable.call(value, key)) throw invalid(what);
  }
  for (const key in value) {
    // for...in also visits enumerable keys inherited from a prototype.
    if (!Object.prototype.hasOwnProperty.call(value, key)) throw invalid(what);
  }
  return value as Record<string, unknown>;
}

function exactArray(value: unknown, what: string): unknown[] {
  if (!Array.isArray(value) || Object.getPrototypeOf(value) !== Array.prototype) throw invalid(what);
  const keys = Object.getOwnPropertyNames(value).filter((k) => k !== "length");
  if (keys.length !== value.length || Object.getOwnPropertySymbols(value).length > 0) throw invalid(what);
  return value;
}

/** Strict key check, then the same parseRecipe used for server responses. Requires sample: true. */
export function parseIllustratedRecipe(data: unknown): Recipe {
  const recipe = exactObject(data, RECIPE_KEYS, "recipe");
  for (const step of exactArray(recipe.steps, "recipe")) {
    const s = exactObject(step, STEP_KEYS, "recipe step");
    for (const ev of exactArray(s.evidence, "recipe evidence")) exactObject(ev, EVIDENCE_KEYS, "recipe evidence");
  }
  const parsed = parseRecipe(data);
  if (parsed.sample !== true) throw invalid("recipe (it must be labelled as a sample)");
  return parsed;
}

/** Strict key check, then the same parseCheck used for server responses. */
export function parseIllustratedCheck(data: unknown): CheckResult {
  return parseCheck(exactObject(data, CHECK_KEYS, "check"));
}

function abortError() {
  return new DOMException("Illustrated sample cancelled", "AbortError");
}

async function settle(signal?: AbortSignal) {
  if (signal?.aborted) throw abortError();
  await Promise.resolve(); // stay asynchronous like the HTTP version
  if (signal?.aborted) throw abortError();
}

/** The illustrated walkthrough recipe. Offline replacement for getDemo(). */
export async function illustratedRecipe(signal?: AbortSignal): Promise<Recipe> {
  await settle(signal);
  return parseIllustratedRecipe(structuredClone(RECIPE_DATA));
}

/** One example pan-check answer. Offline replacement for getSampleCheck(kind). */
export async function illustratedCheck(kind: SampleCheck, signal?: AbortSignal): Promise<CheckResult> {
  await settle(signal);
  if (!SAMPLE_CHECKS.includes(kind)) throw new ApiError("There is no such example check.", 0);
  const table = exactObject(CHECK_DATA, new Set(SAMPLE_CHECKS), "check list");
  return parseIllustratedCheck(structuredClone(table[kind]));
}
