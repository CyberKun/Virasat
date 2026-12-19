import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { PointerEvent, ReactNode } from "react";
import type { Recipe } from "../lib/api";
import type { FamilyEntry } from "../lib/family";
import { formatTime } from "../lib/media";
import { Checkpoint } from "./Checkpoint";
import { EvidenceDrawer, SourceBadge } from "./Evidence";
import { QuestionNote } from "./QuestionNote";
import "./reader5.css";
import { PanIllustration } from "../illustrations/PanIllustration";
import { Link } from "../lib/router";

function Watch({ at }: { at: number }) {
  return <a className="winter-watch" href={`https://www.youtube.com/watch?v=Itmgm80jDJA&t=${Math.floor(at)}s`}
    target="_blank" rel="noopener noreferrer">YouTube · {formatTime(at)} ↗</a>;
}

/** The sample's example check answers (contracts/checks.json) describe this step's cue. */
export const SAMPLE_CHECK_STEP = "s2";
/** Longer clip timelines start collapsed behind a "Show all moments" button. */
export const MOMENTS_SHOWN = 8;

interface Props {
  winter?: boolean;
  family?: FamilyEntry;
  familyActions?: ReactNode;
  onNote?: (stepId: string, value: string) => void;
  onReviewAnswer?: () => void;
  recipe: Recipe;
  /** Video source: the bundled recording, or an upload's object URL owned by the caller. */
  videoUrl?: string;
  initialStepId?: string;
  /** Attribution shown under the player for the saved recording. */
  recordingCredit?: ReactNode;
  /** Scopes session notes to one clip so they never appear on another. */
  notesKey?: string;
  /** One line under the title saying what this is. */
  subtitle?: string;
}

type WakeLockLike = { release: () => Promise<void> };

/** Keeps the phone screen on in cook-along mode, where the browser allows it. */
function useWakeLock(active: boolean) {
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (!active) return;
    const wl = (navigator as Navigator & { wakeLock?: { request: (t: "screen") => Promise<WakeLockLike> } })
      .wakeLock;
    if (!wl) return;
    let lock: WakeLockLike | null = null;
    let cancelled = false;
    wl.request("screen")
      .then((l) => {
        if (cancelled) void l.release();
        else {
          lock = l;
          setHeld(true);
        }
      })
      .catch(() => setHeld(false));
    return () => {
      cancelled = true;
      setHeld(false);
      void lock?.release().catch(() => {});
    };
  }, [active]);
  return held;
}

const DRAFT_TEXT: Record<NonNullable<Recipe["draft"]>, string> = {
  "vision-unavailable": "Visual analysis failed. Your spoken notes are still here.",
  matched: "One step has matching video evidence.",
  speech: "These notes come from speech alone.",
};

const INTERACTIVE = "button, a, input, textarea, select, video, label";

