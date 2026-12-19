/**
 * Sprint 12: optional local search service for My cookbook.
 *
 * Browser storage stays the source of truth. This client may copy a consented projection of
 * saved recipes to the local Virasat server (same origin), which keeps it in a per-tab
 * OpenSearch index authorized by Cedar. It never talks to OpenSearch directly.
 *
 * Rules enforced here:
 * - Nothing is sent unless this is the local app on a loopback address (never the public
 *   demo build) AND the person has given informed consent, stored under CONSENT_KEY.
 *   Without both, the client makes zero requests.
 * - Only the fields the person chose leave the browser, taken from s11Search.projectEntry,
 *   which already excludes media, evidence, transcripts, questions and URL-like text.
 * - Turning it off clears consent first, then asks the server to delete the copy. A
 *   generation counter discards every late reply, so a slow sync cannot restore anything.
 * - Queries return matching ids only. The page still orders, labels and falls back with the
 *   browser search. Any doubt (timeout, incomplete sync, stale reply, denial) means browser search.
 */
import type { FamilyEntry } from "./family";
import { projectEntry, SEARCH_FIELDS, type SearchField } from "./s11Search";
import { publicDemo } from "./site";

export const CONSENT_KEY = "virasat:search-consent:v1";
export const CLEANUP_KEY = "virasat:search-cleanup:v1";
export const CONSENT_VERSION = 1;
export const API_PREFIX = "/api/local-search/";
/** Must equal MAX_BODY_BYTES in integrations/opensearch/s12_api.py. */
export const MAX_BODY_BYTES = 262_144;
export const MAX_DOCS = 25;
export const QUERY_TIMEOUT_MS = 1500;
export const WRITE_TIMEOUT_MS = 8000;
const MAX_PENDING = 8;
const MAX_RESTARTS = 2;
const RETRY_MS = 10_000;

export interface FieldGroup {
  key: string;
  label: string;
  fields: SearchField[];
}

/** What the person can choose to share, in plain words. */
export const FIELD_GROUPS: readonly FieldGroup[] = [
  { key: "titles", label: "Recipe titles", fields: ["title", "originalTitle"] },
  { key: "cook", label: "Cook’s name", fields: ["cook"] },
  { key: "memory", label: "Family memory", fields: ["memory"] },
  { key: "ingredients", label: "Ingredients and amounts", fields: ["ingredients"] },
  { key: "instructions", label: "Steps", fields: ["instructions"] },
  { key: "cues", label: "Cooking cues", fields: ["cues"] },
  { key: "answers", label: "Family answers", fields: ["answers"] },
];

export interface Consent {
  version: 1;
  fields: SearchField[];
  at: number;
}

// --- Where this may run -----------------------------------------------------------------------

export function isLoopbackHost(hostname: string): boolean {
  const h = hostname.toLowerCase();
  if (h === "localhost" || h === "[::1]" || h === "::1") return true;
  const m = /^127\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(h);
  return !!m && m.slice(1).every((o) => Number(o) <= 255);
}

/** False on the public demo build and on any non-loopback address. */
export function localSearchAllowed(loc: Pick<Location, "protocol" | "hostname"> = location): boolean {
  if (publicDemo) return false;
  return (loc.protocol === "http:" || loc.protocol === "https:") && isLoopbackHost(loc.hostname);
}

// --- Consent and pending cleanup (outside the virasat:family:v1: prefix) -------------------------

function safeStore(storage?: Storage): Storage | null {
  try {
    return storage ?? window.localStorage ?? null;
  } catch {
    return null;
  }
}

const FIELD_SET = new Set<string>(SEARCH_FIELDS);

export function parseConsent(raw: string | null): Consent | null {
  if (!raw) return null;
  try {
    const v = JSON.parse(raw) as unknown;
    if (!v || typeof v !== "object") return null;
    const { version, fields, at } = v as Record<string, unknown>;
    if (version !== CONSENT_VERSION || typeof at !== "number" || !Array.isArray(fields) || fields.length === 0) return null;
    if (!fields.every((f) => typeof f === "string" && FIELD_SET.has(f)) || new Set(fields).size !== fields.length) return null;
    return { version: 1, fields: SEARCH_FIELDS.filter((f) => fields.includes(f)), at };
  } catch {
    return null;
  }
}

