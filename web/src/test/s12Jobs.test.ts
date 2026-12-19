/**
 * Sprint 12 job client. MOCKED TRANSPORT: fetch and XMLHttpRequest are test
 * doubles and every server answer below is a synthetic fixture. The real
 * api.ts parsers and ApiError are injected to prove compatibility.
 */
import { describe, expect, it, vi } from "vitest";
import { ApiError, parseCheck, parseRecipe, type CheckResult, type Recipe } from "../lib/api";
import { DEFAULT_POLL, KEY_HEADER, createJobClient, jobsEnabled, type JobClientOptions, type JobProgress } from "../lib/s12Jobs";
import { checks, realRecipe } from "./helpers";

const ID = "A".repeat(21) + "b";
const KEY = "k".repeat(42) + "Z";

type Reply = { status: number; body?: unknown; headers?: Record<string, string> };

function reply({ status, body, headers }: Reply): Response {
  return new Response(body === undefined ? "not json" : JSON.stringify(body), {
    status, headers: { "Content-Type": "application/json", ...headers },
  });
}

/** MOCKED fetch: answers GET polls from a script, records everything. */
function scriptedFetch(polls: Reply[], post?: Reply) {
  const queue = [...polls];
  return vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input);
    if (init.method === "DELETE") return reply({ status: 202, body: { id: ID, status: "cancelling" } });
    if (init.method === "POST") return reply(post ?? { status: 202, body: { id: ID, key: KEY, status: "planning" } });
    const next = queue.shift();
    if (!next) throw new Error("unexpected poll " + url);
    return reply(next);
  });
}

/** MOCKED XMLHttpRequest for the upload. */
class FakeUpload {
  static last: FakeUpload;
  method = "";
  url = "";
  headers: Record<string, string> = {};
  status = 0;
  responseText = "";
  responseType = "";
  timeout = -1;
  aborted = false;
  sent: unknown;
  upload: { onprogress?: (e: ProgressEvent) => void; onload?: () => void } = {};
  onload?: () => void;
  onerror?: () => void;
  onabort?: () => void;
  constructor(private answer?: (x: FakeUpload) => void) {
    FakeUpload.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: unknown) {
    this.sent = body;
    if (this.answer) this.answer(this);
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  respond(status: number, body: unknown) {
    this.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 5 } as ProgressEvent);
    this.upload.onload?.();
    this.status = status;
    this.responseText = JSON.stringify(body);
    this.onload?.();
  }
}

const accept = (x: FakeUpload) => x.respond(202, { id: ID, key: KEY, status: "planning" });
const view = (status: string, extra: Record<string, unknown> = {}): Reply => ({
  status: 200, body: { id: ID, status, active: status === "planning" || status === "running", elapsed: 3, ...extra },
});
const done = (result: unknown) => view("done", { active: false, result, plan: { kind: "sam-local" } });

function client(fetch: ReturnType<typeof scriptedFetch>, answer: (x: FakeUpload) => void = accept,
                extra: Partial<JobClientOptions<Recipe, CheckResult>> = {}) {
  const sleep = vi.fn((_ms: number, signal?: AbortSignal) =>
    signal?.aborted ? Promise.reject(new DOMException("x", "AbortError")) : Promise.resolve());
  const jobs = createJobClient<Recipe, CheckResult>({
    enabled: true, parseRecipe, parseCheck,
    makeError: (message, status) => new ApiError(message, status),
    fetch: fetch as unknown as typeof globalThis.fetch,
    createXhr: () => new FakeUpload(answer) as unknown as XMLHttpRequest,
    sleep, ...extra,
  });
  return { jobs, sleep };
}

const video = () => new File([new Uint8Array([0, 0, 0, 24])], "clip.mp4", { type: "video/mp4" });
const urls = (f: ReturnType<typeof scriptedFetch>) => f.mock.calls.map(([u, i]) => `${i?.method ?? "GET"} ${String(u)}`);

