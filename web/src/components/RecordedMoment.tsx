/**
 * The landing page's lead: the real recording, paused on the moment where the
 * cook's words and a nearby frame agree. Everything shown comes from
 * contracts/pasta.json and the bundled clip.
 */
import { useRef, useState } from "react";
import { formatTime } from "../lib/media";
import { Link } from "../lib/router";
import { useRecordingUrl, RECORDING_START_STEP, RecordingCredit, recording } from "../lib/recording";
import { SourceBadge } from "./Evidence";

const step = recording.steps.find((s) => s.id === RECORDING_START_STEP) ?? recording.steps[0];
const said = step.evidence.find((e) => e.source === "speech") ?? step.evidence[0];
const seen = step.evidence.find((e) => e.source === "visual");

export function RecordedMoment() {
  const clipUrl = useRecordingUrl();
  const video = useRef<HTMLVideoElement>(null);
  const [started, setStarted] = useState(false);

  const play = () => {
    const v = video.current;
    if (!v) return;
    setStarted(true);
    v.currentTime = said.at;
    void v.play()?.catch(() => setStarted(false));
  };

  return (
    <figure className="moment" aria-labelledby="moment-title">
      <div className="moment__stage">
        <video
          ref={video}
          className="moment__video"
          src={clipUrl}
          preload="metadata"
          playsInline
          controls={started}
          aria-label={`Real recording, homemade pasta, at ${formatTime(said.at)}`}
          onLoadedMetadata={(e) => {
            if (!started) e.currentTarget.currentTime = said.at;
          }}
        />
        {!started && (
          <>
            {seen && (
              <p className="moment__seen">
                <SourceBadge source="visual" />
                <span>
                  <strong>{seen.text}</strong>
                  <small>AI observation · frame at {formatTime(seen.at)}</small>
                </span>
              </p>
            )}
            <button type="button" className="moment__play" disabled={!clipUrl} onClick={play}>
              <span className="moment__play-icon" aria-hidden="true" />
              <span>
                Play the moment <small>from {formatTime(said.at)}</small>
              </span>
            </button>
          </>
        )}
      </div>

      <figcaption className="moment__caption">
        <p className="moment__said">
          <SourceBadge source="speech" />
          <span className="moment__time">{formatTime(said.at)}</span>
        </p>
        <blockquote id="moment-title" className="moment__quote">
          “{said.text}”
        </blockquote>
        <p className="moment__meta">Real recording · homemade pasta</p>
        <RecordingCredit className="moment__credit" />
        <Link to="/recording" className="moment__more">
          Step through all {recording.steps.length} notes from this clip <span aria-hidden="true">→</span>
        </Link>
      </figcaption>
    </figure>
  );
}
