/**
 * Sprint 12 opt-in client for host-side local jobs gated by a SAM local plan.
 *
 *   POST   /api/local-jobs/analyze  (raw video, XHR for upload progress)
 *   POST   /api/local-jobs/check    (JSON {step, jpeg})
 *   GET    /api/local-jobs/{id}     X-Virasat-Job-Key header
 *   DELETE /api/local-jobs/{id}     X-Virasat-Job-Key header
 *
 * This module imports nothing. api.ts injects its parsers and error type, so
 * there is no import cycle. The job key is kept in memory only: never in a URL,
 * browser storage or logs. A failed job is reported, never retried through the
 * synchronous routes, and no result is ever invented.
 */

export type JobStage = "uploading" | "planning" | "running";

export interface JobProgress {
  stage: JobStage;
  /** Seconds since the server accepted the job (0 while uploading). */
  elapsed: number;
}

export interface PollLimits {
  firstMs: number;
  maxMs: number;
  factor: number;
  /** Total time spent polling before the client gives up and cancels. */
  maxWaitMs: number;
  maxPolls: number;
  /** Consecutive network failures tolerated while polling. */
  maxNetworkErrors: number;
}

export const DEFAULT_POLL: PollLimits = {
  firstMs: 500,
  maxMs: 3000,
  factor: 1.5,
  maxWaitMs: 20 * 60 * 1000,
  maxPolls: 1200,
  maxNetworkErrors: 3,
};

export interface JobClientOptions<R, C> {
  /** Use jobsEnabled(import.meta.env). False keeps the current synchronous behaviour. */
  enabled: boolean;
  parseRecipe: (data: unknown) => R;
  parseCheck: (data: unknown) => C;
  makeError: (message: string, status: number) => Error;
  fetch?: typeof fetch;
  createXhr?: () => XMLHttpRequest;
  sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
  now?: () => number;
  poll?: Partial<PollLimits>;
}

export interface JobAnalyzeHandlers {
  hindi?: boolean;
  mode?: "quick" | "speech" | "detailed" | "full";
  /** Duration read from the file's metadata, if known. Sent as a bounded hint. */
  seconds?: number;
  onUploadProgress?: (sent: number, total: number) => void;
  onUploaded?: () => void;
  onProgress?: (progress: JobProgress) => void;
  signal?: AbortSignal;
}

export interface JobCheckHandlers {
  onProgress?: (progress: JobProgress) => void;
  signal?: AbortSignal;
}

export interface JobClient<R, C> {
  readonly enabled: boolean;
  analyzeVideo(file: Blob, handlers?: JobAnalyzeHandlers): Promise<R>;
  checkPhoto(step: unknown, jpeg: string, handlers?: JobCheckHandlers): Promise<C>;
}

export const JOB_BASE = "/api/local-jobs/";
export const KEY_HEADER = "X-Virasat-Job-Key";
const MAX_CHECK_BYTES = 8 * 1024 * 1024;
const JOB_ID = /^[A-Za-z0-9_-]{22}$/;
const JOB_KEY = /^[A-Za-z0-9_-]{43}$/;
const UNREACHABLE = "Could not reach the local Virasat server. Is server.py running?";

/** True only in a local (non-pages) build with VITE_VIRASAT_SAM_JOBS=1. */
export function jobsEnabled(env: { MODE?: string; VITE_VIRASAT_SAM_JOBS?: string }): boolean {
  return env.MODE !== "pages" && env.VITE_VIRASAT_SAM_JOBS === "1";
}

const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);
const isText = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0;
const abortError = () => new DOMException("Upload cancelled", "AbortError");
const isAbort = (err: unknown) => err instanceof DOMException && err.name === "AbortError";

/** Same wording as api.ts so both paths show identical messages. */
function errorText(status: number, body: unknown): string {
  if (isObject(body) && isText(body.error)) return body.error.slice(0, 300);
  if (status === 502 || status === 504) return "The local Virasat server is not responding.";
  return `The server answered with status ${status}.`;
}

function defaultSleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(abortError());
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", stop);
      resolve();
    }, ms);
    const stop = () => {
      clearTimeout(timer);
      reject(abortError());
    };
    signal?.addEventListener("abort", stop, { once: true });
  });
}

interface Accepted {
  id: string;
  key: string;
}

