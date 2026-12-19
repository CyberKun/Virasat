import { vi } from "vitest";
import demoJson from "../../../contracts/demo.json";
import checksJson from "../../../contracts/checks.json";

export const demo = demoJson;
export const checks = checksJson;

export const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

type Handler = (url: string, init?: RequestInit) => Response | Promise<Response>;

/** Replaces fetch with a route table. Unknown routes fail the test loudly. */
export function mockFetch(routes: Record<string, Handler>) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const handler = routes[url];
    if (!handler) throw new Error(`Unexpected request to ${url}`);
    return handler(url, init);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

/** Minimal XMLHttpRequest double for the upload route. */
export class FakeXhr {
  static last: FakeXhr | null = null;
  static respond: (xhr: FakeXhr) => void = () => {};
  method = "";
  url = "";
  headers: Record<string, string> = {};
  body: unknown = null;
  status = 0;
  responseText = "";
  responseType = "";
  timeout = -1;
  upload: { onprogress: ((e: ProgressEvent) => void) | null; onload: (() => void) | null } = {
    onprogress: null,
    onload: null,
  };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  aborted = false;

  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(k: string, v: string) {
    this.headers[k] = v;
  }
  send(body: unknown) {
    this.body = body;
    FakeXhr.last = this;
    queueMicrotask(() => FakeXhr.respond(this));
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  /** Simulates the full upload followed by the server's reply. */
  finish(status: number, body: unknown) {
    const size = (this.body as Blob | null)?.size ?? 0;
    this.upload.onprogress?.({ lengthComputable: true, loaded: size, total: size } as ProgressEvent);
    this.upload.onload?.();
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

export function installFakeXhr(respond: (xhr: FakeXhr) => void) {
  FakeXhr.last = null;
  FakeXhr.respond = respond;
  vi.stubGlobal("XMLHttpRequest", FakeXhr);
}

export const realRecipe = () => ({ ...structuredClone(demo), sample: false, title: "Nani’s gajar ka halwa" });
