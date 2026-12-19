import { useEffect, useRef, useState } from "react";
import { PanIllustration } from "../illustrations/PanIllustration";
import type { PanState } from "../illustrations/PanIllustration";

const COPY: Record<PanState, { verdict: string; detail: string }> = {
  wet: {
    verdict: "Not yet. Keep stirring.",
    detail: "Milk rushes back into the trail and pools around the carrot shreds.",
  },
  ready: {
    verdict: "Now add the sugar.",
    detail: "The spatula leaves a clear strip of pan. No puddle forms.",
  },
};

const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** The landing page's first interaction: wet versus ready, by spatula trail. */
export function SugarDemo() {
  const [state, setState] = useState<PanState>("wet");
  const [progress, setProgress] = useState(100);
  const frame = useRef<number | null>(null);

  const stop = () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
  };

  const draw = () => {
    stop();
    if (prefersReducedMotion()) {
      setProgress(100);
      return;
    }
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / 1400);
      setProgress(Math.round((1 - (1 - t) * (1 - t)) * 100));
      frame.current = t < 1 ? requestAnimationFrame(tick) : null;
    };
    setProgress(0);
    frame.current = requestAnimationFrame(tick);
  };

  useEffect(() => stop, []);

  const choose = (next: PanState) => {
    setState(next);
    draw();
  };

  const copy = COPY[state];

  return (
    <figure className="sugar" aria-labelledby="sugar-q">
      <div className="sugar__head">
        <p className="eyebrow">Gajar ka halwa · Step 2</p>
        <h3 id="sugar-q" className="sugar__q">
          “When do I add the sugar?”
        </h3>
      </div>

      <blockquote className="sugar__quote" lang="hi-Latn">
        <p>Jab aisa ho jaaye tab cheeni daalna.</p>
        <footer>
          <span lang="en">“Once it looks like this, add the sugar.”</span>
        </footer>
      </blockquote>

      <div
        className="seg"
        role="radiogroup"
        aria-label="Show the mixture"
        onKeyDown={(e) => {
          // Radio group keyboard pattern: arrows move the selection and focus.
          if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)) return;
          e.preventDefault();
          const next = state === "wet" ? "ready" : "wet";
          choose(next);
          e.currentTarget.querySelector<HTMLButtonElement>(`[data-value="${next}"]`)?.focus();
        }}
      >
        {(["wet", "ready"] as const).map((s) => (
          <button
            key={s}
            type="button"
            role="radio"
            data-value={s}
            tabIndex={state === s ? 0 : -1}
            aria-checked={state === s}
            className="seg__btn"
            onClick={() => choose(s)}
          >
            {s === "wet" ? "Too wet" : "Ready"}
          </button>
        ))}
      </div>

      <div className="sugar__stage">
        <div className="sugar__art">
          <PanIllustration state={state} progress={progress} className="sugar__svg" />
          <span className="tag tag--illus">Illustration</span>
        </div>

        <div className="sugar__controls">
          <label className="trail-range">
            <span>Draw the spatula through</span>
            <input
              type="range"
              min={0}
              max={100}
              value={progress}
              onChange={(e) => {
                stop();
                setProgress(Number(e.target.value));
              }}
              aria-valuetext={`${progress}% of the way across the pan`}
            />
          </label>

          <div className={`verdict verdict--${state}`} aria-live="polite">
            <strong>{copy.verdict}</strong>
            <span>{copy.detail}</span>
          </div>
          <button type="button" className="btn btn--quiet" onClick={draw}>
            Replay the stir
          </button>
        </div>
      </div>
    </figure>
  );
}