describe("feature flag", () => {
  it("is off for public builds and unless explicitly enabled", () => {
    expect(jobsEnabled({ MODE: "pages", VITE_VIRASAT_SAM_JOBS: "1" })).toBe(false);
    expect(jobsEnabled({ MODE: "development" })).toBe(false);
    expect(jobsEnabled({ MODE: "development", VITE_VIRASAT_SAM_JOBS: "true" })).toBe(false);
    expect(jobsEnabled({ MODE: "development", VITE_VIRASAT_SAM_JOBS: "1" })).toBe(true);
  });

  it("a disabled client makes no request", async () => {
    const fetch = scriptedFetch([]);
    const { jobs } = client(fetch, accept, { enabled: false });
    expect(jobs.enabled).toBe(false);
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 0 });
    await expect(jobs.checkPhoto({}, "x")).rejects.toBeInstanceOf(ApiError);
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("analyze job", () => {
  it("uploads, reports progress, polls with the key header and parses the recipe", async () => {
    const recipe = realRecipe();
    const fetch = scriptedFetch([view("planning"), view("running"), done(recipe)]);
    const { jobs, sleep } = client(fetch);
    const progress: JobProgress[] = [];
    const sent: number[] = [];
    const out = await jobs.analyzeVideo(video(), {
      mode: "full", hindi: true, seconds: 74.62,
      onProgress: (p) => progress.push(p), onUploadProgress: (s) => sent.push(s),
    });
    expect(out.title).toBe(recipe.title);
    const xhr = FakeUpload.last;
    expect([xhr.method, xhr.url]).toEqual(["POST", "/api/local-jobs/analyze"]);
    expect(xhr.headers).toEqual({
      "Content-Type": "video/mp4", "X-Virasat": "1", "X-Virasat-Mode": "full",
      "X-Virasat-Language": "hi", "X-Virasat-Duration": "74.6",
    });
    expect(sent).toEqual([5]);
    expect(progress.map((p) => p.stage)).toEqual(["uploading", "planning", "running"]);
    // The key travels only in a header, never in a URL.
    for (const [url, init] of fetch.mock.calls) {
      expect(String(url)).toBe("/api/local-jobs/" + ID);
      expect(String(url)).not.toContain(KEY);
      expect((init?.headers as Record<string, string>)[KEY_HEADER]).toBe(KEY);
      expect(init?.cache).toBe("no-store");
    }
    expect(urls(fetch)).toEqual([
      `GET /api/local-jobs/${ID}`, `GET /api/local-jobs/${ID}`, `GET /api/local-jobs/${ID}`,
      `DELETE /api/local-jobs/${ID}`,
    ]);
    expect(sleep.mock.calls.map(([ms]) => ms)).toEqual([500, 750, 1125]);
  });

  it("omits a missing or out-of-range duration and the Hindi header", async () => {
    for (const seconds of [Number.NaN, 0, 301, undefined]) {
      const { jobs } = client(scriptedFetch([done(realRecipe())]));
      await jobs.analyzeVideo(video(), { seconds });
      expect(FakeUpload.last.headers).toEqual({ "Content-Type": "video/mp4", "X-Virasat": "1", "X-Virasat-Mode": "quick" });
    }
  });

  it.each([
    ["failed", 503, "Local SAM planner unavailable. Start the SAM local API, then try again."],
    ["failed", 422, "The local SAM planner rejected this job."],
    ["timeout", 504, "Processing did not finish within the local time limit."],
    ["cancelled", 410, "The job was abandoned because nobody was polling it"],
  ])("reports a %s job (%i) and never falls back to the synchronous route", async (status, code, error) => {
    const fetch = scriptedFetch([view("planning"), view(status, { active: false, code, error })]);
    const { jobs } = client(fetch);
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: code, message: error });
    expect(urls(fetch).some((u) => u.includes("/api/analyze"))).toBe(false);
    expect(urls(fetch).at(-1)).toBe(`DELETE /api/local-jobs/${ID}`);
  });

  it("surfaces upload rejections such as busy and oversize", async () => {
    for (const [status, error] of [[409, "One recording is already processing"], [413, "Invalid upload size"]] as const) {
      const fetch = scriptedFetch([]);
      const { jobs } = client(fetch, (x) => x.respond(status, { error }));
      await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status, message: error });
      expect(fetch).not.toHaveBeenCalled();
    }
  });

  it("rejects a malformed acceptance or a 200 instead of 202", async () => {
    for (const [status, body] of [[202, { id: "short", key: KEY }], [202, { id: ID }], [200, realRecipe()],
                                  [202, { id: ID, key: KEY + "/" }]] as const) {
      const fetch = scriptedFetch([]);
      const { jobs } = client(fetch, (x) => x.respond(status, body));
      await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ message: "The local job could not be started." });
      expect(fetch).not.toHaveBeenCalled();
    }
  });

  it("rejects unreadable or mismatched poll answers and unknown jobs", async () => {
    const cases: Reply[] = [
      { status: 200, body: { id: "B".repeat(22), status: "done", active: false, result: realRecipe() } },
      { status: 200, body: { id: ID, status: "mystery" } },
      { status: 200, body: { id: ID, status: "done", active: true, result: realRecipe() } },
      { status: 200 },
    ];
    for (const c of cases) {
      const { jobs } = client(scriptedFetch([c]));
      await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ message: "The local job returned a status we could not read." });
    }
    const { jobs } = client(scriptedFetch([{ status: 404, body: { error: "Unknown job" } }]));
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 404, message: "Unknown job" });
  });

  it("does not accept an invalid recipe result", async () => {
    const { jobs } = client(scriptedFetch([done({ title: "x", sample: false, steps: [] })]));
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 200 });
  });

  it("backs off on 429 using Retry-After", async () => {
    const fetch = scriptedFetch([{ status: 429, body: { error: "Polling too quickly" }, headers: { "Retry-After": "2" } },
                                 done(realRecipe())]);
    const { jobs, sleep } = client(fetch);
    await jobs.analyzeVideo(video());
    expect(sleep.mock.calls.map(([ms]) => ms)).toEqual([500, 2000]);
  });

  it("bounds polling and cancels the job when the limit is reached", async () => {
    const fetch = scriptedFetch([view("running"), view("running"), view("running")]);
    const { jobs } = client(fetch, accept, { poll: { maxPolls: 3 } });
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 504 });
    expect(urls(fetch).filter((u) => u.startsWith("GET"))).toHaveLength(3);
    expect(urls(fetch).at(-1)).toBe(`DELETE /api/local-jobs/${ID}`);
  });

  it("bounds total waiting time", async () => {
    let t = 0;
    const fetch = scriptedFetch([view("running"), view("running")]);
    const { jobs } = client(fetch, accept, { now: () => (t += 60_000), poll: { maxWaitMs: 150_000 } });
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 504 });
    expect(urls(fetch).filter((u) => u.startsWith("GET")).length).toBeLessThanOrEqual(2);
  });

  it("gives up after repeated network errors while polling", async () => {
    const fetch = vi.fn(async (_u: RequestInfo | URL, init: RequestInit = {}) => {
      if (init.method === "DELETE") return reply({ status: 202, body: {} });
      throw new TypeError("Failed to fetch");
    });
    const { jobs } = client(fetch as unknown as ReturnType<typeof scriptedFetch>);
    await expect(jobs.analyzeVideo(video())).rejects.toMatchObject({ status: 0 });
    expect(fetch.mock.calls.filter(([, i]) => (i?.method ?? "GET") === "GET")).toHaveLength(DEFAULT_POLL.maxNetworkErrors);
  });

  it("aborting while uploading aborts the XHR without other requests", async () => {
    const controller = new AbortController();
    const fetch = scriptedFetch([]);
    const { jobs } = client(fetch, () => controller.abort());
    await expect(jobs.analyzeVideo(video(), { signal: controller.signal })).rejects.toMatchObject({ name: "AbortError" });
    expect(FakeUpload.last.aborted).toBe(true);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("aborting while polling cancels the server job with the key header", async () => {
    const controller = new AbortController();
    const fetch = scriptedFetch([view("running"), view("running")]);
    const { jobs } = client(fetch);
    const promise = jobs.analyzeVideo(video(), {
      signal: controller.signal,
      onProgress: (p) => { if (p.stage === "running") controller.abort(); },
    });
    await expect(promise).rejects.toMatchObject({ name: "AbortError" });
    const last = fetch.mock.calls.at(-1)!;
    expect(last[1]?.method).toBe("DELETE");
    expect((last[1]?.headers as Record<string, string>)[KEY_HEADER]).toBe(KEY);
    expect(last[1]?.keepalive).toBe(true);
  });

  it("an already aborted signal sends nothing", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetch = scriptedFetch([]);
    const { jobs } = client(fetch);
    await expect(jobs.analyzeVideo(video(), { signal: controller.signal })).rejects.toMatchObject({ name: "AbortError" });
    await expect(jobs.checkPhoto({}, "x", { signal: controller.signal })).rejects.toMatchObject({ name: "AbortError" });
    expect(fetch).not.toHaveBeenCalled();
  });
});

