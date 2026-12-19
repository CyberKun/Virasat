import { useId, useState } from "react";
import type { Evidence } from "../lib/api";
import { formatTime } from "../lib/media";
import { EyeIcon, SpeechIcon } from "../illustrations/Spot";
import { FrameThumb } from "./FrameThumb";

interface Props {
  evidence: Evidence[];
  /** Seek the recording. Absent when there is no recording (the sample). */
  onSeek?: (at: number) => void;
  /** Same source as the player, used to show the cited frame itself. */
  videoSrc?: string;
  sample: boolean;
  defaultOpen?: boolean;
}

/** The two kinds of evidence, labelled the same way everywhere in the app. */
export function SourceBadge({ source }: { source: Evidence["source"] }) {
  return source === "speech" ? (
    <span className="badge badge--said">
      <SpeechIcon className="icon" /> Spoken
    </span>
  ) : (
    <span className="badge badge--seen">
      <EyeIcon className="icon" /> Seen
    </span>
  );
}

function origin(ev: Evidence, sample: boolean): string {
  if (sample) return ev.source === "speech" ? "Sample line, hand-written" : "Sample note, hand-written";
  return ev.source === "speech" ? "The cook’s words, transcribed" : "AI observation of a frame";
}

/** "Why?" panel: the cook's words and the camera's frames behind a step. */
export function EvidenceDrawer({ evidence, onSeek, videoSrc, sample, defaultOpen = false }: Props) {
  const [open, setOpen] = useState(defaultOpen);
  const id = useId();
  const said = evidence.filter((e) => e.source === "speech").length;
  const seen = evidence.length - said;
  const summary = [said && `${said} spoken`, seen && `${seen} seen`].filter(Boolean).join(" · ");

  return (
    <div className={`drawer ${open ? "drawer--open" : ""}`}>
      <button
        type="button"
        className="drawer__toggle"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen((o) => !o)}
      >
        <span>See the evidence</span>
        <span className="drawer__count">{summary}</span>
        <span className="drawer__chev" aria-hidden="true" />
      </button>
      <div id={id} className="drawer__panel" hidden={!open}>
        <ul className="evidence-list">
          {evidence.map((ev, i) => (
            <li key={`${ev.source}-${ev.at}-${i}`} className={`ev ev--${ev.source}`}>
              <p className="ev__head">
                <SourceBadge source={ev.source} />
                <span className="ev__origin">{origin(ev, sample)}</span>
              </p>
              <div className="ev__body">
                {ev.source === "visual" && videoSrc && <FrameThumb src={videoSrc} at={ev.at} label={ev.text} />}
                <p className={ev.source === "speech" ? "ev__quote" : "ev__text"}>
                  {ev.source === "speech" ? `“${ev.text}”` : ev.text}
                </p>
              </div>
              {onSeek ? (
                <button type="button" className="ev__time ev__time--btn" onClick={() => onSeek(ev.at)}>
                  <span aria-hidden="true">▶</span> Play from {formatTime(ev.at)}
                </button>
              ) : (
                <p className="ev__time">At {formatTime(ev.at)}</p>
              )}
            </li>
          ))}
        </ul>
        {sample ? (
          <p className="fineprint">This sample is hand-written for illustration. There is no recording to play.</p>
        ) : (
          <p className="fineprint">Spoken lines come from the transcript. Seen notes are a model’s reading of one frame, so check them against the video.</p>
        )}
      </div>
    </div>
  );
}
