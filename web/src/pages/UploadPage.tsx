import { useEffect, useId, useRef, useState } from "react";
import type { DragEvent } from "react";
import { ApiError, MAX_VIDEO_BYTES, MAX_VIDEO_SECONDS, VIDEO_TYPES, analyzeVideo, isAbort, messageOf } from "../lib/api";
import { checkVideoDuration, checkVideoFile, formatBytes, formatTime, readVideoDuration } from "../lib/media";
import { useRouter } from "../lib/router";
import { useObjectUrl, useSession } from "../lib/session";
import { AlertMark, SteamingPot, UploadArt } from "./UploadArt";
import "./upload5.css";

type Mode = "quick" | "speech" | "detailed" | "full";

type Phase =
  | { kind: "empty" }
  | { kind: "ready" }
  | { kind: "uploading"; sent: number; total: number }
  | { kind: "processing"; since: number }
  | { kind: "error"; title: string; message: string; status?: number };

/** Give up waiting for the browser to read a clip's length; the server re-checks it. */
const DURATION_WAIT_MS = 8000;
const LIMITS = `MP4, WebM or MOV · up to ${MAX_VIDEO_SECONDS / 60} minutes · up to ${MAX_VIDEO_BYTES / 1024 ** 2} MB`;

/** A short title and next step for each failure the server documents. */
function serverError(status?: number): { title: string; hint: string | null } {
  switch (status) {
    case 0:
      return { title: "Virasat’s local server isn’t reachable",
        hint: "Make sure it is running on this computer (python server.py from the project folder), then try again." };
    case 409:
      return { title: "Another video is still processing",
        hint: "The server handles one recording at a time. Wait for the other one to finish, then try again." };
    case 413:
      return { title: "This video is too large", hint: "Videos must be 200 MB or smaller. Trim or compress it and choose it again." };
    case 415:
      return { title: "This file type isn’t supported", hint: "Use an MP4, WebM or MOV file." };
    case 422:
      return { title: "Virasat couldn’t make a recipe from this video",
        hint: "This can happen when the video has no audio, the speech is hard to hear, or the file is damaged. Try a clip with clear narration." };
    case 503:
      return { title: "Processing isn’t available right now",
        hint: "Video processing isn’t set up on this computer yet. Check the local setup, then try again." };
    default:
      return { title: "Processing failed", hint: "Try again. If it keeps failing, try a shorter clip." };
  }
}

/** Which client-side check rejected the file, as a short title. */
function fileErrorTitle(file: File): string {
  if (!(VIDEO_TYPES as readonly string[]).includes(file.type)) return "This file type isn’t supported";
  if (file.size === 0) return "This file is empty";
  return "This video is too large";
}