export function readConsent(storage?: Storage): Consent | null {
  const s = safeStore(storage);
  try {
    return s ? parseConsent(s.getItem(CONSENT_KEY)) : null;
  } catch {
    return null;
  }
}

const CAP = /^[A-Za-z0-9_-]{43}$/;

export function readPendingCleanup(storage?: Storage): string[] {
  const s = safeStore(storage);
  try {
    const v = JSON.parse(s?.getItem(CLEANUP_KEY) ?? "[]") as unknown;
    return Array.isArray(v) ? v.filter((c): c is string => typeof c === "string" && CAP.test(c)).slice(0, MAX_PENDING) : [];
  } catch {
    return [];
  }
}

function writePendingCleanup(caps: string[], storage?: Storage) {
  const s = safeStore(storage);
  try {
    if (!s) return;
    const unique = [...new Set(caps)].slice(-MAX_PENDING);
    if (unique.length) s.setItem(CLEANUP_KEY, JSON.stringify(unique));
    else s.removeItem(CLEANUP_KEY);
  } catch {
    /* storage blocked: nothing more we can do; the server deletes on expiry */
  }
}

// --- What is sent ----------------------------------------------------------------------------

export type ConsentedDoc = { id: string } & Partial<Record<SearchField, string | string[]>>;

/** The consented subset of projectEntry, and nothing else. */
export function consentedDoc(entry: FamilyEntry, fields: readonly SearchField[]): ConsentedDoc {
  const p = projectEntry(entry);
  const doc: ConsentedDoc = { id: p.id };
  for (const f of SEARCH_FIELDS) if (fields.includes(f)) doc[f] = p[f];
  return doc;
}

const bytes = (value: unknown) => new TextEncoder().encode(JSON.stringify(value)).length;

// --- Client ----------------------------------------------------------------------------------

export type Phase = "off" | "starting" | "syncing" | "ready" | "fallback" | "erasing" | "cleanup";

export interface LocalSearchState {
  phase: Phase;
  /** Fields consented to, empty when off. */
  fields: SearchField[];
  /** Plain explanation for fallback or cleanup phases. */
  reason: string;
  copied: number;
  total: number;
  /** Earlier copies whose deletion is not yet confirmed. */
  pendingCleanup: number;
}

type Reply = { ok: true; status: number; body: Record<string, unknown> } | { ok: false; status: number; code: string };

export interface LocalSearchOptions {
  fetch?: typeof fetch;
  storage?: Storage;
  allowed?: boolean;
  onChange?: (state: LocalSearchState) => void;
}

const REASONS: Record<string, string> = {
  disabled: "Local search is turned off in the Virasat server on this computer. Searching in this browser.",
  no_evaluator: "The Virasat server has no Cedar policy engine, so local search stays off. Searching in this browser.",
  not_configured: "No local OpenSearch is set up for the Virasat server. Searching in this browser.",
  unavailable: "The local search service is not responding. Searching in this browser.",
  timeout: "The local search service is slow. Searching in this browser.",
  denied: "The local search service refused this request. Searching in this browser.",
  busy: "The local search service is busy. Searching in this browser.",
  incomplete: "Some recipes are too long to copy. Searching in this browser.",
  failed: "Local search could not start. Searching in this browser.",
};

export class LocalSearch {
  private readonly fetchFn: typeof fetch;
  private readonly storage?: Storage;
  private readonly allowed: boolean;
  private onChange?: (state: LocalSearchState) => void;
  private gen = 0;
  private version = 0;
  private cap: string | null = null;
  private maxBody = MAX_BODY_BYTES;
  private maxDocs = MAX_DOCS;
  private fields: SearchField[] = [];
  private entries: readonly FamilyEntry[] = [];
  private synced = new Map<string, string>();
  private tooLarge = new Set<string>();
  private restarts = 0;
  private running: Promise<void> = Promise.resolve();
  private again = false;
  private controllers = new Set<AbortController>();
  private disposed = false;
  private failedAt = 0;
  state: LocalSearchState;

  constructor(opts: LocalSearchOptions = {}) {
    this.fetchFn = opts.fetch ?? ((...args) => fetch(...args));
    this.storage = opts.storage;
    this.allowed = opts.allowed ?? localSearchAllowed();
    this.onChange = opts.onChange;
    this.state = { phase: "off", fields: [], reason: "", copied: 0, total: 0, pendingCleanup: this.allowed ? readPendingCleanup(this.storage).length : 0 };
  }

