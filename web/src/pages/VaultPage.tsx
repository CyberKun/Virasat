import { useCallback, useEffect, useRef, useState } from "react";
import type { FamilyEntry } from "../lib/family";
import { Link } from "../lib/router";
import { publicDemo } from "../lib/site";
import { VaultError, readVault, removeEntry, type VaultReport } from "../lib/vault";
import { SpoonSpot } from "../illustrations/Spot";
import "./vault.css";

type Load = { kind: "ready"; report: VaultReport } | { kind: "error"; message: string };

function load(): Load {
  try {
    return { kind: "ready", report: readVault() };
  } catch (err) {
    return { kind: "error", message: err instanceof VaultError ? err.message : "Saved recipes could not be read." };
  }
}

const dateFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });

/** An honest label for where the recipe came from and how complete it is. */
function sourceLabel(entry: FamilyEntry): { text: string; tone: "draft" | "recording" | "recipe" } {
  if (entry.source === "winter") return { text: "Winter recipe", tone: "recording" };
  if (entry.source === "recording") return { text: "Recorded example", tone: "recording" };
  if (entry.original.draft) return { text: "Cooking notes · draft", tone: "draft" };
  return { text: "Recipe from your video", tone: "recipe" };
}

/** /vault: the family recipes saved as text in this browser. */
export function VaultPage() {
  const [state, setState] = useState<Load>(load);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [removeError, setRemoveError] = useState<{ id: string; message: string } | null>(null);
  const keepRef = useRef<HTMLButtonElement>(null);
  const triggers = useRef(new Map<string, HTMLButtonElement>());
  const headingRef = useRef<HTMLHeadingElement>(null);

  const reload = useCallback(() => setState(load()), []);

  // Another tab may save or remove a recipe; show the same list here.
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === null || e.key.startsWith("virasat:family:v1:")) reload();
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, [reload]);

  // Put focus on the safe choice when a confirmation opens.
  useEffect(() => {
    if (confirming) keepRef.current?.focus();
  }, [confirming]);

  const cancel = (id: string) => {
    setConfirming(null);
    requestAnimationFrame(() => triggers.current.get(id)?.focus());
  };

  const remove = (entry: FamilyEntry) => {
    try {
      removeEntry(entry.id);
    } catch (err) {
      setRemoveError({
        id: entry.id,
        message: err instanceof VaultError ? err.message : "This recipe could not be removed.",
      });
      return;
    }
    setConfirming(null);
    setRemoveError(null);
    setStatus(`Removed “${entry.edits.title}” from this browser.`);
    reload();
    requestAnimationFrame(() => headingRef.current?.focus());
  };

  return (
    <div className="wrap vault">
      <header className="vault__head">
        <p className="eyebrow">Family recipe vault <span lang="hi">परिवार की रसोई</span></p>
        <h1 className="h1" ref={headingRef} tabIndex={-1}>
          Your family cookbook
        </h1>
        <p className="vault__intro">
          Recipes you have corrected together, with the amounts, cues and memories only your family knows.
        </p>
        <p className="vault__privacy">
          Saved recipes stay <strong>in this browser only</strong>. Anyone using this browser profile can read them.
          The vault saves text without encryption and excludes videos and photos.
          {publicDemo ? " Winter notes link to YouTube. The pasta clip is included in the demo." :
            " Reopen your original file to watch an upload again."} Clearing this site’s data removes saved copies.
          {" "}Saving a family copy never changes the original evidence.
        </p>
      </header>

      <p className="vault__done" role="status">
        {status}
      </p>

      {state.kind === "error" ? (
        <div className="alert" role="alert">
          <p>
            <strong>{state.message}</strong>
          </p>
          <p>Your saved recipes, if any, have not been changed.</p>
          <button type="button" className="btn btn--secondary" onClick={reload}>
            Try again
          </button>
        </div>
      ) : state.report.entries.length === 0 ? (
        <div className="vault__empty">
          <SpoonSpot className="vault__art" />
          <h2 className="h2">Nothing saved yet</h2>
          <p className="lede">
            This is where your family’s versions live: the recipe as the video showed it, plus the answers and
            corrections only your family could give.
          </p>
          <ol className="vault__how">
            <li>Open a recipe</li>
            <li>Answer Dadi’s Andaaza questions</li>
            <li>Save a family copy</li>
          </ol>
          <div className="cta-row cta-row--center">
            {publicDemo && <Link to="/winter" className="btn btn--primary">Open gajar ka halwa</Link>}
            {!publicDemo && <Link to="/upload" className="btn btn--primary">
              Upload your video
            </Link>}
            {!publicDemo && <Link to="/winter" className="btn btn--secondary">Open gajar ka halwa</Link>}
            <Link to="/recording" className="btn btn--secondary">
              See the real recording
            </Link>
          </div>
          <p className="fineprint vault__empty-note">
            There is no account and no cloud copy. A different browser or device will have its own, separate vault.
          </p>
          {state.report.unreadable > 0 && <Unreadable count={state.report.unreadable} />}
        </div>
      ) : (
        <>
          <h2 className="vault__count">
            {state.report.entries.length} saved {state.report.entries.length === 1 ? "recipe" : "recipes"}
          </h2>
          <ol className="vault__list">
            {state.report.entries.map((entry) => {
              const label = sourceLabel(entry);
              const steps = entry.original.steps.length;
              const saved = new Date(entry.updatedAt);
              const asking = confirming === entry.id;
              const titleId = `vault-title-${entry.id}`;
              return (
                <li key={entry.id} className="vault-card">
                  <div className="vault-card__body">
                    <span className={`vault-card__label vault-card__label--${label.tone}`}>{label.text}</span>
                    <h3 className="vault-card__title" id={titleId} dir="auto">
                      <Link to={`/vault/${entry.id}`}>{entry.edits.title}</Link>
                    </h3>
                    {entry.edits.cook && (
                      <p className="vault-card__cook" dir="auto">
                        From <strong>{entry.edits.cook}</strong>
                      </p>
                    )}
                    {entry.edits.memory && (
                      <p className="vault-card__memory" dir="auto">
                        {entry.edits.memory}
                      </p>
                    )}
                    <p className="vault-card__meta">
                      <span>
                        Saved <time dateTime={saved.toISOString()}>{dateFormat.format(saved)}</time>
                      </span>
                      <span>
                        {steps} {steps === 1 ? "step" : "steps"}
                      </span>
                    </p>
                    <Link to={`/vault/${entry.id}`} className="btn btn--forest vault-card__open">
                      Open recipe<span className="visually-hidden"> {entry.edits.title}</span>
                    </Link>
                  </div>

                  {asking ? (
                    <div className="vault-card__confirm" role="group" aria-label={`Remove ${entry.edits.title}?`}>
                      <p>
                        Remove <strong dir="auto">“{entry.edits.title}”</strong> from this browser? This can’t be
                        undone.
                      </p>
                      {removeError?.id === entry.id && (
                        <p className="vault-card__error" role="alert">
                          {removeError.message}
                        </p>
                      )}
                      <div className="vault-card__actions">
                        <button type="button" className="btn btn--primary" onClick={() => remove(entry)}>
                          {removeError?.id === entry.id ? "Try removing again" : "Remove recipe"}
                        </button>
                        <button type="button" className="btn btn--secondary" ref={keepRef} onClick={() => cancel(entry.id)}>
                          Keep it
                        </button>
                      </div>
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="btn btn--quiet vault-card__remove"
                      ref={(el) => {
                        if (el) triggers.current.set(entry.id, el);
                        else triggers.current.delete(entry.id);
                      }}
                      aria-label={`Remove ${entry.edits.title}, saved ${dateFormat.format(saved)}`}
                      onClick={() => {
                        setRemoveError(null);
                        setStatus("");
                        setConfirming(entry.id);
                      }}
                    >
                      Remove
                    </button>
                  )}
                </li>
              );
            })}
          </ol>
          {state.report.unreadable > 0 && <Unreadable count={state.report.unreadable} />}
        </>
      )}
    </div>
  );
}

function Unreadable({ count }: { count: number }) {
  return (
    <p className="note vault__unreadable">
      {count === 1 ? "One saved item" : `${count} saved items`} could not be read and {count === 1 ? "was" : "were"}{" "}
      left as they are. They may come from an older version or have been edited outside Virasat.
    </p>
  );
}
