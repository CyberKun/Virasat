/**
 * Client for the local Virasat API (server.py). The routes and shapes here
 * mirror WORK.md section A exactly; no other endpoints are used.
 */

export type EvidenceSource = "speech" | "visual";

export interface Evidence {
  source: EvidenceSource;
  /** Seconds from the start of the recording. */
  at: number;
  text: string;
}

export interface Step {
  id: string;
  instruction: string;
  cue: string;
  evidence: Evidence[];
  question?: string;
}

export interface Recipe {
  draft?: "speech" | "matched" | "vision-unavailable";
  title: string;
  sample: boolean;
  steps: Step[];
}

export type Decision = "continue" | "proceed" | "correct" | "uncertain";

export interface CheckResult {
  decision: Decision;
  reason: string;
  action: string;
}

export type SampleCheck = "wet" | "ready" | "dry" | "blur";

export const VIDEO_TYPES = ["video/mp4", "video/webm", "video/quicktime"] as const;
export const MAX_VIDEO_BYTES = 200 * 1024 * 1024;
export const MAX_VIDEO_SECONDS = 300;
export const MAX_CHECK_BYTES = 8 * 1024 * 1024;

const DECISIONS: readonly Decision[] = ["continue", "proceed", "correct", "uncertain"];

export class ApiError extends Error {
  /** HTTP status, or 0 when the request never reached the server. */
  readonly status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const isText = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0;
const isObject = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

/** Shape check so a malformed response shows an error instead of a broken page. */
export function parseRecipe(data: unknown): Recipe {
  const bad = () => new ApiError("The recipe returned by the server was incomplete.", 200);
  if (!isObject(data) || !isText(data.title) || typeof data.sample !== "boolean") throw bad();
  if (!Array.isArray(data.steps) || data.steps.length === 0) throw bad();
  const steps = data.steps.map((raw): Step => {
    if (!isObject(raw) || !isText(raw.id) || !isText(raw.instruction) || !isText(raw.cue)) throw bad();
    if (!Array.isArray(raw.evidence) || raw.evidence.length === 0) throw bad();
    const evidence = raw.evidence.map((ev): Evidence => {
      if (!isObject(ev) || !isText(ev.text)) throw bad();
      if (ev.source !== "speech" && ev.source !== "visual") throw bad();
      if (typeof ev.at !== "number" || !Number.isFinite(ev.at) || ev.at < 0) throw bad();
      return { source: ev.source, at: ev.at, text: ev.text };
    });
    const step: Step = { id: raw.id, instruction: raw.instruction, cue: raw.cue, evidence };
    if (isText(raw.question)) step.question = raw.question;
    return step;
  });
  const draft = data.draft;
  if (draft !== undefined && draft !== "speech" && draft !== "matched" && draft !== "vision-unavailable") throw bad();
  return { title: data.title, sample: data.sample, steps, draft };
}

export function parseCheck(data: unknown): CheckResult {
  if (
    !isObject(data) ||
    !DECISIONS.includes(data.decision as Decision) ||
    !isText(data.reason) ||
    !isText(data.action)
  ) {
    throw new ApiError("The pan check returned an answer we could not read.", 200);
  }
  return { decision: data.decision as Decision, reason: data.reason, action: data.action };
}

function errorText(status: number, body: unknown): string {
  if (isObject(body) && isText(body.error)) return body.error;
  if (status === 502 || status === 504) return "The local Virasat server is not responding.";
  return `The server answered with status ${status}.`;
}

async function request(path: string, init: RequestInit = {}): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, cache: "no-store" });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError("Could not reach the local Virasat server. Is server.py running?", 0);
  }
  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  if (!response.ok) throw new ApiError(errorText(response.status, body), response.status);
  return body;
}

export async function getDemo(signal?: AbortSignal): Promise<Recipe> {
  return parseRecipe(await request("/api/demo", { signal }));
}

export async function getSampleCheck(kind: SampleCheck, signal?: AbortSignal): Promise<CheckResult> {
  return parseCheck(await request(`/api/demo/${kind}`, { signal }));
}

export async function checkPhoto(step: Step, jpeg: string, signal?: AbortSignal): Promise<CheckResult> {
  const body = JSON.stringify({ step, jpeg });
  if (new Blob([body]).size > MAX_CHECK_BYTES) {
    throw new ApiError("This photo is too large to check. Try a smaller picture.", 413);
  }
  return parseCheck(
    await request("/api/check", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Virasat": "1" },
      body,
      signal,
    }),
  );
}

export interface AnalyzeHandlers {
  mode?: "quick" | "speech" | "full";
  /** Real bytes sent so far, from the browser's upload events. */
  onUploadProgress?: (sent: number, total: number) => void;
  /** Called once the whole file has been sent and the server is working. */
  onUploaded?: () => void;
  signal?: AbortSignal;
}

/**
 * Sends the raw video file. Uses XMLHttpRequest because fetch cannot report
 * upload progress. The server answers only after processing finishes.
 */
export function analyzeVideo(file: File, handlers: AnalyzeHandlers = {}): Promise<Recipe> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/analyze");
    xhr.setRequestHeader("Content-Type", file.type);
    xhr.setRequestHeader("X-Virasat", "1");
    xhr.setRequestHeader("X-Virasat-Mode", handlers.mode ?? "quick");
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
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(new ApiError(errorText(xhr.status, body), xhr.status));
        return;
      }
      try {
        resolve(parseRecipe(body));
      } catch (err) {
        reject(err);
      }
    };
    xhr.onerror = () =>
      reject(new ApiError("Could not reach the local Virasat server. Is server.py running?", 0));
    xhr.onabort = () => reject(new DOMException("Upload cancelled", "AbortError"));

    if (handlers.signal) {
      if (handlers.signal.aborted) {
        reject(new DOMException("Upload cancelled", "AbortError"));
        return;
      }
      handlers.signal.addEventListener("abort", () => xhr.abort(), { once: true });
    }
    xhr.send(file);
  });
}

export const isAbort = (err: unknown) => err instanceof DOMException && err.name === "AbortError";

export function messageOf(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  return "Something unexpected went wrong.";
}