  get isAllowed() {
    return this.allowed;
  }

  subscribe(fn: (state: LocalSearchState) => void) {
    this.onChange = fn;
  }

  private set(patch: Partial<LocalSearchState>) {
    if (this.disposed) return;
    this.state = { ...this.state, ...patch, copied: this.synced.size, total: this.entries.length };
    this.onChange?.(this.state);
  }

  /** Begin if consent is already stored. Makes no request otherwise. */
  start(entries: readonly FamilyEntry[]) {
    this.entries = entries;
    if (!this.allowed) return;
    const consent = readConsent(this.storage);
    if (!consent) {
      this.set({ phase: "off", fields: [] });
      return;
    }
    void this.open(consent.fields);
  }

  /** The person agreed, with these fields. */
  enable(fields: readonly SearchField[], entries: readonly FamilyEntry[] = this.entries) {
    if (!this.allowed) return;
    const chosen = SEARCH_FIELDS.filter((f) => fields.includes(f));
    if (chosen.length === 0) return;
    const s = safeStore(this.storage);
    try {
      s?.setItem(CONSENT_KEY, JSON.stringify({ version: CONSENT_VERSION, fields: chosen, at: Date.now() }));
    } catch {
      this.set({ phase: "fallback", reason: "This browser would not save your choice. Searching in this browser." });
      return;
    }
    this.entries = entries;
    void this.open(chosen);
  }

  private async open(fields: SearchField[]) {
    const g = ++this.gen;
    this.version++;
    this.cap = null;
    this.synced.clear();
    this.tooLarge.clear();
    this.fields = fields;
    this.set({ phase: "starting", fields, reason: "" });
    // Not aborted by disable(): the server may already have made the session, so wait and delete it.
    const reply = await this.post("session", { consent: { version: CONSENT_VERSION, fields } }, null, WRITE_TIMEOUT_MS,
      false, false);
    if (g !== this.gen) {
      // Revoked or replaced while the session was being made: delete it, never use it.
      const late = reply.ok ? reply.body.capability : null;
      if (typeof late === "string" && CAP.test(late)) void this.revokeCap(late).then(() => this.refreshCleanup());
      return;
    }
    if (!reply.ok) {
      this.set({ phase: "fallback", reason: REASONS[reply.code] ?? REASONS.failed });
      return;
    }
    const { capability, maxBodyBytes, maxDocs, fields: granted } = reply.body;
    if (typeof capability !== "string" || !CAP.test(capability) || !Array.isArray(granted)
      || granted.length !== fields.length || !fields.every((f) => granted.includes(f))) {
      this.set({ phase: "fallback", reason: REASONS.failed });
      return;
    }
    this.cap = capability;
    if (typeof maxBodyBytes === "number" && maxBodyBytes > 1024) this.maxBody = Math.min(maxBodyBytes, MAX_BODY_BYTES);
    if (typeof maxDocs === "number" && maxDocs >= 1) this.maxDocs = Math.min(maxDocs, MAX_DOCS);
    this.set({ phase: "syncing" });
    this.schedule();
  }

  /** The saved recipes changed here or in another tab. */
  setEntries(entries: readonly FamilyEntry[]) {
    this.entries = entries;
    this.version++;
    if (this.cap && (this.state.phase === "ready" || this.state.phase === "syncing" || this.state.phase === "fallback")) {
      this.set({ phase: "syncing" });
      this.schedule();
    } else {
      this.set({});
    }
  }

  private schedule() {
    if (this.again) return;
    this.again = true;
    this.running = this.running.then(async () => {
      this.again = false;
      await this.flush();
    });
  }