describe("photo check job", () => {
  it("posts JSON, polls and parses the check", async () => {
    const fetch = scriptedFetch([view("running"), done(checks.ready)]);
    const { jobs } = client(fetch);
    const step = realRecipe().steps[0];
    const out = await jobs.checkPhoto(step, "/9j/2Q==");
    expect(out.decision).toBe(checks.ready.decision);
    const [url, init] = fetch.mock.calls[0];
    expect(String(url)).toBe("/api/local-jobs/check");
    expect(JSON.parse(String(init?.body))).toEqual({ step, jpeg: "/9j/2Q==" });
    expect(init?.headers).toEqual({ "Content-Type": "application/json", "X-Virasat": "1" });
  });

  it("rejects an oversize photo before any request", async () => {
    const fetch = scriptedFetch([]);
    const { jobs } = client(fetch);
    await expect(jobs.checkPhoto({}, "x".repeat(8 * 1024 * 1024))).rejects.toMatchObject({ status: 413 });
    expect(fetch).not.toHaveBeenCalled();
  });

  it("reports an unreachable server and an invalid answer", async () => {
    const down = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    const { jobs } = client(down as unknown as ReturnType<typeof scriptedFetch>);
    await expect(jobs.checkPhoto({}, "x")).rejects.toMatchObject({ status: 0 });
    const bad = client(scriptedFetch([done({ decision: "done", reason: "r", action: "a" })])).jobs;
    await expect(bad.checkPhoto({}, "x")).rejects.toMatchObject({ message: "The pan check returned an answer we could not read." });
  });
});
