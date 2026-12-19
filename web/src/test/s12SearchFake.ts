/**
 * MOCKED local search service for browser tests. It speaks the s12_api.py protocol in memory and
 * matches with the real s11Search rules over the documents it received. It is not OpenSearch,
 * not Cedar and not server.py.
 */
import { vi } from "vitest";
import {
  SEARCH_FIELDS,
  matchRecord,
  parseSearchQuery,
  searchTokens,
  type SearchField,
  type SearchRecord,
} from "../lib/s11Search";

export type Op = "session" | "sync" | "query" | "remove" | "revoke";
export interface Call {
  op: Op;
  url: string;
  init: RequestInit;
  headers: Record<string, string>;
  body: Record<string, unknown>;
}
type Mode = "ok" | "unavailable" | "denied" | "disabled" | "pending" | "hang" | "unknown" | "expired";

const fold = (t: string) => t.normalize("NFKC").toLocaleLowerCase();

function record(doc: Record<string, unknown>): SearchRecord {
  const fields = {} as Record<SearchField, ReadonlySet<string>>;
  const words = new Set<string>();
  for (const f of SEARCH_FIELDS) {
    const v = doc[f] ?? (f === "title" || f === "originalTitle" || f === "cook" || f === "memory" ? "" : []);
    const set = new Set<string>();
    for (const text of typeof v === "string" ? [v] : (v as string[])) for (const w of searchTokens(text)) {
      set.add(w);
      words.add(w);
    }
    fields[f] = set;
  }
  const s = (k: string) => (typeof doc[k] === "string" ? (doc[k] as string) : "");
  return { id: String(doc.id), legacy: fold([s("title"), s("cook"), s("memory"), s("originalTitle")].join(" ")), fields, words };
}

let counter = 0;
const newCap = () => (String(++counter).padStart(4, "0") + "x".repeat(39)).slice(0, 43);

export class FakeService {
  calls: Call[] = [];
  sessions = new Map<string, { fields: string[]; docs: Map<string, Record<string, unknown>>; revoked: boolean }>();
  mode: Partial<Record<Op, Mode>> = {};
  /** Resolvers for requests held with mode "hang". */
  held: (() => void)[] = [];
  reverse = false;
  /** Ids the fake engine claims to match in addition, to show the page adds them. */
  extraIds: string[] = [];

  install() {
    const fn = vi.fn((input: RequestInfo | URL, init: RequestInit = {}) => this.handle(String(input), init));
    vi.stubGlobal("fetch", fn);
    return fn;
  }

  ops() {
    return this.calls.map((c) => c.op);
  }

  liveDocs(): Record<string, unknown>[] {
    return [...this.sessions.values()].filter((s) => !s.revoked).flatMap((s) => [...s.docs.values()]);
  }

  restart() {
    this.sessions.clear();
  }

  private reply(status: number, body: unknown) {
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }

  private async handle(url: string, init: RequestInit): Promise<Response> {
    const op = url.replace("/api/local-search/", "") as Op;
    if (!url.startsWith("/api/local-search/")) throw new Error(`Unexpected request to ${url}`);
    const headers = { ...(init.headers as Record<string, string>) };
    const body = JSON.parse(String(init.body)) as Record<string, unknown>;
    this.calls.push({ op, url, init, headers, body });
    const mode = this.mode[op] ?? "ok";
    if (mode === "hang") {
      await new Promise<void>((resolve, reject) => {
        this.held.push(resolve);
        init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    }
    if (mode === "unavailable") throw new TypeError("Failed to fetch");
    if (mode === "disabled") return this.reply(503, { error: "off", code: "disabled" });
    if (mode === "denied") return this.reply(403, { error: "no", code: "denied" });
    if (headers["X-Virasat"] !== "1") return this.reply(403, { code: "forbidden" });
    if (op === "session") {
      const cap = newCap();
      const fields = (body.consent as { fields: string[] }).fields;
      this.sessions.set(cap, { fields, docs: new Map(), revoked: false });
      return this.reply(201, { capability: cap, expiresAt: Date.now() + 1_800_000, fields, maxBodyBytes: 262144, maxDocs: 25 });
    }
    const cap = headers["X-Virasat-Capability"];
    const s = this.sessions.get(cap);
    if (op === "revoke") {
      if (mode === "pending") return this.reply(202, { erased: false, pending: true, code: "pending" });
      if (s) {
        s.revoked = true;
        s.docs.clear();
      }
      return this.reply(200, { erased: true, found: !!s });
    }
    if (mode === "unknown" || !s) return this.reply(401, { code: "unknown_session" });
    if (mode === "expired") return this.reply(410, { code: "expired", erased: true });
    if (s.revoked) return this.reply(410, { code: "revoked", erased: true });
    if (op === "sync") {
      const docs = body.docs as Record<string, unknown>[];
      for (const d of docs) {
        const keys = Object.keys(d).filter((k) => k !== "id").sort();
        if (keys.join() !== [...s.fields].sort().join()) return this.reply(400, { code: "field_not_consented" });
      }
      for (const d of docs) s.docs.set(String(d.id), d);
      return this.reply(200, { indexed: docs.map((d) => d.id) });
    }
    if (op === "remove") {
      const ids = body.ids as string[];
      const removed = ids.filter((id) => s.docs.delete(id));
      return this.reply(200, { removed, missing: ids.filter((id) => !removed.includes(id)) });
    }
    const q = parseSearchQuery(String(body.q));
    const ids = [...s.docs.values()].map(record).filter((r) => matchRecord(r, q).matched).map((r) => r.id);
    const all = [...ids, ...this.extraIds.filter((id) => !ids.includes(id))];
    return this.reply(200, { ids: this.reverse ? all.reverse() : all });
  }
}
