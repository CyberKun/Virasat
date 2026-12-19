import { useRef, useState } from "react";
import type { ComponentProps } from "react";
import { familyRecipe, initialEdits, parseFamilyEntry } from "../lib/family";
import type { FamilyEdits, FamilyEntry } from "../lib/family";
import { getEntry, saveEntry } from "../lib/vault";
import { Link, useRouter } from "../lib/router";
import { RECORDING_SRC, RecordingCredit } from "../lib/recording";
import { RecipeView } from "./RecipeView";
import { FamilyEditor } from "./FamilyEditor";
import "./family-book.css";

type Props = ComponentProps<typeof RecipeView> & { source: FamilyEntry["source"] };

export function FamilyBook({ source, family, ...view }: Props) {
  const { navigate } = useRouter();
  const [current, setCurrent] = useState(family);
  const [editing, setEditing] = useState<FamilyEdits | null>(null);
  const notes = useRef(new Map<string, string>());
  const trigger = useRef<HTMLButtonElement>(null);
  const reader = useRef<HTMLDivElement>(null);
  const original = current?.original ?? view.recipe;

  function openEditor() {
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
    setEditing(initial);
  }

  function closeEditor() {
    setEditing(null);
    requestAnimationFrame(() => trigger.current?.focus());
  }

  function save(edits: FamilyEdits) {
    if (current && getEntry(current.id)?.updatedAt !== current.updatedAt) {
      throw new Error("This recipe changed in another tab. Reopen it from the vault before editing.");
    }
    const next = parseFamilyEntry({
      version: 1, source, original, edits, id: current?.id ?? crypto.randomUUID(),
      updatedAt: Math.max(Date.now(), (current?.updatedAt ?? 0) + 1),
    });
    saveEntry(next);
    if (current) {
      setCurrent(next);
      setEditing(null);
    } else {
      navigate("/vault/" + next.id);
    }
  }

  return (
    <>
      {editing && (
        <div className="wrap family-form">
          <p className="fineprint">Saving keeps the recipe text and family notes in this browser.
            Videos and photos stay out of the vault. Clearing site data removes saved recipes.</p>
          <FamilyEditor original={original} initial={editing} onSave={save} onCancel={closeEditor} />
        </div>
      )}
      <div ref={reader} hidden={!!editing} className="family-reader">
        <RecipeView {...view} recipe={current ? familyRecipe(current) : original} family={current}
          onNote={(id, value) => notes.current.set(id, value)}
          familyActions={<>
            <Link to="/vault" className="btn btn--quiet">Family vault</Link>
            <button type="button" ref={trigger} className="btn btn--secondary" onClick={openEditor}>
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
  const recorded = entry.source === "recording";
  return <FamilyBook key={id} family={entry} source={entry.source} recipe={entry.original}
    notesKey={`family:${id}`} subtitle="Family copy · saved in this browser"
    videoUrl={recorded ? RECORDING_SRC : undefined}
    recordingCredit={recorded ? <RecordingCredit /> : undefined} />;
}

function MissingEntry({ message }: { message: string }) {
  return <div className="wrap page-state"><h1 className="h2">{message}</h1>
    <Link to="/vault" className="btn btn--primary">Return to family vault</Link></div>;
}
