import { useEffect, useId, useRef, useState } from "react";
import type { DragEvent } from "react";
import { ApiError, analyzeVideo, isAbort, messageOf } from "../lib/api";
import { checkVideoDuration, checkVideoFile, formatBytes, formatTime, readVideoDuration } from "../lib/media";
import { Link, useRouter } from "../lib/router";
import { useObjectUrl, useSession } from "../lib/session";
import "./upload5.css";

type Mode = "quick" | "speech" | "detailed" | "full";

type Phase =
  | { kind: "empty" }
  | { kind: "ready" }
  | { kind: "uploading"; sent: number; total: number }
  | { kind: "processing"; since: number }
  | { kind: "error"; message: string; status?: number };

/** Give up waiting for the browser to read a clip's length; the server re-checks it. */
const DURATION_WAIT_MS = 8000;

/** Extra guidance for the server's documented failure statuses. */
function hintFor(status?: number): string | null {
  switch (status) {
    case 0:
      return "Start the local API from the repository root with python server.py.";
    case 409:
      return "The server handles one recording at a time. Wait for the other one to finish, then try again.";
    case 413:
      return "Videos must be 200 MB or smaller.";
    case 415:
      return "Use an MP4, WebM or MOV file.";
    case 422:
      return "Try a shorter recording with less background noise.";
    case 503:
      return "Video processing isn’t set up on this computer yet. The sample still works.";
    default:
      return null;
  }
}

/**
 * Local analysis modes sent in X-Virasat-Mode.
 */
const DEFAULT_MODE = {
  value: "quick" as const,
  title: "Cooking notes",
  subtitle: "Notes + one action check",
  desc: "The cook’s words with timestamps. When a matching frame is available, Virasat checks one action in the video.",
};
const OTHER_MODES: { value: Exclude<Mode, "quick">; title: string; kind: "notes" | "recipe"; desc: string }[] = [
  {
    value: "speech",
    title: "Spoken notes only",
    kind: "notes",
    desc: "Only the transcript is used. Nothing is read from the picture.",
  },
  {
    value: "full",
    title: "Full recipe · experimental",
    kind: "recipe",
    desc: "Tries to build complete steps with “move on when” cues and a pan photo check, from the speech and at most one frame. It may miss steps. If it fails, Virasat falls back to spoken notes when it can.",
  },
  {
    value: "detailed",
    title: "Detailed notes",
    kind: "notes",
    desc: "Check up to three different steps against the video. This can take several minutes. You’ll still get spoken notes if time runs out.",
  },
];

const MODE_NAMES: Record<Mode, string> = {
  quick: DEFAULT_MODE.title,
  speech: OTHER_MODES[0].title,
  full: OTHER_MODES[1].title,
  detailed: OTHER_MODES[2].title,
};

/** Reads a clip's length from its own short-lived object URL. NaN when unknown. */
function measure(file: File): Promise<number> {
  const url = URL.createObjectURL(file);
  let timer = 0;
  const timeout = new Promise<number>((resolve) => {
    timer = window.setTimeout(() => resolve(Number.NaN), DURATION_WAIT_MS);
  });
  return Promise.race([readVideoDuration(url), timeout]).finally(() => {
    window.clearTimeout(timer);
    URL.revokeObjectURL(url);
  });
}

