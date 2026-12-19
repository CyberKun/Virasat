import { useEffect, useRef, useState } from "react";
import { recording, RecordingCredit } from "../lib/recording";
import { Link, useRouter } from "../lib/router";
import { entryId, saveEntry, VaultError } from "../lib/vault";
import { initialEdits } from "../lib/family";
import { formatTime } from "../lib/media";
import { publicDemo } from "../lib/site";
import "./walkthrough.css";

const [, ratio, amount, mixing] = recording.steps;
const [words, observation] = mixing.evidence;
const clip = import.meta.env.BASE_URL + "laura-pasta.mp4";
const moments = [
  { label: "Listen", title: "Find the instruction", step: ratio,
    hint: "Laura gives a ratio before she gives a quantity. Tap the time to hear it in her own words." },
  { label: "Watch", title: "Check the action", step: mixing,
    hint: "The frame supports a mixing action. It can’t tell us how long to mix or when to stop." },
  { label: "Add a note", title: "Fill in the missing detail", step: amount,
    hint: "Listen for “each” at 0:45. Add the flour names so a first-time cook knows what to measure." },
];

export function Walkthrough() {
  const { navigate } = useRouter();
  const video = useRef<HTMLVideoElement>(null);
  const [index, setIndex] = useState(0);
  const [answer, setAnswer] = useState("");
  const [failure, setFailure] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const [src, setSrc] = useState(publicDemo ? "" : clip);
  // The public host returns 200 for byte ranges. A local object URL lets
  // browsers seek immediately to the spoken line, including on mobile.
  useEffect(() => {
    if (!publicDemo) return;
    const controller = new AbortController();
    let url: string | undefined;
    fetch(clip, { signal: controller.signal }).then(response => {
      if (!response.ok) throw new Error("Recording unavailable");
      return response.blob();
    }).then(blob => {
      if (controller.signal.aborted) return;
      url = URL.createObjectURL(blob);
      setSrc(url);
    }).catch(() => {
      if (!controller.signal.aborted) setUnavailable(true);
    });
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, []);
  const [playError, setPlayError] = useState(false);
  const { step, title, hint } = moments[index];
  const at = step.evidence[0].at;
  const last = index === moments.length - 1;
  const saved = useRef(false);

  function reveal(player: HTMLVideoElement) {
    const box = player.getBoundingClientRect();
    if (box.top < 0 || box.bottom > window.innerHeight) {
      player.scrollIntoView({ block: "start" });
    }
  }

  function choose(next: number) {
    const player = video.current;
    if (player && player.readyState >= 1) {
      player.pause();
      player.currentTime = moments[next].step.evidence[0].at;
      reveal(player);
    }
    setIndex(next);
    setPlayError(false);
    setFailure("");
  }

  async function replay(time: number) {
    const player = video.current;
    if (!player) return;
    setPlayError(false);
    try {
      reveal(player);
      player.currentTime = time;
      await player.play();
    } catch (error) {
      if (!(error instanceof DOMException && error.name === "AbortError")) setPlayError(true);
    }
  }

  function save() {
    if (saved.current) return;
    const id = entryId();
    try {
      saveEntry({ version: 1, id, updatedAt: Date.now(), source: "recording", original: recording,
        edits: { ...initialEdits(recording), title: "Homemade pasta · Flour notes", cook: "Laura",
          steps: answer.trim() ? [{ stepId: amount.id, answer: answer.trim() }] : [] } });
    } catch (error) {
      setFailure(error instanceof VaultError ? error.message : "Couldn’t save this copy. Please try again.");
      return;
    }
    saved.current = true;
    navigate("/vault/" + id);
  }

  return (
    <section className="wrap tour" aria-labelledby="tour-title">
      <p className="tour__kicker">Interactive walkthrough</p>
      <h1 id="tour-title" className="h1">From a recording to a recipe</h1>
      <p className="tour__intro">Explore three moments from Laura’s pasta lesson. These notes were prepared
        from a 75-second excerpt. No upload or live analysis is needed.</p>
      <div className="tour__grid">
        <div className="tour__film">
          {unavailable ? (
            <p className="tour__fallback" role="status">The clip couldn’t load. You can still explore the transcript
              and save your notes. The source recording is linked below.</p>
          ) : !src ? (
            <p className="tour__fallback" role="status">Loading the recording…</p>
          ) : (
            <video ref={video} controls playsInline preload="metadata" aria-label="Laura prepares the flour"
              src={src}
              onLoadedMetadata={e => { e.currentTarget.currentTime = at; }}
              onError={() => setUnavailable(true)}>
              <track kind="captions" src={import.meta.env.BASE_URL + "laura-en.vtt"} srcLang="en" label="English" default />
            </video>
          )}
          {playError && !unavailable && <p role="status">Use the player controls to play the recording.</p>}
          <RecordingCredit className="tour__credit" />
        </div>
        <div className="tour__sheet">
          <div className="tour__chapters" role="group" aria-label="Walkthrough moments">
            {moments.map(({ label }, i) => (
              <button key={label} type="button" aria-current={i === index ? "step" : undefined}
                onClick={() => choose(i)}><span>{i + 1}</span>{label}</button>
            ))}
          </div>
          <div aria-live="polite" aria-atomic="true">
            <h2 className="tour__title">{title}</h2>
            <blockquote>“{step.instruction}”</blockquote>
            <div className="tour__times">
              {step.evidence.filter(e => e.source === "speech").map(e => (
                <button key={e.at} type="button" disabled={unavailable || !src} onClick={() => replay(e.at)}>
                  <svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true">
                    <path d="M3 1v14l11-7z" fill="currentColor" />
                  </svg>
                  {formatTime(e.at)}
                </button>
              ))}
              <span>Spoken words</span>
            </div>
            {step === mixing && (
              <div className="tour__sighting">
                <strong>AI observation · {observation.at.toFixed(2)}s</strong>
                <p>The model saw <b>{observation.text}</b> in a frame just after Laura spoke at {words.at.toFixed(2)}s.</p>
              </div>
            )}
            <p>{hint}</p>
          </div>
          {last && (
            <div className="tour__answer">
              <label htmlFor="tour-answer">{amount.question}</label>
              <textarea id="tour-answer" rows={2} value={answer} maxLength={1000}
                placeholder="Write your answer (optional)" onChange={e => setAnswer(e.target.value)} />
              <p>Save all four notes and your answer as text in this browser. The original evidence stays intact.</p>
            </div>
          )}
          {failure && <p role="alert">{failure}</p>}
          <div className="tour__actions">
            {index > 0 && <button type="button" className="btn btn--secondary" onClick={() => choose(index - 1)}>Back</button>}
            <button type="button" className="btn btn--primary" onClick={() => last ? save() : choose(index + 1)}>
              {last ? "Save to My cookbook" : index === 0 ? "Watch the action" : "Add your note"}
            </button>
          </div>
        </div>
      </div>
      <p className="tour__exit">Ready for your own recording? <Link to="/upload">Create a recipe</Link></p>
    </section>
  );
}
