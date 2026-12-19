import { useEffect, useRef, useState } from "react";
import type { ComponentProps } from "react";
import { familyRecipe, initialEdits, parseFamilyEntry } from "../lib/family";
import type { FamilyEdits, FamilyEntry } from "../lib/family";
import { getEntry, saveEntry } from "../lib/vault";
import { Link, useRouter } from "../lib/router";
import { useRecordingUrl, RecordingCredit } from "../lib/recording";
import { RecipeView } from "./RecipeView";
import { FamilyEditor } from "./FamilyEditor";
import "./family-book.css";

type Props = ComponentProps<typeof RecipeView> & { source: FamilyEntry["source"] };

function entryId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, "0")).join("");
}

/** Tab-scoped hand-off so a freshly saved copy can confirm the save after navigation. */
const SAVED_NOTICE = "virasat:saved-notice";

function takeNotice(id: string | undefined) {
  try {
    if (id && sessionStorage.getItem(SAVED_NOTICE) === id) return "Saved to My cookbook in this browser.";
  } catch { /* Tab storage can be disabled. */ }
  return "";
}

export function FamilyBook({ source, family, ...view }: Props) {
  const { navigate } = useRouter();
  const [current, setCurrent] = useState(family);
  const [notice, setNotice] = useState(() => takeNotice(family?.id));
  useEffect(() => {
    try { sessionStorage.removeItem(SAVED_NOTICE); } catch { /* ignore */ }
  }, []);
  const [editing, setEditing] = useState<{ edits: FamilyEdits; stepIndex: number } | null>(null);
  const notes = useRef(new Map<string, string>());
  const trigger = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);
  const reader = useRef<HTMLDivElement>(null);
  const original = current?.original ?? view.recipe;

  function openEditor(stepIndex = 0) {
    returnFocus.current = document.activeElement instanceof HTMLElement &&
      reader.current?.contains(document.activeElement) ? document.activeElement : trigger.current;
    const player = reader.current?.querySelector("video");
    if (player && !player.paused) player.pause();
    const initial = current?.edits ?? initialEdits(original);
    if (!current) {
      for (const step of original.steps) {
        if (!step.question) continue;
        let answer = notes.current.get(step.id);
        if (answer === undefined) {
          try {
            answer = sessionStorage.getItem(`virasat:${view.notesKey}:${step.id}`) ?? "";
          } catch { /* Tab storage can be disabled. */ }
        }
        if (answer?.trim()) initial.steps.push({ stepId: step.id, answer: answer.trim() });
      }
    }
    setEditing({ edits: initial, stepIndex });
  }

  function closeEditor() {
    setEditing(null);
    requestAnimationFrame(() => returnFocus.current?.focus());
  }

  function save(edits: FamilyEdits) {
    if (current && getEntry(current.id)?.updatedAt !== current.updatedAt) {
      throw new Error("This recipe changed in another tab. Reopen it from the vault before editing.");
    }
    const next = parseFamilyEntry({
      version: 1, source, original, edits, id: current?.id ?? entryId(),
      updatedAt: Math.max(Date.now(), (current?.updatedAt ?? 0) + 1),
    });
    saveEntry(next);
    if (current) {
      setCurrent(next);
      setEditing(null);
      setNotice("Your changes are saved in My cookbook, in this browser.");
    } else {
      try { sessionStorage.setItem(SAVED_NOTICE, next.id); } catch { /* The save still succeeded. */ }
      navigate("/vault/" + next.id);
    }
  }

  return (
    <>
      <div className="wrap">
        <p className="family-notice" aria-live="polite">
          {!editing && notice && <><span aria-hidden="true">✓ </span>{notice}</>}
        </p>
      </div>
      {editing && (
        <div className="wrap family-form">
          <p className="fineprint">Saving keeps the recipe text and family notes in this browser.
            Videos and photos stay out of My cookbook. Clearing site data removes saved recipes.</p>
          <FamilyEditor winter={source === "winter"} original={original} initial={editing.edits}
            initialStep={editing.stepIndex} onSave={save} onCancel={closeEditor} />
        </div>
      )}
      <div ref={reader} hidden={!!editing} className="family-reader">
        <RecipeView {...view} winter={source === "winter"} recipe={current ? familyRecipe(current) : original} family={current}
          onReviewAnswer={openEditor}
          onNote={(id, value) => notes.current.set(id, value)}
          familyActions={<>
            <Link to="/vault" className="btn btn--quiet">My cookbook</Link>
            <button type="button" ref={trigger} className="btn btn--secondary" onClick={() => openEditor()}>
              {current ? "Edit family recipe" : "Save a family copy"}
            </button>
          </>} />
      </div>
    </>
  );
}

export function SavedRecipe({ id }: { id: string }) {
  let entry: FamilyEntry | null;
  try {
    entry = getEntry(id);
  } catch {
    return <MissingEntry message="This browser blocked access to saved recipes." />;
  }
  if (!entry) return <MissingEntry message="This recipe is unavailable in this browser." />;
  return <SavedReader key={id} entry={entry} />;
}

function SavedReader({ entry }: { entry: FamilyEntry }) {
  const recorded = entry.source === "recording";
  const clipUrl = useRecordingUrl(recorded);
  return <FamilyBook family={entry} source={entry.source} recipe={entry.original}
    notesKey={`family:${entry.id}`} subtitle="Family copy · saved in this browser"
    videoUrl={recorded ? clipUrl : undefined}
    recordingCredit={recorded ? <RecordingCredit /> : undefined} />;
}

function MissingEntry({ message }: { message: string }) {
  return <div className="wrap page-state"><h1 className="h2">{message}</h1>
    <Link to="/vault" className="btn btn--primary">Return to My cookbook</Link></div>;
}
