import { useId, useRef, useState } from "react";
import type { SearchField } from "../lib/s11Search";
import { FIELD_GROUPS, type LocalSearchState } from "../lib/s12Search";
import "./S12SearchPanel.css";

interface Props {
  state: LocalSearchState;
  onEnable: (fields: SearchField[]) => void;
  onDisable: () => void;
  onRetry: () => void;
}

function sharedLabels(fields: readonly SearchField[]) {
  return FIELD_GROUPS.filter((g) => g.fields.some((f) => fields.includes(f))).map((g) => g.label.toLowerCase());
}

function statusText(s: LocalSearchState): string {
  switch (s.phase) {
    case "off":
      return "Off. Search runs in this browser only.";
    case "starting":
      return "Connecting to the local search service…";
    case "syncing":
      return `Copying recipes to local search: ${s.copied} of ${s.total}. Searching in this browser until it finishes.`;
    case "ready":
      return `On. ${s.total} ${s.total === 1 ? "recipe" : "recipes"} searchable by ${sharedLabels(s.fields).join(", ")} on this computer, alongside browser search.`;
    case "erasing":
      return "Turning off and deleting the copy…";
    case "fallback":
    case "cleanup":
      return s.reason;
  }
}

/**
 * Opt-in for the optional local search service, shown on the local app only.
 * Explains what is shared, how long it is kept, how to stop and what happens otherwise.
 */
export function S12SearchPanel({ state, onEnable, onDisable, onRetry }: Props) {
  const uid = useId();
  const [open, setOpen] = useState(false);
  const [chosen, setChosen] = useState<Set<string>>(() => new Set());
  const [agreed, setAgreed] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const on = state.phase !== "off" && state.phase !== "erasing" && state.phase !== "cleanup";
  const fields = FIELD_GROUPS.filter((g) => chosen.has(g.key)).flatMap((g) => g.fields);
  const canEnable = fields.length > 0 && agreed;

  const flip = (key: string) =>
    setChosen((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  return (
    <section className="s12-panel" aria-labelledby={`${uid}-h`}>
      <div className="s12-panel__head">
        <h2 className="s12-panel__title" id={`${uid}-h`}>Local search service <span>(optional)</span></h2>
        <p className="s12-panel__status" aria-live="polite" aria-atomic="true">{statusText(state)}</p>
      </div>

      {state.pendingCleanup > 0 && (
        <div className="s12-panel__cleanup" role="alert">
          <p>
            {state.pendingCleanup === 1 ? "One earlier copy" : `${state.pendingCleanup} earlier copies`} could not be
            confirmed deleted from the local search service. Retry when the local service is running.
          </p>
          <button type="button" className="btn btn--secondary s12-panel__btn" onClick={onRetry}>
            Try deleting again
          </button>
        </div>
      )}

      {on ? (
        <div className="s12-panel__on">
          <p>
            Shared: {sharedLabels(state.fields).join(", ")}. Your saved recipes stay in this browser either way.
          </p>
          <button type="button" className="btn btn--secondary s12-panel__btn" onClick={() => {
            onDisable();
            setAgreed(false);
            requestAnimationFrame(() => toggleRef.current?.focus());
          }}>
            Turn off and delete the copy
          </button>
        </div>
      ) : (
        <>
          <button type="button" ref={toggleRef} className="btn btn--quiet s12-panel__btn" aria-expanded={open}
            aria-controls={`${uid}-d`} onClick={() => setOpen((v) => !v)}>
            {open ? "Hide local search details" : "About local search on this computer"}
          </button>
          <div id={`${uid}-d`} hidden={!open} className="s12-panel__details">
            <p>
              If the Virasat server on this computer has local search turned on, it can keep a searchable copy of the
              recipe text you choose in OpenSearch running on this computer. The local service also receives
              your search terms while enabled. Nothing is sent until you agree below.
            </p>
            <ul className="s12-panel__facts">
              <li><strong>Never sent:</strong> video files, photos, raw transcripts or evidence records.
                Selected steps and answers can contain the cook’s own words.</li>
              <li><strong>How long:</strong> your choice is saved in this browser. Each tab can renew its copy
                while this is on. Sessions expire after 30 minutes by default. Deletion is requested when you leave
                My cookbook or turn this off. Cleanup needs the local services running.</li>
              <li><strong>Stopping:</strong> turn it off at any time. Virasat deletes the copy and tells you if it could
                not confirm the deletion.</li>
              <li><strong>Otherwise:</strong> browser search always runs, and local search can only add matches. If
                the service is off, slow, refuses or is not up to date, only this browser searches, as it does now.</li>
              <li>This is a single-person convenience on your own computer, not a shared or protected account.</li>
            </ul>
            <form className="s12-panel__form" onSubmit={(e) => {
              e.preventDefault();
              if (canEnable) onEnable(fields);
            }}>
              <fieldset>
                <legend>Choose what local search may copy</legend>
                {FIELD_GROUPS.map((g) => (
                  <label key={g.key} className="s12-panel__check">
                    <input type="checkbox" checked={chosen.has(g.key)} onChange={() => flip(g.key)} />
                    <span>{g.label}</span>
                  </label>
                ))}
              </fieldset>
              <label className="s12-panel__check s12-panel__agree">
                <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
                <span>I understand what is copied, how long it is kept and how to delete it.</span>
              </label>
              <button type="submit" className="btn btn--forest s12-panel__btn" disabled={!canEnable}>
                Turn on local search
              </button>
            </form>
          </div>
        </>
      )}
    </section>
  );
}