  /** Bring the copy in line with the saved recipes. Serialized; stops on revocation. */
  private async flush() {
    const g = this.gen;
    const cap = this.cap;
    if (!cap) return;
    const want = new Map(this.entries.map((e) => [e.id, JSON.stringify(consentedDoc(e, this.fields))] as const));
    const put = [...want].filter(([id, json]) => this.synced.get(id) !== json && !this.tooLarge.has(id + json));
    const gone = [...this.synced.keys()].filter((id) => !want.has(id));
    const budget = this.maxBody - 64;
    let batch: [string, string][] = [];
    let size = 0;
    const send = async () => {
      if (!batch.length) return true;
      const docs = batch.map(([, json]) => JSON.parse(json) as ConsentedDoc);
      const sent = batch;
      batch = [];
      size = 0;
      const reply = await this.post("sync", { docs }, cap, WRITE_TIMEOUT_MS);
      if (g !== this.gen) return false;
      if (!reply.ok) return this.failed(reply);
      const indexed = new Set(Array.isArray(reply.body.indexed) ? reply.body.indexed : []);
      for (const [id, json] of sent) if (indexed.has(id)) this.synced.set(id, json);
      this.set({});
      return true;
    };
    for (const [id, json] of put) {
      const n = bytes(JSON.parse(json)) + 1;
      if (n > budget) {
        this.tooLarge.add(id + json);
        continue;
      }
      if (batch.length >= this.maxDocs || size + n > budget) if (!(await send())) return;
      batch.push([id, json]);
      size += n;
    }
    if (!(await send())) return;
    for (let i = 0; i < gone.length; i += 100) {
      const ids = gone.slice(i, i + 100);
      const reply = await this.post("remove", { ids }, cap, WRITE_TIMEOUT_MS);
      if (g !== this.gen) return;
      if (!reply.ok) {
        this.failed(reply);
        return;
      }
      for (const id of ids) this.synced.delete(id);
    }
    if (g !== this.gen) return;
    const complete = this.entries.every((e) => this.synced.get(e.id) === JSON.stringify(consentedDoc(e, this.fields)))
      && this.synced.size === this.entries.length;
    if (complete) {
      this.restarts = 0;
      this.set({ phase: "ready", reason: "" });
    } else if (this.tooLarge.size) {
      this.set({ phase: "fallback", reason: REASONS.incomplete });
    }
  }

  /** Handle a failed write or query. Returns false so callers stop. */
  private failed(reply: Extract<Reply, { ok: false }>): false {
    const code = reply.code;
    if ((code === "unknown_session" || code === "expired") && this.restarts < MAX_RESTARTS) {
      // The server restarted or the copy expired. Ask it to delete the old copy, then start over.
      this.restarts++;
      const old = this.cap;
      if (old && code === "unknown_session") void this.revokeCap(old);
      void this.open(this.fields);
      return false;
    }
    if (code === "denied" || code === "revoked" || code === "bad_request" || code === "field_not_consented") {
      // Never retry or route around a refusal. Ask for deletion and stay in this browser.
      const old = this.cap;
      this.cap = null;
      this.gen++;
      this.synced.clear();
      if (old) void this.revokeCap(old);
    }
    this.failedAt = Date.now();
    this.set({ phase: "fallback", reason: REASONS[code] ?? REASONS.unavailable });
    return false;
  }

  /**
   * Matching ids from the service, or null to use browser search. Null whenever the copy is not
   * fully in step, the reply is late or stale, or anything fails.
   */
  async query(q: string): Promise<string[] | null> {
    const cap = this.cap;
    if (cap && this.state.phase === "fallback" && Date.now() - this.failedAt > RETRY_MS) {
      // The service failed earlier; try to bring the copy up to date again, not more than every RETRY_MS.
      this.failedAt = Date.now();
      this.set({ phase: "syncing" });
      this.schedule();
    }
    if (!cap || this.state.phase !== "ready" || !q.trim() || q.length > 120) return null;
    const g = this.gen;
    const v = this.version;
    const reply = await this.post("query", { q }, cap, QUERY_TIMEOUT_MS);
    if (g !== this.gen || v !== this.version || this.state.phase !== "ready") return null;
    if (!reply.ok) {
      this.failed(reply);
      return null;
    }
    const ids = reply.body.ids;
    if (!Array.isArray(ids) || !ids.every((id) => typeof id === "string")) return null;
    const known = new Set(this.entries.map((e) => e.id));
    return [...new Set(ids as string[])].filter((id) => known.has(id));
  }