/** Local analysis modes sent in X-Virasat-Mode. */
const DEFAULT_MODE = {
  value: "quick" as const,
  title: "Cooking notes",
  subtitle: "Notes + one action check",
  desc: "Turns what the cook says into timestamped notes, and checks one step against a frame of the video when it can.",
};
const OTHER_MODES: { value: Exclude<Mode, "quick">; title: string; kind: "notes" | "recipe"; desc: string }[] = [
  {
    value: "speech",
    title: "Spoken notes only",
    kind: "notes",
    desc: "Uses only what the cook says. Nothing is read from the picture.",
  },
  {
    value: "full",
    title: "Full recipe · experimental",
    kind: "recipe",
    desc: "Tries to write complete steps with “move on when” cues and a pan photo check, from the speech and at most one frame. It may miss steps. If it fails, you get spoken notes when possible.",
  },
  {
    value: "detailed",
    title: "Detailed notes",
    kind: "notes",
    desc: "Checks up to three steps against the video. This takes longer. You still get spoken notes if time runs out.",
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
  const limitsId = useId();
  const controller = useRef<AbortController | null>(null);
  /** The clip whose length is being read, with the pending result. */
  const check = useRef<{ file: File; length: Promise<number> } | null>(null);
  const current = useRef<File | null>(null);
  /** True while a click waits for the length check, so a double tap sends once. */
  const starting = useRef(false);
  const action = useRef<HTMLButtonElement>(null);
  const { setUpload } = useSession();
  const { navigate } = useRouter();
  const [mode, setMode] = useState<Mode>("quick");
  const [hindi, setHindi] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [duration, setDuration] = useState<number>(Number.NaN);
  const [measuring, setMeasuring] = useState(false);
  const [waiting, setWaiting] = useState(false);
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

  const busy = phase.kind === "uploading" || phase.kind === "processing";

  // The Create/Cancel button swaps in place; keep keyboard focus on it.
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current !== busy && document.activeElement === document.body) action.current?.focus();
    wasBusy.current = busy;
  }, [busy]);

  const reset = () => {
    current.current = null;
    check.current = null;
    setFile(null);
    setMeasuring(false);
    setWaiting(false);
    setDuration(Number.NaN);
  };

  const choose = (next: File | undefined) => {
    if (!next || busy) return;
    controller.current?.abort();
    const problem = checkVideoFile(next);
    if (problem) {
      reset();
      setPhase({ kind: "error", title: fileErrorTitle(next), message: problem });
      return;
    }
    current.current = next;
    const length = measure(next);
    check.current = { file: next, length };
    setFile(next);
    setDuration(Number.NaN);
    setMeasuring(true);
    setWaiting(false);
    setPhase({ kind: "ready" });
    void length.then((d) => {
      // A replaced clip's late answer must not touch the new clip's state.
      if (current.current !== next) return;
      setDuration(d);
      setMeasuring(false);
      const tooLong = checkVideoDuration(d);
      if (tooLong) setPhase({ kind: "error", title: "This video is too long", message: tooLong });
    });
  };

  const remove = () => {
    if (busy) return;
    reset();
    setPhase({ kind: "empty" });
  };

  const start = async () => {
    const chosen = file;
    if (!chosen || starting.current || busy) return;
    starting.current = true;
    setWaiting(true);
    let length: number;
    try {
      // If the length is still being read, wait for it rather than sending blind.
      length = check.current?.file === chosen ? await check.current.length : duration;
    } finally {
      starting.current = false;
      if (current.current === chosen) setWaiting(false);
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
      const status = err instanceof ApiError ? err.status : undefined;
      setPhase({ kind: "error", title: serverError(status).title, message: messageOf(err), status });
    }
  };

  const cancel = () => controller.current?.abort();

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    choose(e.dataTransfer.files?.[0]);
  };

  const tooLong = checkVideoDuration(duration) !== null;
  const hint = phase.kind === "error" ? (phase.status === undefined ? null : serverError(phase.status).hint) : null;
  const makes = mode === "full" ? "a full recipe (experimental)" : "cooking notes, not a complete recipe";
  const announce =
    phase.kind === "uploading" ? "Uploading your video."
      : phase.kind === "processing" ? "Upload complete. Processing on this computer."
        : waiting ? "Checking the video length before sending."
          : file && phase.kind === "ready" ? `${file.name} selected.` : "";

  return (
    <div className="wrap upload5">
      <header className="upload5__intro">
        <h1 className="upload5__title">Create a recipe</h1>
        <p className="upload5__lede">
          Upload a cooking video in Hindi, English or Hinglish. Virasat turns what the cook says and shows into
          steps you can follow, edit and save. Every step links back to its moment in the video.
        </p>
      </header>

      <p className="visually-hidden" role="status">{announce}</p>

      <section className={`upload5__card ${file ? "upload5__card--file" : ""}`} aria-label="Upload">
        <div
          className={`upload5__drop ${dragging ? "is-dragging" : ""} ${file ? "has-file" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            if (!busy) setDragging(true);
          }}
          onDragLeave={(e) => {
            // Moving over a child fires dragleave on the parent; only clear when the pointer really leaves.
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
          }}
          onDrop={busy ? (e) => e.preventDefault() : onDrop}
        >
          {preview && file ? (
            <div className="upload5__file">
              <video src={preview} controls playsInline preload="metadata" className="upload5__preview"
                aria-label={`Preview of ${file.name}`} />
              <div className="upload5__meta">
                <p className="upload5__name">{file.name}</p>
                <p className="upload5__facts">
                  {formatBytes(file.size)}
                  {Number.isFinite(duration) && ` · ${formatTime(duration)}`}
                  {measuring && " · checking length…"}
                </p>
              </div>
            </div>
          ) : (
            <div className="upload5__empty">
              <UploadArt className="upload5__icon" />
              <p className="upload5__empty-title">
                {dragging ? "Release to add your video" : "Drop a cooking video here"}
              </p>
              <p className="upload5__empty-sub">or choose one from your device</p>
            </div>
          )}
          <input
            id={inputId}
            type="file"
            accept="video/mp4,video/webm,video/quicktime"
            className="visually-hidden"
            disabled={busy}
            aria-describedby={limitsId}
            onChange={(e) => {
              choose(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <div className="upload5__file-actions">
            <label
              htmlFor={inputId}
              className={`btn ${file ? "btn--secondary" : "btn--primary btn--lg"} upload5__choose ${busy ? "is-disabled" : ""}`}
              aria-disabled={busy}
            >
              {file ? "Replace video" : "Choose a video"}
            </label>
            {file && (
              <button type="button" className="btn btn--quiet upload5__remove" onClick={remove} disabled={busy}>
                Remove video
              </button>
            )}
          </div>
          <p id={limitsId} className="upload5__limits">{LIMITS}</p>
        </div>

        <div className="upload5__settings">
          <label className="upload5__hindi">
            <input type="checkbox" disabled={busy} checked={hindi} onChange={(e) => setHindi(e.target.checked)} />
            <span>
              Hindi or Hinglish narration <span lang="hi">· हिन्दी</span>
              <small>Listens in short sections, which can take several minutes. Leave unchecked to detect the language automatically.</small>
            </span>
          </label>

          <fieldset className="upload5__modes" disabled={busy}>
            <legend>What should Virasat make?</legend>
            <p className="upload5__difference">
              Notes keep the cook’s words with timestamps. A recipe adds steps, “move on when” cues and a pan photo
              check. Both can capture measurements shown repeatedly in English on screen.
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
        </div>

        {phase.kind === "uploading" && (
          <div className="upload5__progress">
            <p className="upload5__progress-title">Uploading to Virasat on this computer</p>
            <progress max={phase.total} value={phase.sent} aria-label="Upload progress" />
            <p className="upload5__progress-facts">
              {formatBytes(phase.sent)} of {formatBytes(phase.total)}
              {phase.total > 0 && ` · ${Math.floor((phase.sent / phase.total) * 100)}%`}
            </p>
          </div>
        )}
        {phase.kind === "processing" && (
          <div className="upload5__progress upload5__progress--cooking">
            <SteamingPot className="upload5__pot" />
            <div className="upload5__progress-body">
              <p className="upload5__progress-title">Your recipe is cooking</p>
              <div className="upload5__working" role="progressbar" aria-label="Processing" />
              <p className="upload5__progress-facts">
                Elapsed <span role="timer">{formatTime((now - phase.since) / 1000)}</span>
              </p>
              <p className="upload5__fine">
                The upload is done and the video is being processed on this computer. The server doesn’t report
                progress, so there is no estimate. On our test laptop a recipe has usually taken two to three minutes;
                detailed notes and Hindi narration can take several minutes. Keep this tab open. Cancelling stops this
                page from waiting; the server may still finish the clip it started.
              </p>
            </div>
          </div>
        )}
        {phase.kind === "error" && (
          <div className="upload5__alert" role="alert">
            <AlertMark className="upload5__alert-mark" />
            <div className="upload5__alert-body">
              <p className="upload5__alert-title">{phase.title}</p>
              <p>{phase.message}</p>
              {hint && <p className="upload5__alert-next"><strong>What to do:</strong> {hint}</p>}
              {!file && <p className="upload5__alert-next">Choose another video to continue.</p>}
            </div>
          </div>
        )}

        <div className="upload5__go">
          {busy ? (
            <button ref={action} type="button" className="btn btn--secondary btn--lg upload5__action" onClick={cancel}>
              Cancel
            </button>
          ) : (
            <button
              ref={action}
              type="button"
              className="btn btn--primary btn--lg upload5__action"
              onClick={start}
              disabled={!file || tooLong || waiting}
              aria-describedby={hintId}
            >
              {phase.kind === "error" && file && !tooLong ? "Try again" : "Create recipe"}
            </button>
          )}
          <p id={hintId} className="upload5__makes">
            {file ? `You’ll get ${makes}.` : "Choose a video first."}
          </p>
        </div>

        <p className="upload5__privacy">
          <strong>Private by design.</strong> The video stays on this computer. It goes only to the local Virasat
          server, which deletes its working copy when it finishes. No account is needed.
        </p>
      </section>

      <aside className="upload5__tips" aria-label="Tips for a good result">
        <h2 className="upload5__tips-title">For the best result</h2>
        <ul>
          <li>Choose a video where the cook explains each step out loud.</li>
          <li>Keep the pan in frame when the cook describes how it should look.</li>
          <li>Only upload a recording you have permission to use.</li>
        </ul>
      </aside>
    </div>
  );
}