export function RecipeView({ recipe, videoUrl, initialStepId, recordingCredit, notesKey, subtitle, winter,
  family, familyActions, onNote, onReviewAnswer }: Props) {
  const startIndex = Math.max(0, recipe.steps.findIndex((s) => s.id === initialStepId));
  const [index, setIndex] = useState(startIndex);
  const [cookAlong, setCookAlong] = useState(false);
  const [playerNote, setPlayerNote] = useState("");
  const [allMoments, setAllMoments] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const moved = useRef(false);
  /** Where the player should go for the current step; consumed after each change. */
  const target = useRef<number>(recipe.steps[startIndex].evidence[0].at);
  const swipe = useRef<{ x: number; y: number } | null>(null);
  const screenOn = useWakeLock(cookAlong);
  const scope = notesKey ?? recipe.title;
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (family) title.current?.focus();
  }, [family]);

  const step = recipe.steps[index];
  const speech = step.evidence.find(ev => ev.source === "speech" &&
    (step.questionAt === undefined || ev.at === step.questionAt));
  const edit = family?.edits.steps.find(item => item.stepId === step.id);
  const corrected = !!(edit?.instruction || edit?.cue);
  const before = family?.original.steps.find((s) => s.id === step.id);
  const total = recipe.steps.length;
  const matchedSteps = recipe.steps.filter(s => s.evidence.some(ev => ev.source === "visual")).length;
  const hasNext = index < total - 1;

  const go = useCallback(
    (next: number, at?: number) => {
      if (next < 0 || next >= total) return;
      moved.current = true;
      target.current = at ?? recipe.steps[next].evidence[0].at;
      setIndex(next);
    },
    [total, recipe.steps],
  );

  // On every step change: move focus to the new step, and move the player to
  // the step's evidence. A paused player stays paused; it just shows the moment.
  useEffect(() => {
    if (!moved.current) return;
    heading.current?.focus();
    const v = video.current;
    if (v) {
      v.currentTime = target.current;
      setPlayerNote(`Video moved to ${formatTime(target.current)} for step ${index + 1}.`);
    }
  }, [index]);

  // Arrow keys step through the recipe in cook-along mode.
  useEffect(() => {
    if (!cookAlong) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (t.closest("input, textarea, select, video")) return;
      if (e.key === "ArrowRight") go(index + 1);
      if (e.key === "ArrowLeft") go(index - 1);
      if (e.key === "Escape") setCookAlong(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [cookAlong, go, index]);

  // Horizontal swipe on the step card in cook-along mode (touch or pen).
  const onPointerDown = (e: PointerEvent) => {
    if (!cookAlong || e.pointerType === "mouse" || (e.target as HTMLElement).closest(INTERACTIVE)) return;
    swipe.current = { x: e.clientX, y: e.clientY };
  };
  const onPointerUp = (e: PointerEvent) => {
    const s = swipe.current;
    swipe.current = null;
    if (!s) return;
    const dx = e.clientX - s.x;
    if (Math.abs(dx) > 60 && Math.abs(e.clientY - s.y) < 50) go(index + (dx < 0 ? 1 : -1));
  };

  const play = (at: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = at;
    void v.play()?.catch(() => {});
    setPlayerNote(`Playing from ${formatTime(at)}.`);
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    v.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "nearest" });
  };

  // Every cited moment in the clip, in time order, for transcript-style access.
  const moments = useMemo(
    () =>
      recipe.steps
        .flatMap((s, i) => s.evidence.map((ev, j) => ({ ev, i, key: `${s.id}-${j}` })))
        .sort((a, b) => a.ev.at - b.ev.at),
    [recipe.steps],
  );

  const sampleCheckIndex = recipe.steps.findIndex((s) => s.id === SAMPLE_CHECK_STEP);
  const showCheckpoint = !corrected && !recipe.draft && (!recipe.sample || step.id === SAMPLE_CHECK_STEP);
  const hasVisual = step.evidence.some((e) => e.source === "visual");
  const hasSpoken = step.evidence.some((e) => e.source === "speech");
  const collapsible = moments.length > MOMENTS_SHOWN;
  const momentsOpen = !collapsible || allMoments;
  const cueLabel = edit?.cue ? "Family cue" : recipe.draft ? "What to check" : "Move on when";

  return (
    <div className={`recipe reader5 ${cookAlong ? "recipe--cook" : ""} ${videoUrl ? "recipe--video" : ""}`}>
      <header className="recipe__head wrap">
        <div className="recipe__titles">
          {recipe.sample ? (
            <p className="tag tag--sample">Illustrative sample · hand-written, not from a real recording</p>
          ) : (
            <p className="tag tag--real">
              {winter ? "Winter recipe · Hindi video analysed locally" : recordingCredit ? "Recorded example · processed in advance" : "From your video"}
            </p>
          )}
          <h1 ref={title} tabIndex={-1} className="recipe__title">{recipe.title}</h1>
          {subtitle && <p className="recipe__subtitle">{subtitle}</p>}
        </div>
        <div className="family-actions">
        {!cookAlong && familyActions}
        <button
          type="button"
          className={`btn ${cookAlong ? "btn--secondary" : "btn--forest"}`}
          aria-pressed={cookAlong}
          onClick={() => setCookAlong((c) => !c)}
        >
          {cookAlong ? "Leave cook along" : "Cook along"}
        </button>
        </div>
      </header>
      {family && !cookAlong && (
        <div className="wrap family-story">
          {family.edits.cook && <p><strong>From the kitchen of {family.edits.cook}</strong></p>}
          {family.edits.memory && <p className="serif">{family.edits.memory}</p>}
          {!videoUrl && !winter && <p className="fineprint">Only the text was saved. Timestamps refer to your original video.</p>}
        </div>
      )}

      {winter && !cookAlong && <div className="wrap"><p className="draft-note">
        <strong>When do I add sugar?</strong> Check the milk at step 6. Use the time links to watch Kabita’s Kitchen on YouTube.
      </p></div>}
      {recipe.draft && !winter && (
        <div className="wrap">
          <p className="draft-note">
            <strong>Cooking notes, not a complete recipe.</strong>{" "}
            {recipe.draft === "matched" && matchedSteps > 1
              ? `${matchedSteps} steps have matching video evidence.`
              : DRAFT_TEXT[recipe.draft]} Steps or amounts
            may be missing.
          </p>
        </div>
      )}

      {!!recipe.measurements?.length && !cookAlong && (
        <section className="wrap label-readings" aria-label="On-screen measurements">
          <details open={!winter}>
            <summary>Measurements from video labels ({recipe.measurements.length})</summary>
            <p className="fineprint">Read from on-screen text. Check each amount and unit against the video before cooking.</p>
            <ul>
              {recipe.measurements.map(({ ingredient, amount, unit, at }, i) => (
                <li key={i}>
                  <span>{ingredient}</span>
                  <strong>{amount} {unit}</strong>
                  {winter ? <Watch at={at} /> : videoUrl ? <button type="button" className="ev__time ev__time--btn"
                    aria-label={`Replay ${ingredient} label at ${formatTime(at)}`}
                    onClick={() => play(at)}>▶ {formatTime(at)}</button> : <time>{formatTime(at)}</time>}
                </li>
              ))}
            </ul>
          </details>
        </section>
      )}

      {cookAlong && (
        <p className="wrap cook-hint" role="status">
          Cook along: one step at a time, in large type.{" "}
          {screenOn ? "The screen will stay on." : "Your browser may still dim the screen."}{" "}
          <span className="fine-pointer">Use ← → to move.</span>
          <span className="coarse-pointer">Swipe the step or use the buttons below.</span>
        </p>
      )}

      <div className="wrap recipe__layout">
        {videoUrl && (
          <div className="recipe__media">
            <video
              ref={video}
              src={videoUrl}
              controls
              playsInline
              preload="metadata"
              className="video"
              onLoadedMetadata={(e) => {
                e.currentTarget.currentTime = target.current;
              }}
            >
              Your browser can’t play this video.
            </video>
            <p className="player-note" aria-live="polite">
              {playerNote}
            </p>
          </div>
        )}

        <div
          className="recipe__main"
          onPointerDown={onPointerDown}
          onPointerUp={onPointerUp}
          onPointerCancel={() => (swipe.current = null)}
        >
          <nav className={total > 6 ? "stepper stepper--long" : "stepper"} aria-label="Steps">
            <ol>
              {recipe.steps.map((s, i) => (
                <li key={s.id}>
                  <button
                    type="button"
                    className={`stepper__dot ${i < index ? "is-done" : ""}`}
                    aria-current={i === index ? "step" : undefined}
                    aria-label={`Step ${i + 1}: ${s.instruction}`}
                    onClick={() => go(i)}
                  >
                    {i + 1}
                  </button>
                </li>
              ))}
            </ol>
            <p className="stepper__label">
              Step {index + 1} of {total}
            </p>
          </nav>

          <article className="step" aria-labelledby={`step-${step.id}`} key={step.id}>
            {corrected && <p className="kicker reader5__family">Edited by family</p>}
            <h2 id={`step-${step.id}`} ref={heading} tabIndex={-1} className="step__instruction" dir="auto">
              {step.instruction}
            </h2>
            {winter && speech && <div className="winter-summary">
              <p className="kicker">Hindi notes · summary</p>
              <p lang="hi">{speech.text}</p>
              <Watch at={speech.at} />
              {step.evidence.filter(e => e.source === "visual").map(e =>
                <p key={e.at}>AI spotted a pour · <Watch at={e.at} /></p>)}
            </div>}
            {edit?.instruction && before && (
              <p className="reader5__was">
                <span className="reader5__was-label">The cook’s draft: </span>
                <span dir="auto">{before.instruction}</span>
              </p>
            )}
            {!!step.captions?.length && (
              <section className="cooking-captions" aria-label="Cooking directions on screen">
                <p className="kicker">From the video captions</p>
                {step.captions.map(({ text, at }, i) => (
                  <div key={i}><span>{text}</span>
                    {winter ? <Watch at={at} /> : videoUrl ? <button type="button" className="ev__time ev__time--btn"
                      aria-label={`Replay caption ${text} at ${formatTime(at)}`}
                      onClick={() => play(at)}>▶ {formatTime(at)}</button> : <time>{formatTime(at)}</time>}
                  </div>
                ))}
                {step.captions.some(c => c.kind === "timer") &&
                  <p className="fineprint">Check the time against the recording and how the food looks.</p>}
              </section>
            )}
            <div className={`step__cue reader5__cue ${edit?.cue ? "reader5__cue--family" : ""}`}>
              <p className="kicker">{cueLabel}</p>
              <p dir="auto">{step.cue}</p>
            </div>
            {edit?.cue && before && (
              <p className="reader5__was">
                <span className="reader5__was-label">The cook’s draft cue: </span>
                <span dir="auto">{before.cue}</span>
              </p>
            )}
            <p className="reader5__source">
              <span className="visually-hidden">This step rests on: </span>
              {hasSpoken && <span className="reader5__chip reader5__chip--said">{winter ? "Reviewed notes" : "What the cook said"}</span>}
              {hasVisual && <span className="reader5__chip reader5__chip--seen">What the model saw</span>}
              {(corrected || edit?.answer) && <span className="reader5__chip reader5__chip--family">What family changed</span>}
            </p>
            {showCheckpoint && (
              <a href="#checkpoint" className="jump-link">
                Not sure? Check your pan ↓
              </a>
            )}
            {edit?.answer && <div className="family-answer"><p className="kicker">Family note</p>
              {step.question && <p>{step.question}</p>}<p>{edit.answer}</p></div>}
            {family && step.question && !edit?.answer && <div className="family-answer">
              <p className="kicker">Ask the cook</p><p>{step.question}</p>
              {!cookAlong && <p className="fineprint">Choose “Edit family recipe” to add their answer.</p>}
            </div>}
            {step.question && !family && (
              <QuestionNote
                key={`${scope}:${step.id}`}
                question={step.question}
                  kind={step.questionKind}
                  quote={winter ? "" : step.questionAt !== undefined ? speech?.text ?? "" :
                    step.evidence.filter(ev => ev.source === "speech").map(ev => ev.text).join(" ")}
                replay={videoUrl && speech ? { at: speech.at, play } : undefined}
                onReview={onReviewAnswer}
                onNote={onNote ? value => onNote(step.id, value) : undefined}
                storageKey={`virasat:${scope}:${step.id}`}
              />
            )}
            {!winter && <EvidenceDrawer
              evidence={step.evidence}
              sample={recipe.sample}
              onSeek={videoUrl ? play : undefined}
              videoSrc={videoUrl}
              defaultOpen={!cookAlong && (!!videoUrl || step.id === initialStepId)}
              key={`ev-${scope}-${step.id}`}
            />}
          </article>
        </div>

        <aside className="recipe__aside">
          {winter ? (
            <div className="checkpoint winter-side">
              <PanIllustration state={index < 6 ? "wet" : "ready"} progress={index < 6 ? 12 : 78}
                title="Illustrated carrot halwa in a kadhai" />
              <p className="kicker">Illustrated pan check</p>
              <p>How much milk is left in the pan? Compare two examples before adding sugar.</p>
              <Link to="/demo" className="btn btn--secondary">Try the pan check</Link>
            </div>
          ) : corrected && family ? (
            <div className="checkpoint">
              <p className="kicker">Family version</p>
              <p>Pan checks are off for edited steps, because the cook’s evidence may not match the new wording.</p>
              {videoUrl && (
                <button type="button" className="btn btn--secondary" onClick={() => play(step.evidence[0].at)}>
                  Replay this instruction
                </button>
              )}
            </div>
          ) : recipe.draft ? (
            <div className="checkpoint">
              <p className="kicker">{videoUrl ? "Check the recording" : "Ask the cook"}</p>
              <p>{videoUrl ? "Replay this moment to confirm amounts and when to move on." :
                "Check this step and its amounts with the cook."}</p>
              {videoUrl && (
                <button type="button" className="btn btn--secondary" onClick={() => play(step.evidence[0].at)}>
                  Replay this instruction
                </button>
              )}
            </div>
          ) : showCheckpoint ? (
            <Checkpoint
              key={`${scope}:${step.id}`}
              step={step}
              sample={recipe.sample}
              hasNext={hasNext}
              onNext={() => go(index + 1)}
              onRewatch={videoUrl ? () => play(step.evidence[0].at) : undefined}
            />
          ) : (
            <div className="checkpoint checkpoint--muted">
              <p className="kicker">Checkpoint</p>
              <p>The sample’s example photo answers belong to the sugar question.</p>
              {sampleCheckIndex >= 0 && (
                <button type="button" className="btn btn--secondary" onClick={() => go(sampleCheckIndex)}>
                  Go to step {sampleCheckIndex + 1}
                </button>
              )}
            </div>
          )}
        </aside>

        {videoUrl && (
          <section className="timeline" aria-labelledby="timeline-title">
            {recordingCredit}
            <h2 id="timeline-title" className="timeline__title">
              Moments in this clip
            </h2>
            <p className="fineprint">The lines and frames these notes cite, in order. Not a full transcript.</p>
            {collapsible && (
              <button
                type="button"
                className="btn btn--secondary reader5__more"
                aria-expanded={momentsOpen}
                aria-controls="timeline-list"
                onClick={() => setAllMoments((open) => !open)}
              >
                {momentsOpen ? "Hide the moments list" : `Show all ${moments.length} moments`}
              </button>
            )}
            <ol className="timeline__list" id="timeline-list" hidden={!momentsOpen}>
              {moments.map(({ ev, i, key }) => (
                <li key={key}>
                  <button
                    type="button"
                    className={`moment-row ${i === index ? "is-current" : ""}`}
                    aria-current={i === index ? "true" : undefined}
                    onClick={() => {
                      if (i !== index) go(i, ev.at);
                      play(ev.at);
                    }}
                  >
                    <time className="moment-row__time">{formatTime(ev.at)}</time>
                    <SourceBadge source={ev.source} />
                    <span className="moment-row__text">
                      {ev.source === "speech" ? `“${ev.text}”` : ev.text}
                      <span className="visually-hidden">, step {i + 1}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>

      <div className="step-nav">
        <div className="wrap step-nav__inner">
          <button type="button" className="btn btn--secondary" onClick={() => go(index - 1)} disabled={index === 0}>
            ← Back
          </button>
          <span className="step-nav__count" aria-hidden="true">
            {index + 1} / {total}
          </span>
          <button type="button" className="btn btn--primary" onClick={() => go(index + 1)} disabled={!hasNext}>
            Next →
          </button>
        </div>
      </div>
    </div>
  );
}
