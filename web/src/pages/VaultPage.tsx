import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { FamilyEntry } from "../lib/family";
import { Link } from "../lib/router";
import { indexEntry, matchRecord, parseSearchQuery, type SearchField } from "../lib/s11Search";
import { useLocalSearch } from "../lib/s12SearchReact";
import { VaultError, readVault, removeEntry, type VaultReport } from "../lib/vault";
import { S12SearchPanel } from "../components/S12SearchPanel";
import "./vault.css";

type Load = { kind: "ready"; report: VaultReport } | { kind: "error"; message: string };
type Sort = "recent" | "oldest" | "title";

function load(): Load {
  try {
    return { kind: "ready", report: readVault() };
  } catch (err) {
    return { kind: "error", message: err instanceof VaultError ? err.message : "Saved recipes could not be read." };
  }
}

const dateFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });
const collator = new Intl.Collator(undefined, { sensitivity: "base", numeric: true });

/** A neutral, honest label for where the recipe came from and how complete it is. */
function sourceLabel(entry: FamilyEntry): { text: string; tone: "draft" | "legacy" | "recipe" } {
  if (entry.source !== "upload") return { text: "Example recipe", tone: "legacy" };
  if (entry.original.draft) return { text: "Cooking notes · draft", tone: "draft" };
  return { text: "Made from your video", tone: "recipe" };
}

/** Where a match was found, for fields the card does not already show. */
const FOUND_IN: Partial<Record<SearchField, string>> = {
  originalTitle: "original title",
  ingredients: "ingredients",
  instructions: "steps",
  cues: "cues",
  answers: "family answers",
};

function foundIn(fields: SearchField[]) {
  const names = fields.flatMap((f) => FOUND_IN[f] ?? []);
  return names.length ? `Found in ${names.join(", ")}` : "";
}

function answered(entry: FamilyEntry) {
  return entry.edits.steps.filter((s) => s.answer).length;
}

/**
 * Original winter still life for the empty cookbook: two cloth-bound recipe books with a
 * stitched bookmark, a folded woollen shawl and a steaming cup of chai. Static and decorative only.
 */