  /** Turn off: consent first, then delete. Late replies of the old session are ignored. */
  async disable(): Promise<void> {
    this.gen++;
    this.version++;
    const old = this.cap;
    this.cap = null;
    this.synced.clear();
    this.tooLarge.clear();
    this.fields = [];
    for (const c of this.controllers) c.abort();
    const s = safeStore(this.storage);
    try {
      s?.removeItem(CONSENT_KEY);
    } catch {
      /* consent may already be gone */
    }
    this.set({ phase: "erasing", fields: [], reason: "" });
    if (old) writePendingCleanup([...readPendingCleanup(this.storage), old], this.storage);
    await this.retryCleanup();
  }

  /** Try again to delete every copy not yet confirmed deleted. */
  async retryCleanup(): Promise<void> {
    if (!this.allowed) return;
    const pending = readPendingCleanup(this.storage);
    for (const cap of pending) await this.revokeCap(cap);
    this.refreshCleanup();
  }

  private refreshCleanup() {
    const left = readPendingCleanup(this.storage).length;
    if (this.cap || readConsent(this.storage)) {
      // Still turned on in this browser: only the count of old copies changes.
      this.set({ pendingCleanup: left });
      return;
    }
    this.set(left
      ? { phase: "cleanup", pendingCleanup: left, reason: "Virasat could not confirm that the copy was deleted. Retry when the local service is running." }
      : { phase: "off", pendingCleanup: 0, reason: "" });
  }

  private async revokeCap(cap: string): Promise<boolean> {
    writePendingCleanup([...readPendingCleanup(this.storage), cap], this.storage);
    const reply = await this.post("revoke", {}, cap, WRITE_TIMEOUT_MS, true);
    const done = reply.ok && reply.status === 200 && reply.body.erased === true;
    const gone = !reply.ok && (reply.code === "unknown_session");
    if (done || gone) writePendingCleanup(readPendingCleanup(this.storage).filter((c) => c !== cap), this.storage);
    return done;
  }

  /** Another tab changed consent. */
  consentChanged(entries: readonly FamilyEntry[] = this.entries) {
    if (!this.allowed) return;
    const consent = readConsent(this.storage);
    if (!consent && (this.cap || this.state.phase !== "off")) {
      void this.disable();
    } else if (consent && (!this.cap || consent.fields.join() !== this.fields.join())) {
      if (this.cap) void this.revokeCap(this.cap);
      this.entries = entries;
      void this.open(consent.fields);
    }
  }

  /** Leaving the page: stop and delete this tab's copy (best effort, recorded if unconfirmed). */
  dispose() {
    const old = this.cap;
    this.gen++;
    this.cap = null;
    for (const c of this.controllers) c.abort();
    if (old) void this.revokeCap(old);
    this.disposed = true;
  }

  private async post(op: string, payload: unknown, cap: string | null, timeout: number, keepalive = false,
    abortable = true): Promise<Reply> {
    if (!this.allowed) return { ok: false, status: 0, code: "failed" };
    const body = JSON.stringify(payload);
    if (new TextEncoder().encode(body).length > this.maxBody) return { ok: false, status: 413, code: "incomplete" };
    const headers: Record<string, string> = { "Content-Type": "application/json", "X-Virasat": "1" };
    if (cap) headers["X-Virasat-Capability"] = cap;
    const ctl = new AbortController();
    if (abortable) this.controllers.add(ctl);
    const timer = setTimeout(() => ctl.abort(), timeout);
    try {
      const res = await this.fetchFn(API_PREFIX + op, {
        method: "POST", headers, body, cache: "no-store", credentials: "same-origin", redirect: "error",
        signal: ctl.signal, keepalive: keepalive && body.length < 1024, referrerPolicy: "no-referrer",
      });
      let data: unknown = null;
      try {
        data = await res.json();
      } catch {
        data = null;
      }
      const obj = data && typeof data === "object" && !Array.isArray(data) ? (data as Record<string, unknown>) : {};
      if (res.ok) return { ok: true, status: res.status, body: obj };
      const code = typeof obj.code === "string" ? obj.code : res.status >= 500 ? "unavailable" : "failed";
      return { ok: false, status: res.status, code };
    } catch (err) {
      const aborted = err instanceof DOMException && err.name === "AbortError";
      return { ok: false, status: 0, code: aborted ? "timeout" : "unavailable" };
    } finally {
      clearTimeout(timer);
      this.controllers.delete(ctl);
    }
  }
}