export function createJobClient<R, C>(options: JobClientOptions<R, C>): JobClient<R, C> {
  const limits: PollLimits = { ...DEFAULT_POLL, ...options.poll };
  const doFetch = options.fetch ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const createXhr = options.createXhr ?? (() => new XMLHttpRequest());
  const sleep = options.sleep ?? defaultSleep;
  const now = options.now ?? (() => Date.now());
  const fail = options.makeError;

  function accepted(status: number, body: unknown): Accepted {
    if (status < 200 || status >= 300) throw fail(errorText(status, body), status);
    if (status !== 202 || !isObject(body) || typeof body.id !== "string" || typeof body.key !== "string" ||
        !JOB_ID.test(body.id) || !JOB_KEY.test(body.key)) {
      throw fail("The local job could not be started.", status);
    }
    return { id: body.id, key: body.key };
  }

  function headers(job: Accepted): Record<string, string> {
    return { "X-Virasat": "1", [KEY_HEADER]: job.key };
  }

  /** Best effort. Cancels a running job or removes a finished record. */
  function release(job: Accepted): void {
    try {
      void doFetch(JOB_BASE + job.id, {
        method: "DELETE", headers: headers(job), cache: "no-store", credentials: "same-origin", keepalive: true,
      }).catch(() => undefined);
    } catch {
      /* ignored: the server also expires abandoned jobs */
    }
  }

  async function poll(job: Accepted, signal: AbortSignal | undefined, onProgress?: (p: JobProgress) => void) {
    const started = now();
    let delay = limits.firstMs;
    let polls = 0;
    let networkErrors = 0;
    try {
      for (;;) {
        if (polls >= limits.maxPolls || now() - started >= limits.maxWaitMs) {
          release(job);
          throw fail("Processing did not finish within the local time limit.", 504);
        }
        await sleep(delay, signal);
        polls += 1;
        let response: Response;
        try {
          response = await doFetch(JOB_BASE + job.id, {
            method: "GET", headers: headers(job), cache: "no-store", credentials: "same-origin", signal,
          });
        } catch (err) {
          if (isAbort(err) || signal?.aborted) throw abortError();
          networkErrors += 1;
          if (networkErrors >= limits.maxNetworkErrors) throw fail(UNREACHABLE, 0);
          delay = Math.min(limits.maxMs, delay * limits.factor);
          continue;
        }
        networkErrors = 0;
        let body: unknown = null;
        try {
          body = await response.json();
        } catch {
          body = null;
        }
        if (response.status === 429) {
          const after = Number(response.headers.get("Retry-After"));
          delay = Math.max(delay, Math.min(10, Number.isFinite(after) && after > 0 ? after : 1) * 1000);
          continue;
        }
        if (!response.ok) throw fail(errorText(response.status, body), response.status);
        if (!isObject(body) || body.id !== job.id || typeof body.status !== "string") {
          throw fail("The local job returned a status we could not read.", response.status);
        }
        const elapsed = typeof body.elapsed === "number" && Number.isFinite(body.elapsed) ? body.elapsed : 0;
        if (body.status === "planning" || body.status === "running") {
          onProgress?.({ stage: body.status, elapsed });
          delay = Math.min(limits.maxMs, delay * limits.factor);
          continue;
        }
        if (body.status === "done" && body.active === false && "result" in body) {
          release(job);
          return body.result;
        }
        if (body.status === "failed" || body.status === "timeout" || body.status === "cancelled") {
          const code = typeof body.code === "number" && Number.isInteger(body.code) ? body.code : 500;
          release(job);
          throw fail(errorText(code, body), code);
        }
        throw fail("The local job returned a status we could not read.", response.status);
      }
    } catch (err) {
      if (isAbort(err)) {
        release(job);
        throw abortError();
      }
      throw err;
    }
  }

  function upload(file: Blob, handlers: JobAnalyzeHandlers): Promise<Accepted> {
    return new Promise((resolve, reject) => {
      const xhr = createXhr();
      xhr.open("POST", JOB_BASE + "analyze");
      xhr.setRequestHeader("Content-Type", file.type);
      xhr.setRequestHeader("X-Virasat", "1");
      xhr.setRequestHeader("X-Virasat-Mode", handlers.mode ?? "quick");
      if (handlers.hindi) xhr.setRequestHeader("X-Virasat-Language", "hi");
      const s = handlers.seconds;
      if (typeof s === "number" && Number.isFinite(s) && s > 0 && s <= 300) {
        xhr.setRequestHeader("X-Virasat-Duration", s.toFixed(1));
      }
      xhr.responseType = "text";
      xhr.timeout = 0;
      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable) handlers.onUploadProgress?.(e.loaded, e.total);
      };
      xhr.upload.onload = () => handlers.onUploaded?.();
      xhr.onload = () => {
        let body: unknown = null;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          body = null;
        }
        try {
          resolve(accepted(xhr.status, body));
        } catch (err) {
          reject(err);
        }
      };
      xhr.onerror = () => reject(fail(UNREACHABLE, 0));
      xhr.onabort = () => reject(abortError());
      if (handlers.signal) {
        if (handlers.signal.aborted) return reject(abortError());
        handlers.signal.addEventListener("abort", () => xhr.abort(), { once: true });
      }
      handlers.onProgress?.({ stage: "uploading", elapsed: 0 });
      xhr.send(file);
    });
  }

  const off = () => Promise.reject(fail("Run Virasat locally with local jobs turned on.", 0));

  return {
    enabled: options.enabled,
    async analyzeVideo(file, handlers = {}) {
      if (!options.enabled) return off();
      const job = await upload(file, handlers);
      return options.parseRecipe(await poll(job, handlers.signal, handlers.onProgress));
    },
    async checkPhoto(step, jpeg, handlers = {}) {
      if (!options.enabled) return off();
      const body = JSON.stringify({ step, jpeg });
      if (new Blob([body]).size > MAX_CHECK_BYTES) {
        throw fail("This photo is too large to check. Try a smaller picture.", 413);
      }
      if (handlers.signal?.aborted) throw abortError();
      let response: Response;
      try {
        response = await doFetch(JOB_BASE + "check", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Virasat": "1" },
          body, cache: "no-store", credentials: "same-origin", signal: handlers.signal,
        });
      } catch (err) {
        if (isAbort(err)) throw err;
        throw fail(UNREACHABLE, 0);
      }
      let data: unknown = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }
      const job = accepted(response.status, data);
      return options.parseCheck(await poll(job, handlers.signal, handlers.onProgress));
    },
  };
}