export function UploadPage() {
  const inputId = useId();
  const hintId = useId();
  const controller = useRef<AbortController | null>(null);
  /** The clip whose length is being read, with the pending result. */
  const check = useRef<{ file: File; length: Promise<number> } | null>(null);
  const current = useRef<File | null>(null);
  /** True while a click waits for the length check, so a double tap sends once. */
  const starting = useRef(false);
  const { setUpload } = useSession();
  const { navigate } = useRouter();
  const [mode, setMode] = useState<Mode>("quick");
  const [hindi, setHindi] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [duration, setDuration] = useState<number>(Number.NaN);
  const [measuring, setMeasuring] = useState(false);
  const [phase, setPhase] = useState<Phase>({ kind: "empty" });
  const [now, setNow] = useState(() => Date.now());
  const [dragging, setDragging] = useState(false);
  const preview = useObjectUrl(file);

  useEffect(
    () => () => {
      current.current = null;
      controller.current?.abort();
    },
    [],
  );

  // Elapsed-time clock while the server works. It reports nothing else.
  useEffect(() => {
    if (phase.kind !== "processing") return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [phase.kind]);

  const choose = (next: File | undefined) => {
    if (!next) return;
    controller.current?.abort();
    const problem = checkVideoFile(next);
    if (problem) {
      current.current = null;
      check.current = null;
      setFile(null);
      setMeasuring(false);
      setDuration(Number.NaN);
      setPhase({ kind: "error", message: problem });
      return;
    }
    current.current = next;
    const length = measure(next);
    check.current = { file: next, length };
    setFile(next);
    setDuration(Number.NaN);
    setMeasuring(true);
    setPhase({ kind: "ready" });
    void length.then((d) => {
      // A replaced clip's late answer must not touch the new clip's state.
      if (current.current !== next) return;
      setDuration(d);
      setMeasuring(false);
      const tooLong = checkVideoDuration(d);
      if (tooLong) setPhase({ kind: "error", message: tooLong });
    });
  };

  const start = async () => {
    const chosen = file;
    if (!chosen || starting.current) return;
    starting.current = true;
    let length: number;
    try {
      // If the length is still being read, wait for it rather than sending blind.
      length = check.current?.file === chosen ? await check.current.length : duration;
    } finally {
      starting.current = false;
    }
    if (current.current !== chosen) return; // replaced while waiting: never send the old clip
    if (checkVideoDuration(length)) return; // the length handler shows the error
    controller.current = new AbortController();
    setPhase({ kind: "uploading", sent: 0, total: chosen.size });
    try {
      const recipe = await analyzeVideo(chosen, {
        mode,
        hindi,
        signal: controller.current.signal,
        onUploadProgress: (sent, total) => setPhase({ kind: "uploading", sent, total }),
        onUploaded: () => {
          setNow(Date.now());
          setPhase({ kind: "processing", since: Date.now() });
        },
      });
      if (current.current !== chosen) return;
      setUpload({ recipe, file: chosen });
      navigate("/recipe");
    } catch (err) {
      if (current.current !== chosen) return;
      if (isAbort(err)) {
        setPhase({ kind: "ready" });
        return;
      }
      setPhase({
        kind: "error",
        message: messageOf(err),
        status: err instanceof ApiError ? err.status : undefined,
      });
    }
  };

  const cancel = () => controller.current?.abort();

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files?.[0]);
  };

  const busy = phase.kind === "uploading" || phase.kind === "processing";
  const tooLong = checkVideoDuration(duration) !== null;
  const hint = phase.kind === "error" ? hintFor(phase.status) : null;
  const makes = mode === "full" ? "a full recipe (experimental)" : "cooking notes, not a complete recipe";

  return (
    <div className="wrap upload5">
      <header className="upload5__intro">
        <p className="eyebrow">Upload your video</p>
        <h1 className="h1">Turn a cooking video into notes.</h1>
        <p className="upload5__lede">Every note links back to the moment the cook said it.</p>
        <p className="upload5__limits">MP4, WebM or MOV · up to 5 minutes · up to 200 MB</p>
      </header>

      <section className="upload5__panel" aria-label="Upload">
        <div
          className={`upload5__drop ${dragging ? "is-dragging" : ""} ${file ? "has-file" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            if (!busy) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={busy ? (e) => e.preventDefault() : onDrop}
        >
          <p className="upload5__step">
            <span aria-hidden="true">1</span> Choose a clip
          </p>
          {preview && file ? (
            <div className="upload5__file">
              <video src={preview} controls playsInline preload="metadata" className="video" />
              <p className="upload5__meta">
                <strong>{file.name}</strong>
                <span>
                  {formatBytes(file.size)}
                  {Number.isFinite(duration) && ` · ${formatTime(duration)}`}
                  {measuring && " · checking length…"}
                </span>
              </p>
            </div>
          ) : (
            <p className="upload5__empty">Drop a video here, or choose one from your device.</p>
          )}
          <input
            id={inputId}
            type="file"
            accept="video/mp4,video/webm,video/quicktime"
            className="visually-hidden"
            disabled={busy}
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <label
            htmlFor={inputId}
            className={`btn ${file ? "btn--secondary" : "btn--primary btn--lg"} upload5__choose ${busy ? "is-disabled" : ""}`}
            aria-disabled={busy}
          >
            {file ? "Choose a different video" : "Choose a video"}
          </label>
        </div>

        <label className="upload5__hindi">
          <input type="checkbox" disabled={busy} checked={hindi} onChange={e => setHindi(e.target.checked)} />
          <span>Hindi or Hinglish narration <span lang="hi">· हिन्दी</span>
            <small>Listen in short sections. This can take several minutes. Leave unchecked for automatic detection.</small>
          </span>
        </label>
        <fieldset className="upload5__modes" disabled={busy}>
          <legend>What should Virasat make?</legend>
          <p className="upload5__difference">
            <strong>Notes</strong> keep the cook’s words with timestamps. A <strong>recipe</strong> adds steps, “move on
            when” cues and a pan photo check. Cooking notes and detailed notes can also read English measurements on screen.
          </p>
          <label className={`upload5__mode ${mode === "quick" ? "is-selected" : ""}`}>
            <input type="radio" name="mode" checked={mode === "quick"} onChange={() => setMode("quick")} />
            <span className="upload5__mode-body">
              <span className="upload5__mode-title">
                {DEFAULT_MODE.title} <span className="upload5__kind upload5__kind--notes">Notes</span>
              </span>
              <span className="upload5__mode-sub">{DEFAULT_MODE.subtitle} · suggested</span>
              <span className="upload5__mode-desc">{DEFAULT_MODE.desc}</span>
            </span>
          </label>

          <details className="upload5__more">
            <summary>
              Other options
              {mode !== "quick" && <span className="upload5__chosen"> · {MODE_NAMES[mode]} selected</span>}
            </summary>
            <div className="upload5__more-body">
              {OTHER_MODES.map((m) => (
                <label key={m.value} className={`upload5__mode ${mode === m.value ? "is-selected" : ""}`}>
                  <input type="radio" name="mode" checked={mode === m.value} onChange={() => setMode(m.value)} />
                  <span className="upload5__mode-body">
                    <span className="upload5__mode-title">
                      {m.title}{" "}
                      <span className={`upload5__kind upload5__kind--${m.kind}`}>
                        {m.kind === "notes" ? "Notes" : "Recipe"}
                      </span>
                    </span>
                    <span className="upload5__mode-desc">{m.desc}</span>
                  </span>
                </label>
              ))}
            </div>
          </details>
        </fieldset>

        <div className="upload5__status" aria-live="polite">
          {phase.kind === "uploading" && (
            <div className="progress-block">
              <p>
                Sending the video to the Virasat server on this computer: {formatBytes(phase.sent)} of{" "}
                {formatBytes(phase.total)}
              </p>
              <progress max={phase.total} value={phase.sent} aria-label="Upload progress" />
            </div>
          )}
          {phase.kind === "processing" && (
            <div className="progress-block">
              <p>
                <span className="spinner" aria-hidden="true" /> Processing locally. Elapsed{" "}
                {formatTime((now - phase.since) / 1000)}.
              </p>
              <p className="fineprint">
                The server doesn’t report progress while it works, so there is no estimate. Keep this tab open.
                Cancelling stops this page from waiting; the server may still finish the clip it started.
              </p>
            </div>
          )}
          {phase.kind === "error" && (
            <div className="alert" role="alert">
              <p>
                <strong>{phase.message}</strong>
              </p>
              {hint && <p>{hint}</p>}
            </div>
          )}
        </div>

        <div className="upload5__go">
          <p className="upload5__step">
            <span aria-hidden="true">2</span> Start
          </p>
          {busy ? (
            <button type="button" className="btn btn--secondary btn--lg upload5__action" onClick={cancel}>
              Cancel
            </button>
          ) : (
            <button
              type="button"
              className="btn btn--primary btn--lg upload5__action"
              onClick={start}
              disabled={!file || tooLong}
              aria-describedby={hintId}
            >
              {phase.kind === "error" && file && !tooLong ? "Try again" : "Analyse video"}
            </button>
          )}
          <p id={hintId} className="upload5__makes">
            {file ? `You’ll get ${makes}.` : "Choose a video first."}
          </p>
        </div>

        <p className="upload5__privacy">
          The video stays on this computer. It goes only to the local Virasat server, which deletes its working copy
          when it finishes. No account is needed.
        </p>
      </section>

      <aside className="upload5__aside" aria-label="Tips">
        <ul className="upload5__tips">
          <li>Keep the pan in frame when the cook says things like “jab aisa ho jaaye”.</li>
          <li>Hindi, English and Hinglish are fine.</li>
          <li>Only upload a recording you have permission to use.</li>
        </ul>
        <Link to="/recording" className="btn btn--quiet">
          See a finished example
        </Link>
      </aside>
    </div>
  );
}
