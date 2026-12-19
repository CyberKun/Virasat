/**
 * Family recipe vault: saved recipes kept as text in this browser's
 * localStorage, one key per entry under "virasat:family:v1:<id>".
 *
 * - Every write and read goes through parseFamilyEntry, which whitelists text
 *   fields, so files, object URLs and extra properties are never stored.
 * - A malformed entry, or one whose key and id disagree, is skipped on read
 *   and left in place. It is never deleted automatically.
 * - Keys outside the prefix are never read, changed or removed.
 * - Storage failures (blocked storage, a full quota) throw a VaultError with
 *   a message the page can show. Nothing is saved automatically and nothing
 *   leaves the browser.
 */
import { parseFamilyEntry, type FamilyEntry } from "./family";

export const VAULT_PREFIX = "virasat:family:v1:";

export function entryId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("");
}

const ID = /^[a-zA-Z0-9_-]{1,100}$/;

export type VaultErrorKind = "blocked" | "quota" | "invalid" | "unknown";

export class VaultError extends Error {
  readonly kind: VaultErrorKind;
  constructor(kind: VaultErrorKind, message: string) {
    super(message);
    this.name = "VaultError";
    this.kind = kind;
  }
}

const MESSAGES: Record<VaultErrorKind, string> = {
  blocked:
    "This browser is not letting Virasat use local storage. Private browsing or strict privacy settings can do this.",
  quota: "This browser’s storage for Virasat is full. Remove a saved recipe or free up site data, then try again.",
  invalid: "This recipe could not be saved because some of its text is missing or too long.",
  unknown: "The browser could not read or write saved recipes.",
};

function errorKind(err: unknown): VaultErrorKind {
  const name = err instanceof Error || err instanceof DOMException ? err.name : "";
  const code = err instanceof DOMException ? err.code : 0;
  if (name === "QuotaExceededError" || name === "NS_ERROR_DOM_QUOTA_REACHED" || code === 22 || code === 1014) {
    return "quota";
  }
  if (name === "SecurityError" || name === "InvalidAccessError") return "blocked";
  return "unknown";
}

function fail(err: unknown): never {
  if (err instanceof VaultError) throw err;
  const kind = errorKind(err);
  throw new VaultError(kind, MESSAGES[kind]);
}

/** Accessing window.localStorage itself throws when storage is blocked. */
function store(): Storage {
  try {
    const s = window.localStorage;
    if (!s) throw new VaultError("blocked", MESSAGES.blocked);
    return s;
  } catch (err) {
    fail(err instanceof VaultError ? err : new DOMException("blocked", "SecurityError"));
  }
}

const keyOf = (id: string) => VAULT_PREFIX + id;

/** Parse one stored value; null if it is malformed or filed under the wrong key. */
function readValue(key: string, raw: string | null): FamilyEntry | null {
  if (raw === null) return null;
  try {
    const entry = parseFamilyEntry(JSON.parse(raw));
    return keyOf(entry.id) === key ? entry : null;
  } catch {
    return null;
  }
}

export interface VaultReport {
  /** Valid entries, newest first. */
  entries: FamilyEntry[];
  /** Stored items under the vault prefix that could not be read. They are left untouched. */
  unreadable: number;
}

/** All vault entries plus a count of unreadable ones, for the vault page. */
export function readVault(): VaultReport {
  const s = store();
  try {
    const keys: string[] = [];
    for (let i = 0; i < s.length; i++) {
      const key = s.key(i);
      if (key?.startsWith(VAULT_PREFIX)) keys.push(key);
    }
    const entries: FamilyEntry[] = [];
    let unreadable = 0;
    for (const key of keys) {
      const entry = readValue(key, s.getItem(key));
      if (entry) entries.push(entry);
      else unreadable += 1;
    }
    // Newest first; the id breaks ties so the order is stable for equal times.
    entries.sort((a, b) => b.updatedAt - a.updatedAt || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    return { entries, unreadable };
  } catch (err) {
    fail(err);
  }
}

export function listEntries(): FamilyEntry[] {
  return readVault().entries;
}

export function getEntry(id: string): FamilyEntry | null {
  if (typeof id !== "string" || !ID.test(id)) return null;
  const s = store();
  try {
    return readValue(keyOf(id), s.getItem(keyOf(id)));
  } catch (err) {
    fail(err);
  }
}

/** Validate, strip extras and store one entry. Overwrites the entry with the same id. */
export function saveEntry(entry: FamilyEntry): void {
  let clean: FamilyEntry;
  try {
    clean = parseFamilyEntry(entry);
  } catch {
    throw new VaultError("invalid", MESSAGES.invalid);
  }
  const s = store();
  try {
    s.setItem(keyOf(clean.id), JSON.stringify(clean));
  } catch (err) {
    fail(err);
  }
}

/** Remove one entry by id. Other keys are never touched. */
export function removeEntry(id: string): void {
  if (typeof id !== "string" || !ID.test(id)) return;
  const s = store();
  try {
    s.removeItem(keyOf(id));
  } catch (err) {
    fail(err);
  }
}