function EmptyBook() {
  return (
    <svg className="vault__art" viewBox="0 0 240 150" aria-hidden="true" focusable="false">
      {/* Woollen shawl under everything, with a knit pattern and a fringe. */}
      <path d="M12 120c40-8 176-8 216 0v14c-40 6-176 6-216 0z" fill="#365862" />
      <path d="M18 124h204M18 130h204" stroke="#e7eff0" strokeWidth="1.4" strokeDasharray="4 3" opacity=".7" />
      <path d="M30 121l6 6 6-6 6 6 6-6M150 121l6 6 6-6 6 6 6-6" fill="none" stroke="#e5a747" strokeWidth="1.4" />
      <path d="M16 134v8M24 135v8M32 135v8M208 135v8M216 135v8M224 134v8" stroke="#365862" strokeWidth="2"
        strokeLinecap="round" />
      {/* Lower recipe book. */}
      <rect x="34" y="96" width="112" height="24" rx="3" fill="#183d32" />
      <rect x="40" y="99" width="100" height="18" rx="1.5" fill="none" stroke="#e5a747" strokeWidth="1"
        strokeDasharray="3 2.5" />
      <path d="M142 96h6v24h-6" fill="#faf8f3" />
      {/* Upper recipe book with a woven spine band and a ribbon bookmark. */}
      <rect x="44" y="70" width="96" height="26" rx="3" fill="#a4421e" />
      <path d="M44 78h96" stroke="#faeaca" strokeWidth="1.2" strokeDasharray="5 3" />
      <path d="M44 86h96" stroke="#183d32" strokeWidth="3" />
      <path d="M136 70h6v26h-6" fill="#faf8f3" />
      <path d="M112 96v18l4-4 4 4V96" fill="#e5a747" />
      {/* Chai cup with three still wisps of steam. */}
      <path d="M170 92h40l-4 26a6 6 0 0 1-6 5h-20a6 6 0 0 1-6-5z" fill="#faf8f3" stroke="#183d32" strokeWidth="2.5"
        strokeLinejoin="round" />
      <path d="M210 99h4a7 7 0 0 1 0 14h-6" fill="none" stroke="#183d32" strokeWidth="2.5" />
      <path d="M174 100h32" stroke="#e5a747" strokeWidth="2" strokeDasharray="3 2.5" />
      <path d="M180 84c-4-5 4-8 0-14M190 82c-4-5 4-8 0-14M200 84c-4-5 4-8 0-14" fill="none" stroke="#365862"
        strokeWidth="2.2" strokeLinecap="round" opacity=".55" />
      {/* A few frost stars at the window. */}
      <path d="M26 30v12M20 36h12M22 32l8 8M30 32l-8 8M214 22v10M209 27h10M210 23l8 8M218 23l-8 8" stroke="#9fbcc2"
        strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

/** /vault: "My cookbook", the recipes saved as text in this browser. */
export function VaultPage() {
  const [state, setState] = useState<Load>(load);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [removeError, setRemoveError] = useState<{ id: string; message: string } | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("recent");
  const keepRef = useRef<HTMLButtonElement>(null);
  const triggers = useRef(new Map<string, HTMLButtonElement>());
  const headingRef = useRef<HTMLHeadingElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const uid = useId();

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

  const all = useMemo(() => (state.kind === "ready" ? state.report.entries : []), [state]);
  // Optional local search service (local app only, after consent). Browser search stays the fallback.
  const local = useLocalSearch(all, query);
  const remote = local.remote;
  // Project and tokenize each saved recipe once per load; keystrokes only look words up.
  const records = useMemo(() => all.map(indexEntry), [all]);
  const { shown, found } = useMemo(() => {
    const q = parseSearchQuery(query);
    const found = new Map<string, string>();
    const list = all.filter((e, i) => {
      const hit = matchRecord(records[i], q);
      if (hit.matched) found.set(e.id, foundIn(hit.fields));
      // The optional local service may add matches for this exact query and copy, never hide one.
      const extra = !hit.matched && !!remote?.ids.has(e.id);
      if (extra) found.set(e.id, "Found by local search");
      return hit.matched || extra;
    });
    if (sort === "oldest") return { found, shown: [...list].sort((a, b) => a.updatedAt - b.updatedAt) };
    if (sort === "title") return { found, shown: [...list].sort((a, b) => collator.compare(a.edits.title, b.edits.title)) };
    return { found, shown: list }; // readVault already lists newest first
  }, [all, records, query, sort, remote]);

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
        <div className="vault__titles">
          <h1 className="h1" ref={headingRef} tabIndex={-1}>
            My cookbook
          </h1>
          <p className="vault__intro">
            Recipes you saved from your videos, with your family’s answers and corrections.
          </p>
        </div>
        {all.length > 0 && <Link to="/upload" className="btn btn--primary vault__create">Create a recipe</Link>}
      </header>
      <p className="vault__privacy">
        Saved recipes are stored <strong>in this browser only</strong> by default. Anyone using this browser profile can read them.
        {local.allowed && " Optional local search copies selected fields to a service on this computer. "}
        My cookbook saves text without encryption and excludes videos and photos.
        Reopen your original file to watch an upload again. Clearing this site’s data removes saved copies.
        Saving a family copy never changes the original evidence.
      </p>

      {local.allowed && state.kind === "ready" &&
        (all.length > 0 || local.state.phase !== "off" || local.state.pendingCleanup > 0) && (
        <S12SearchPanel state={local.state} onEnable={local.enable} onDisable={local.disable} onRetry={local.retry} />
      )}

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
      ) : all.length === 0 ? (
        <div className="vault__empty">
          <div className="vault__scene"><EmptyBook /></div>
          <h2 className="h2">Nothing saved yet</h2>
          <p className="lede">
            Turn a cooking video into a recipe, answer Dadi’s Andaaza questions with your family, then save your
            copy here.
          </p>
          <ol className="vault__how">
            <li>Upload a cooking video</li>
            <li>Answer the family questions</li>
            <li>Save a family copy</li>
          </ol>
          <div className="cta-row cta-row--center">
            <Link to="/upload" className="btn btn--primary">Create a recipe</Link>
          </div>
          <p className="fineprint vault__empty-note">
            There is no account and no cloud copy. A different browser or device has its own, separate cookbook.
          </p>
          {state.report.unreadable > 0 && <Unreadable count={state.report.unreadable} />}
        </div>
      ) : (
        <>
          <div className="vault__tools" role="search" aria-label="Your saved recipes">
            <div className="vault__field vault__field--search">
              <label htmlFor={`${uid}-q`}>Search your recipes</label>
              <input id={`${uid}-q`} ref={searchRef} type="search" value={query} dir="auto"
                placeholder="Title, ingredient, step or family answer" autoComplete="off" maxLength={120}
                enterKeyHint="search"
                onChange={(e) => setQuery(e.target.value)} />
            </div>
            <div className="vault__field">
              <label htmlFor={`${uid}-s`}>Sort by</label>
              <select id={`${uid}-s`} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
                <option value="recent">Recently saved</option>
                <option value="oldest">Oldest first</option>
                <option value="title">Title A–Z</option>
              </select>
            </div>
          </div>
          <h2 className="vault__count" aria-live="polite">
            {shown.length === all.length
              ? `${all.length} saved ${all.length === 1 ? "recipe" : "recipes"}`
              : `${shown.length} of ${all.length} recipes match`}
          </h2>
          {shown.length === 0 ? (
            <div className="vault__nomatch">
              <p>No saved recipe matches “{query.trim()}”.</p>
              <button type="button" className="btn btn--secondary" onClick={() => {
                setQuery("");
                searchRef.current?.focus();
              }}>Clear search</button>
            </div>
          ) : (
            <ol className="vault__list">
              {shown.map((entry) => {
                const label = sourceLabel(entry);
                const steps = entry.original.steps.length;
                const notes = answered(entry);
                const saved = new Date(entry.updatedAt);
                const asking = confirming === entry.id;
                const titleId = `vault-title-${entry.id}`;
                const where = found.get(entry.id);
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
                        {notes > 0 && <span>{notes} family {notes === 1 ? "answer" : "answers"}</span>}
                        {where && <span className="vault-card__found">{where}</span>}
                      </p>
                    </div>

                    <div className="vault-card__foot">
                      <Link to={`/vault/${entry.id}`} className="btn btn--forest vault-card__open">
                        Open recipe<span className="visually-hidden"> {entry.edits.title}</span>
                      </Link>
                      {!asking && (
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
                    </div>

                    {asking && (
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
                          <button type="button" className="btn btn--danger" onClick={() => remove(entry)}>
                            {removeError?.id === entry.id ? "Try removing again" : "Remove recipe"}
                          </button>
                          <button type="button" className="btn btn--secondary" ref={keepRef} onClick={() => cancel(entry.id)}>
                            Keep it
                          </button>
                        </div>
                      </div>
                    )}
                  </li>
                );
              })}
            </ol>
          )}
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
