import { useEffect, useRef, useState } from "react";
import type { CheckResult, Step } from "../lib/api";
import { checkPhoto, isAbort, messageOf } from "../lib/api";
import { photoToJpegBase64 } from "../lib/media";
import { publicDemo } from "../lib/site";
import { CameraIcon } from "../illustrations/Spot";

interface Props {
  step: Step;
  /** Legacy fixtures have no live photo checks. */
  sample?: boolean;
  hasNext: boolean;
  onNext: () => void;
  /** Jump the recording to the step's evidence, when a recording exists. */
  onRewatch?: () => void;
}

type Status =
  | { kind: "idle" }
  | { kind: "working"; label: string }
  | { kind: "done"; result: CheckResult }
  | { kind: "error"; message: string; retry?: () => void };

const HEADLINES: Record<CheckResult["decision"], string> = {
  proceed: "Ready for the next step",
  continue: "Not yet. Keep going.",
  correct: "Something needs fixing",
  uncertain: "Can’t tell from this photo",
};

export function Checkpoint({ step, sample, hasNext, onNext, onRewatch }: Props) {
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [preview, setPreview] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  const cameraInput = useRef<HTMLInputElement>(null);
  const galleryInput = useRef<HTMLInputElement>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  // Cancel in-flight work and drop the preview when the step changes or unmounts.
  useEffect(() => {
    setStatus({ kind: "idle" });
    setPreview(null);
    return () => controller.current?.abort();
  }, [step.id]);

  // Release the preview's object URL when it is replaced or unmounted.
  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  useEffect(() => {
    if (status.kind === "done") resultRef.current?.focus();
  }, [status]);

  const fresh = () => {
    controller.current?.abort();
    controller.current = new AbortController();
    return controller.current.signal;
  };

  const send = async (jpeg: string) => {
    const signal = fresh();
    setStatus({ kind: "working", label: "Checking your photo against the cue…" });
    try {
      const result = await checkPhoto(step, jpeg, signal);
      setStatus({ kind: "done", result });
    } catch (err) {
      if (!isAbort(err)) setStatus({ kind: "error", message: messageOf(err), retry: () => send(jpeg) });
    }
  };

  const onPhoto = async (file: File | undefined) => {
    if (!file) return;
    setPreview(URL.createObjectURL(file));
    setStatus({ kind: "working", label: "Preparing the photo…" });
    let jpeg: string;
    try {
      jpeg = await photoToJpegBase64(file);
    } catch (err) {
      setStatus({ kind: "error", message: err instanceof Error ? err.message : "Could not read this photo." });
      return;
    }
    await send(jpeg);
  };

  const retake = () => {
    cameraInput.current?.click();
  };

  const busy = status.kind === "working";
  if (sample || publicDemo) {
    return (
      <section className="checkpoint" id="checkpoint">
        <h3 className="h3">Check your pan</h3>
        <p className="checkpoint__cue">{step.cue}</p>
        {publicDemo && <p className="fineprint">Photo checks require the local app. Ask the cook if you’re unsure.</p>}
      </section>
    );
  }

  return (
    <section className="checkpoint" aria-labelledby={`cp-${step.id}`} id="checkpoint">
      <div className="checkpoint__head">
        <p className="kicker">
          <CameraIcon className="icon" /> Checkpoint
        </p>
        <h3 id={`cp-${step.id}`} className="h3">
          Check your pan
        </h3>
        <p className="checkpoint__cue">
          <span className="muted">Look for:</span> {step.cue}
        </p>
      </div>

      <div className="checkpoint__capture">
        <div className="capture-row">
          <button type="button" className="btn btn--primary" onClick={() => cameraInput.current?.click()} disabled={busy}>
            <CameraIcon className="icon" /> Take a photo
          </button>
          <button type="button" className="btn btn--secondary" onClick={() => galleryInput.current?.click()} disabled={busy}>
            Choose a photo
          </button>
        </div>
        <input
          ref={cameraInput}
          type="file"
          accept="image/*"
          capture="environment"
          hidden
          data-testid="camera-input"
          onChange={(e) => {
            void onPhoto(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <input
          ref={galleryInput}
          type="file"
          accept="image/*"
          hidden
          data-testid="gallery-input"
          onChange={(e) => {
            void onPhoto(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        {preview && <img className="capture-preview" src={preview} alt="Your pan photo" />}
        <p className="fineprint">
          The photo is resized and sent with this step’s cue to the Virasat server on this computer. This page does
          not store it.
        </p>
      </div>

      <div className="checkpoint__status" aria-live="polite">
        {status.kind === "working" && (
          <p className="working">
            <span className="spinner" aria-hidden="true" /> {status.label}
          </p>
        )}
        {status.kind === "error" && (
          <div className="alert" role="alert">
            <p>{status.message}</p>
            {status.retry && (
              <button type="button" className="btn btn--secondary" onClick={status.retry}>
                Try again
              </button>
            )}
          </div>
        )}
      </div>

      {status.kind === "done" && (
        <div
          ref={resultRef}
          tabIndex={-1}
          className={`result result--${status.result.decision}`}
          data-decision={status.result.decision}
        >
          {status.result.decision === "correct" && <p className="kicker kicker--rescue">Cooking rescue</p>}
          <h4 className="result__title">{HEADLINES[status.result.decision]}</h4>
          <dl className="result__body">
            <div>
              <dt>What the photo shows</dt>
              <dd>{status.result.reason}</dd>
            </div>
            <div>
              <dt>{status.result.decision === "correct" ? "Do this now" : "What to do"}</dt>
              <dd>{status.result.action}</dd>
            </div>
          </dl>
          <div className="result__actions">
            {status.result.decision === "proceed" &&
              (hasNext ? (
                <button type="button" className="btn btn--primary" onClick={onNext}>
                  Go to next step
                </button>
              ) : (
                <p className="muted">This is the last step.</p>
              ))}
            {status.result.decision !== "proceed" && (
              <button type="button" className="btn btn--primary" onClick={retake}>
                {status.result.decision === "uncertain"
                    ? "Retake the photo"
                    : "I’ve done that, check again"}
              </button>
            )}
            {status.result.decision !== "proceed" && onRewatch && (
              <button type="button" className="btn btn--secondary" onClick={onRewatch}>
                Watch how the cook did it
              </button>
            )}
          </div>
        </div>
      )}

      <p className="fineprint">A second opinion from one photo. It can't tell you food is cooked through or safe.</p>
    </section>
  );
}
