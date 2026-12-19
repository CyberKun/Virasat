/**
 * Client tests for the optional local search service. The service is MOCKED (s12SearchFake.ts):
 * these show what the browser sends, when, and how it reacts. They do not exercise server.py,
 * Cedar or OpenSearch.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "../../../integrations/opensearch/fixtures/synthetic_cookbook.json";
import { parseFamilyEntry, type FamilyEntry } from "../lib/family";
import { SEARCH_FIELDS, projectEntry } from "../lib/s11Search";
import {
  CLEANUP_KEY,
  CONSENT_KEY,
  LocalSearch,
  MAX_BODY_BYTES,
  QUERY_TIMEOUT_MS,
  consentedDoc,
  isLoopbackHost,
  localSearchAllowed,
  readConsent,
} from "../lib/s12Search";
import { VAULT_PREFIX, listEntries, removeEntry, saveEntry } from "../lib/vault";
import { FakeService } from "./s12SearchFake";

const entries: FamilyEntry[] = fixture.entries.map((e) => parseFamilyEntry(e));
const ALL = [...SEARCH_FIELDS];
let fake: FakeService;

const snapshot = () =>
  Object.fromEntries(Object.keys(localStorage).filter((k) => k.startsWith(VAULT_PREFIX)).map((k) => [k, localStorage.getItem(k)]));

async function ready(client: LocalSearch) {
  await vi.waitFor(() => expect(client.state.phase).toBe("ready"));
}

beforeEach(() => {
  localStorage.clear();
  fake = new FakeService();
});
afterEach(() => {
  vi.useRealTimers();
  localStorage.clear();
});

describe("where it may run", () => {
  it("accepts only loopback hosts", () => {
    for (const h of ["localhost", "127.0.0.1", "127.1.2.3", "[::1]", "LOCALHOST"]) expect(isLoopbackHost(h)).toBe(true);
    for (const h of ["cyberkun.github.io", "192.168.1.4", "127.0.0.256", "0.0.0.0", "localhost.example.com", "10.0.0.1", ""]) {
      expect(isLoopbackHost(h)).toBe(false);
    }
    expect(localSearchAllowed({ protocol: "http:", hostname: "127.0.0.1" })).toBe(true);
    expect(localSearchAllowed({ protocol: "file:", hostname: "" })).toBe(false);
    expect(localSearchAllowed({ protocol: "https:", hostname: "cyberkun.github.io" })).toBe(false);
  });

  it("makes zero requests without consent, and zero when not allowed even with consent", async () => {
    const fetchSpy = fake.install();
    const a = new LocalSearch({ allowed: true });
    a.start(entries);
    expect(await a.query("chai")).toBeNull();
    await a.retryCleanup();
    expect(a.state.phase).toBe("off");
    localStorage.setItem(CONSENT_KEY, JSON.stringify({ version: 1, fields: ["title"], at: 1 }));
    const b = new LocalSearch({ allowed: false });
    b.start(entries);
    b.enable(["title"], entries);
    b.setEntries(entries);
    expect(await b.query("chai")).toBeNull();
    await b.disable();
    b.dispose();
    await new Promise((r) => setTimeout(r, 20));
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("ignores malformed consent", () => {
    for (const raw of ["{", "null", JSON.stringify({ version: 2, fields: ["title"], at: 1 }),
      JSON.stringify({ version: 1, fields: [], at: 1 }), JSON.stringify({ version: 1, fields: ["evidence"], at: 1 }),
      JSON.stringify({ version: 1, fields: ["title", "title"], at: 1 })]) {
      localStorage.setItem(CONSENT_KEY, raw);
      expect(readConsent()).toBeNull();
    }
  });
});

describe("what is sent", () => {
  it("sends only the consented subset of projectEntry", () => {
    const before = structuredClone(entries[0]);
    const doc = consentedDoc(entries[0], ["title", "answers"]);
    expect(Object.keys(doc).sort()).toEqual(["answers", "id", "title"]);
    expect(doc.title).toBe(projectEntry(entries[0]).title);
    const all = JSON.stringify(entries.map((e) => consentedDoc(e, ALL)));
    expect(all).not.toMatch(/Synthetic|speech|visual|upload|evidence|https?:|blob:|1766100000000|question/i);
    expect(entries[0]).toEqual(before);
  });

  it("uses same-origin POSTs with the local header, no redirects and bounded bodies", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(["title", "ingredients"], entries);
    await ready(c);
    const [session, sync] = fake.calls;
    expect(session.url).toBe("/api/local-search/session");
    expect(session.body).toEqual({ consent: { version: 1, fields: ["title", "ingredients"] } });
    expect(session.headers).toEqual({ "Content-Type": "application/json", "X-Virasat": "1" });
    expect(sync.headers["X-Virasat-Capability"]).toMatch(/^[A-Za-z0-9_-]{43}$/);
    for (const call of fake.calls) {
      expect(call.init).toMatchObject({ method: "POST", credentials: "same-origin", redirect: "error", cache: "no-store" });
      expect(new TextEncoder().encode(String(call.init.body)).length).toBeLessThanOrEqual(MAX_BODY_BYTES);
    }
    for (const d of sync.body.docs as Record<string, unknown>[]) expect(Object.keys(d).sort()).toEqual(["id", "ingredients", "title"]);
    expect(JSON.parse(localStorage.getItem(CONSENT_KEY)!).fields).toEqual(["title", "ingredients"]);
  });

  it("splits large cookbooks into bounded batches", async () => {
    fake.install();
    const many = Array.from({ length: 30 }, (_, i) => ({ ...entries[i % 4], id: `fx-${i}` }));
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, many);
    await ready(c);
    const syncs = fake.calls.filter((x) => x.op === "sync");
    expect(syncs.map((s) => (s.body.docs as unknown[]).length)).toEqual([25, 5]);
    expect(c.state).toMatchObject({ copied: 30, total: 30 });
  });

  it("keeps a recipe too long to send in browser search", async () => {
    fake.install();
    const huge = structuredClone(entries[0]);
    huge.id = "fx-huge";
    huge.edits.memory = "m ".repeat(500);
    huge.original.steps = Array.from({ length: 100 }, (_, i) => ({ ...entries[0].original.steps[0], id: `s${i}`,
      instruction: "x".repeat(1990), cue: "y".repeat(1990) }));
    huge.edits.steps = [];
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, [entries[1], huge]);
    await vi.waitFor(() => expect(c.state.phase).toBe("fallback"));
    expect(c.state.reason).toMatch(/too long/);
    expect(await c.query("paneer")).toBeNull();
    expect(fake.liveDocs().map((d) => d.id)).toEqual(["fx-paneer"]);
  });
});

describe("search results", () => {
  it.each(fixture.cases)("shared case %j returns the expected ids", async ({ query, expected }) => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    const ids = query.trim() ? await c.query(query) : null;
    if (!query.trim()) expect(ids).toBeNull(); // empty shows everything locally
    else expect([...ids!].sort()).toEqual([...expected].sort());
  });

  it("drops ids the browser no longer has", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    fake.sessions.values().next().value!.docs.set("fx-ghost", { id: "fx-ghost", title: "winter ghost" });
    expect(await c.query("winter")).toEqual(["fx-halwa", "fx-chai"]);
  });

  it("returns null for a reply that arrives after the recipes changed", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    fake.mode.query = "hang";
    const pending = c.query("chai");
    await vi.waitFor(() => expect(fake.held).toHaveLength(1));
    c.setEntries(entries.slice(1));
    fake.held[0]();
    expect(await pending).toBeNull();
  });

  it("times out to browser search", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    vi.useFakeTimers();
    fake.mode.query = "hang";
    const pending = c.query("chai");
    await vi.advanceTimersByTimeAsync(QUERY_TIMEOUT_MS + 10);
    expect(await pending).toBeNull();
    expect(c.state).toMatchObject({ phase: "fallback" });
    expect(c.state.reason).toMatch(/slow/);
  });
});

describe("saved-entry lifecycle", () => {
  it("follows saves, edits and removals made through the vault", async () => {
    fake.install();
    saveEntry(entries[0]);
    saveEntry(entries[1]);
    const c = new LocalSearch({ allowed: true });
    c.enable(["title", "answers"], listEntries());
    await ready(c);
    expect(fake.liveDocs().map((d) => d.id).sort()).toEqual(["fx-halwa", "fx-paneer"]);

    const edited = structuredClone(entries[1]);
    edited.edits.title = "Papa’s paneer";
    edited.updatedAt += 10;
    saveEntry(edited);
    const before = fake.calls.length;
    c.setEntries(listEntries());
    await ready(c);
    const resync = fake.calls.slice(before);
    expect(resync.map((x) => x.op)).toEqual(["sync"]);
    expect(resync[0].body.docs).toEqual([consentedDoc(edited, ["title", "answers"])]);
    expect(await c.query("papas")).toEqual(["fx-paneer"]);

    removeEntry("fx-halwa");
    c.setEntries(listEntries());
    await ready(c);
    expect(fake.calls.at(-1)).toMatchObject({ op: "remove", body: { ids: ["fx-halwa"] } });
    expect(fake.liveDocs().map((d) => d.id)).toEqual(["fx-paneer"]);
  });
});

describe("turning off", () => {
  it("clears consent, deletes the copy and never syncs again", async () => {
    fake.install();
    const stored = (saveEntry(entries[0]), snapshot());
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, listEntries());
    await ready(c);
    await c.disable();
    expect(localStorage.getItem(CONSENT_KEY)).toBeNull();
    expect(localStorage.getItem(CLEANUP_KEY)).toBeNull();
    expect(fake.ops().at(-1)).toBe("revoke");
    expect(fake.liveDocs()).toEqual([]);
    expect(c.state.phase).toBe("off");
    const n = fake.calls.length;
    c.setEntries(entries);
    expect(await c.query("chai")).toBeNull();
    await new Promise((r) => setTimeout(r, 20));
    expect(fake.calls.length).toBe(n);
    expect(snapshot()).toEqual(stored);
  });

  it("does not let a late sync reply restore anything", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    fake.mode.sync = "hang";
    c.enable(ALL, entries);
    await vi.waitFor(() => expect(fake.held).toHaveLength(1));
    await c.disable();
    fake.held[0]();
    await new Promise((r) => setTimeout(r, 20));
    expect(c.state.phase).toBe("off");
    expect(c.state.copied).toBe(0);
    expect(fake.ops().filter((o) => o === "sync")).toHaveLength(1);
  });

  it("deletes a session that was still being created", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    fake.mode.session = "hang";
    c.enable(ALL, entries);
    await vi.waitFor(() => expect(fake.held).toHaveLength(1));
    void c.disable();
    fake.held[0]();
    await vi.waitFor(() => expect(fake.ops()).toContain("revoke"));
    expect(fake.ops()).not.toContain("sync");
  });

  it("shows pending cleanup honestly and retries", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    fake.mode.revoke = "pending";
    await c.disable();
    expect(c.state).toMatchObject({ phase: "cleanup", pendingCleanup: 1 });
    expect(c.state.reason).toMatch(/could not confirm/);
    expect(JSON.parse(localStorage.getItem(CLEANUP_KEY)!)).toHaveLength(1);
    // A new page load shows it, but sends nothing until the person retries.
    const n = fake.calls.length;
    const later = new LocalSearch({ allowed: true });
    later.start(entries);
    expect(later.state.pendingCleanup).toBe(1);
    expect(fake.calls.length).toBe(n);
    fake.mode.revoke = "ok";
    await later.retryCleanup();
    expect(later.state).toMatchObject({ phase: "off", pendingCleanup: 0 });
    expect(localStorage.getItem(CLEANUP_KEY)).toBeNull();
  });

  it("follows consent removed in another tab", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    localStorage.removeItem(CONSENT_KEY);
    c.consentChanged();
    await vi.waitFor(() => expect(c.state.phase).toBe("off"));
    expect(fake.ops().at(-1)).toBe("revoke");
  });
});

describe("service problems", () => {
  it("reports a server without local search and stays in the browser", async () => {
    fake.install();
    fake.mode.session = "disabled";
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await vi.waitFor(() => expect(c.state.phase).toBe("fallback"));
    expect(c.state.reason).toMatch(/turned off in the Virasat server/);
    expect(await c.query("chai")).toBeNull();
    expect(fake.ops()).toEqual(["session"]);
  });

  it("never routes around a denial", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    fake.mode.query = "denied";
    expect(await c.query("chai")).toBeNull();
    expect(c.state.phase).toBe("fallback");
    await vi.waitFor(() => expect(fake.ops().at(-1)).toBe("revoke"));
    const n = fake.calls.length;
    expect(await c.query("chai")).toBeNull();
    c.setEntries(entries);
    await new Promise((r) => setTimeout(r, 20));
    expect(fake.calls.length).toBe(n);
  });

  it("starts over after a service restart or expiry", async () => {
    fake.install();
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await ready(c);
    fake.restart();
    expect(await c.query("chai")).toBeNull();
    await ready(c);
    expect(fake.ops().filter((o) => o === "session")).toHaveLength(2);
    expect(fake.ops()).toContain("revoke");
    expect(await c.query("chai")).toEqual(["fx-chai"]);
    fake.mode.query = "expired";
    expect(await c.query("chai")).toBeNull();
    fake.mode.query = "ok";
    await ready(c);
    expect(fake.ops().filter((o) => o === "session")).toHaveLength(3);
    expect(await c.query("chai")).toEqual(["fx-chai"]);
  });

  it("retries a failed sync later instead of claiming it is ready", async () => {
    fake.install();
    fake.mode.sync = "unavailable";
    const c = new LocalSearch({ allowed: true });
    c.enable(ALL, entries);
    await vi.waitFor(() => expect(c.state.phase).toBe("fallback"));
    expect(c.state.reason).toMatch(/not responding/);
    fake.mode.sync = "ok";
    const now = Date.now();
    vi.spyOn(Date, "now").mockReturnValue(now + 11_000);
    expect(await c.query("chai")).toBeNull();
    await ready(c);
    expect(await c.query("chai")).toEqual(["fx-chai"]);
  });
});
