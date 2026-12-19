import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import type { Recipe, Step } from "../lib/api";
import type { FamilyEdits, StepEdit } from "../lib/family";
import { formatTime } from "../lib/media";
import { SourceBadge } from "./Evidence";
import "./family-editor.css";

/** Same limits as parseFamilyEntry in lib/family.ts. */
export const LIMITS = { title: 2000, cook: 120, memory: 1000, step: 2000 } as const;

interface Props {
  winter?: boolean;
  original: Recipe;
  initial: FamilyEdits;
  initialStep?: number;
  onSave: (edits: FamilyEdits) => void;
  onCancel: () => void;
}

type StepField = "instruction" | "cue" | "answer";
interface Draft {
  instruction: string;
  cue: string;
  answer: string;
}
interface FieldError {
  key: string;
  stepIndex: number | null;
  message: string;
}

const DRAFT_LABEL: Record<NonNullable<Recipe["draft"]>, string> = {
  speech: "Drafted from the cook’s words",
  matched: "Drafted from the cook’s words and a matching frame",
  "vision-unavailable": "Drafted from the cook’s words. The frame check was unavailable",
};

function startingDrafts(original: Recipe, initial: FamilyEdits): Record<string, Draft> {
  const drafts: Record<string, Draft> = {};
  for (const step of original.steps) {
    const edit = initial.steps.find((e) => e.stepId === step.id);
    drafts[step.id] = {
      instruction: edit?.instruction ?? step.instruction,
      cue: edit?.cue ?? step.cue,
      answer: edit?.answer ?? "",
    };
  }
  return drafts;
}

const changed = (draft: string, original: string) => draft.trim() !== original.trim();

/** Only differences from the original, and only answers with text. */
export function collectEdits(original: Recipe, title: string, cook: string, memory: string,
  drafts: Record<string, Draft>): FamilyEdits {
  const steps: StepEdit[] = [];
  for (const step of original.steps) {
    const d = drafts[step.id];
    const edit: StepEdit = { stepId: step.id };
    if (changed(d.instruction, step.instruction)) edit.instruction = d.instruction.trim();
    if (changed(d.cue, step.cue)) edit.cue = d.cue.trim();
    if (d.answer.trim()) edit.answer = d.answer.trim();
    if (Object.keys(edit).length > 1) steps.push(edit);
  }
  return { title: title.trim(), cook: cook.trim(), memory: memory.trim(), steps };
}

function validate(original: Recipe, title: string, cook: string, memory: string,
  drafts: Record<string, Draft>): FieldError[] {
  const errors: FieldError[] = [];
  const check = (key: string, stepIndex: number | null, value: string, limit: number,
    required: string | null) => {
    if (required && !value.trim()) errors.push({ key, stepIndex, message: required });
    else if (value.trim().length > limit) {
      errors.push({ key, stepIndex, message: `Keep this under ${limit} characters.` });
    }
  };
  check("title", null, title, LIMITS.title, "Give the recipe a title.");
  check("cook", null, cook, LIMITS.cook, null);
  check("memory", null, memory, LIMITS.memory, null);
  original.steps.forEach((step, i) => {
    const d = drafts[step.id];
    check(`${step.id}:instruction`, i, d.instruction, LIMITS.step,
      `Step ${i + 1} needs an instruction. Write one or restore the original.`);
    check(`${step.id}:cue`, i, d.cue, LIMITS.step,
      `Step ${i + 1} needs a stopping cue. Write one or restore the original.`);
    check(`${step.id}:answer`, i, d.answer, LIMITS.step, null);
  });
  return errors;
}

/**
 * Inline editor for family corrections. The original recipe, its evidence
 * and draft status are shown but never changed; only differences are saved.
 */
export function FamilyEditor({ original, initial, initialStep = 0, onSave, onCancel, winter }: Props) {
  const uid = useId();
  const [title, setTitle] = useState(initial.title || original.title);
  const [cook, setCook] = useState(initial.cook);
  const [memory, setMemory] = useState(initial.memory);
  const [drafts, setDrafts] = useState(() => startingDrafts(original, initial));
  const [index, setIndex] = useState(initialStep);
  const [errors, setErrors] = useState<FieldError[]>([]);
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState(false);
  const busy = useRef(false);
  const fields = useRef(new Map<string, HTMLElement>());
  const stepHeading = useRef<HTMLHeadingElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const summary = useRef<HTMLDivElement>(null);
  const [pendingFocus, setPendingFocus] = useState<string | null>(null);
  const navigated = useRef(false);

  const step = original.steps[index];
  const draft = drafts[step.id];
  const total = original.steps.length;
  const editedSteps = useMemo(
    () => new Set(collectEdits(original, title, cook, memory, drafts).steps.map((s) => s.stepId)),
    [original, title, cook, memory, drafts],
  );
  // Unsaved work: anything that differs from what the editor opened with.
  const [baseline] = useState(() => JSON.stringify(collectEdits(original, initial.title || original.title,
    initial.cook, initial.memory, startingDrafts(original, initial))));
  const dirty = !saved && JSON.stringify(collectEdits(original, title, cook, memory, drafts)) !== baseline;
  const [discarding, setDiscarding] = useState(false);
  const keepEditing = useRef<HTMLButtonElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (discarding) keepEditing.current?.focus();
  }, [discarding]);
  // Warn before closing or reloading the tab with unsaved corrections.
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const requestCancel = () => {
    if (dirty) setDiscarding(true);
    else onCancel();
  };

  useEffect(() => heading.current?.focus(), []);
  useEffect(() => {
    if (navigated.current) stepHeading.current?.focus();
  }, [index]);
  useEffect(() => {
    if (pendingFocus) {
      fields.current.get(pendingFocus)?.focus();
      setPendingFocus(null);
    }
  }, [pendingFocus, index]);

  const errorFor = (key: string) => errors.find((e) => e.key === key);
  const register = (key: string) => (el: HTMLElement | null) => {
    if (el) fields.current.set(key, el);
    else fields.current.delete(key);
  };
  const setStep = (field: StepField, value: string) => {
    setDrafts((all) => ({ ...all, [step.id]: { ...all[step.id], [field]: value } }));
    if (errors.length) setErrors((list) => list.filter((e) => e.key !== `${step.id}:${field}`));
  };
  const go = (next: number) => {
    navigated.current = true;
    setIndex(Math.min(total - 1, Math.max(0, next)));
  };
  const jumpTo = (error: FieldError) => {
    if (error.stepIndex !== null && error.stepIndex !== index) setIndex(error.stepIndex);
    setPendingFocus(error.key);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy.current || saved) return;
    const found = validate(original, title, cook, memory, drafts);
    setErrors(found);
    setSaveError("");
    if (found.length) {
      jumpTo(found[0]);
      return;
    }
    busy.current = true;
    try {
      onSave(collectEdits(original, title, cook, memory, drafts));
      setSaved(true);
    } catch (err) {
      setSaveError(err instanceof Error && err.message
        ? `Your corrections were not saved: ${err.message} They are still here, so you can try again.`
        : "Your corrections were not saved. They are still here, so you can try again.");
      requestAnimationFrame(() => summary.current?.focus());
    } finally {
      busy.current = false;
    }
  };

  const textField = (key: string, label: string, value: string, onChange: (v: string) => void,
    opts: { limit: number; multiline?: boolean; hint?: string; originalText?: string;
      onRestore?: () => void; required?: boolean; variant?: "answer" }) => {
    const id = `${uid}-${key}`;
    const err = errorFor(key);
    const isEdited = opts.originalText !== undefined && changed(value, opts.originalText);
    const described = [opts.hint && `${id}-hint`, isEdited && `${id}-orig`, err && `${id}-err`]
      .filter(Boolean).join(" ") || undefined;
    const common = {
      id, value, dir: "auto" as const, maxLength: opts.limit, "aria-invalid": err ? true : undefined,
      "aria-describedby": described, "aria-required": opts.required || undefined,
      className: "feditor__input", ref: register(key),
      onChange: (e: { target: { value: string } }) => onChange(e.target.value),
    };
    return (
      <div className={["feditor__field", isEdited && "feditor__field--edited",
        opts.variant && `feditor__field--${opts.variant}`].filter(Boolean).join(" ")}>
        <div className="feditor__labelrow">
          <label htmlFor={id} className="feditor__label">{label}</label>
          {isEdited && <span className="feditor__mark">Family edit</span>}
        </div>
        {opts.hint && <p id={`${id}-hint`} className="feditor__hint">{opts.hint}</p>}
        {opts.multiline ? <textarea rows={3} {...common} /> : <input type="text" {...common} />}
        {err && <p id={`${id}-err`} className="feditor__error">{err.message}</p>}
        {isEdited && (
          <div className="feditor__original" id={`${id}-orig`}>
            <p className="feditor__original-text">
              <span className="feditor__original-label">Original wording: </span>
              <span dir="auto">{opts.originalText}</span>
            </p>
            <button type="button" className="btn btn--quiet feditor__restore" onClick={opts.onRestore}>
              Restore original <span className="visually-hidden">{label.toLowerCase()}</span>
            </button>
          </div>
        )}
      </div>
    );
  };

  const restoreStep = (field: "instruction" | "cue") => () => {
    setStep(field, step[field]);
    setPendingFocus(`${step.id}:${field}`);
  };
  const answerShown = Boolean(step.question) || Boolean(draft.answer);

  return (
    <form className="feditor" onSubmit={submit} noValidate aria-labelledby={`${uid}-h`}>
      <header className="feditor__head">
        <RecipeCardMark />
        <p className="eyebrow">Family corrections <span lang="hi">परिवार के सुधार</span></p>
        <h2 id={`${uid}-h`} className="feditor__title" tabIndex={-1} ref={heading}>
          Correct this recipe for your family
        </h2>
        <p className="feditor__lede">
          Write your family’s way in the margin. Each correction is kept beside the original, which
          stays as it was.
        </p>
        {original.draft && <p className="feditor__draft">{DRAFT_LABEL[original.draft]}.</p>}
      </header>

      {(errors.length > 0 || saveError) && (
        <div className="feditor__summary" role="alert" tabIndex={-1} ref={summary}>
          {saveError ? <p>{saveError}</p> : (
            <>
              <p>Please fix {errors.length === 1 ? "this" : "these"} before saving:</p>
              <ul>
                {errors.map((e) => (
                  <li key={e.key}>
                    <button type="button" className="btn btn--quiet" onClick={() => jumpTo(e)}>
                      {e.message}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      <fieldset className="feditor__group">
        <legend className="feditor__legend">About this recipe</legend>
        {textField("title", "Recipe title", title, (v) => {
          setTitle(v);
          setErrors((l) => l.filter((e) => e.key !== "title"));
        }, { limit: LIMITS.title, originalText: original.title, required: true,
          onRestore: () => { setTitle(original.title); setPendingFocus("title"); } })}
        {textField("cook", "Cook’s name (optional)", cook, setCook,
          { limit: LIMITS.cook, hint: "For example Nani or Ammi." })}
        {textField("memory", "Family memory (optional)", memory, setMemory,
          { limit: LIMITS.memory, multiline: true, hint: "When it was made, or who taught it." })}
      </fieldset>

      <fieldset className="feditor__group feditor__step">
        <legend className="visually-hidden">Step {index + 1} of {total}</legend>
        <div className="feditor__stephead">
          <h3 className="feditor__steptitle" tabIndex={-1} ref={stepHeading}>
            Step {index + 1} <span className="feditor__of">of {total}</span>
          </h3>
          {editedSteps.has(step.id) && <span className="feditor__mark">Family edit</span>}
        </div>

        {textField(`${step.id}:instruction`, "Instruction", draft.instruction,
          (v) => setStep("instruction", v),
          { limit: LIMITS.step, multiline: true, originalText: step.instruction, required: true,
            onRestore: restoreStep("instruction") })}
        {textField(`${step.id}:cue`, "What to watch for", draft.cue, (v) => setStep("cue", v),
          { limit: LIMITS.step, multiline: true, originalText: step.cue, required: true,
            onRestore: restoreStep("cue") })}
        {answerShown && textField(`${step.id}:answer`,
          step.question ? `Your answer: ${step.question}` : "Family note", draft.answer,
          (v) => setStep("answer", v),
          { limit: LIMITS.step, multiline: true, variant: "answer",
            hint: step.question ? "The video didn’t say. Leave blank if you don’t know." : undefined })}

        <OriginalEvidence step={step} sample={original.sample} winter={winter} />

        <nav className="feditor__nav" aria-label="Steps">
          <button type="button" className="btn btn--secondary" onClick={() => go(index - 1)}
            disabled={index === 0}>
            Previous step
          </button>
          <p className="feditor__progress" aria-live="polite">
            {editedSteps.size === 0 ? "No step edits yet"
              : `${editedSteps.size} ${editedSteps.size === 1 ? "step" : "steps"} edited`}
          </p>
          <button type="button" className="btn btn--secondary" onClick={() => go(index + 1)}
            disabled={index === total - 1}>
            Next step
          </button>
        </nav>
      </fieldset>

      <div className="feditor__actions">
        <button type="submit" className="btn btn--primary btn--lg" disabled={saved}>
          {saved ? "Saved" : "Save corrections"}
        </button>
        <button type="button" className="btn btn--secondary" ref={cancelButton} onClick={requestCancel}
          aria-expanded={dirty ? discarding : undefined}>
          Cancel
        </button>
        <p className="feditor__store">
          {dirty ? "You have unsaved corrections. " : ""}Saves a family copy in this browser only. The original
          words, frames and timestamps are not changed.
        </p>
        {discarding && (
          <div className="feditor__discard" role="group" aria-label="Discard unsaved corrections?">
            <p>Discard your unsaved corrections? Anything you changed since opening the editor will be lost.</p>
            <div className="feditor__discard-actions">
              <button type="button" className="btn btn--secondary" ref={keepEditing} onClick={() => {
                setDiscarding(false);
                requestAnimationFrame(() => cancelButton.current?.focus());
              }}>
                Keep editing
              </button>
              <button type="button" className="btn btn--danger" onClick={onCancel}>
                Discard changes
              </button>
            </div>
          </div>
        )}
      </div>
    </form>
  );
}

/** Decorative recipe card with a stitched margin. Hidden from assistive technology. */
function RecipeCardMark() {
  return (
    <svg className="feditor__art" viewBox="0 0 64 44" aria-hidden="true" focusable="false">
      <rect x="4" y="5" width="50" height="34" rx="2" fill="#fff" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4 12h50" stroke="currentColor" strokeWidth="1" opacity=".5" />
      <path d="M13 20h28M13 26h30M13 32h18" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" opacity=".45" />
      <path d="M44 30l12-12 3 3-12 12-4 1z" fill="#e6ede5" stroke="currentColor" strokeWidth="1.2"
        strokeLinejoin="round" />
      <path d="M9 6v32" stroke="#b95132" strokeWidth="1" strokeDasharray="2 2.5" />
    </svg>
  );
}

function OriginalEvidence({ step, sample, winter }: { step: Step; sample: boolean; winter?: boolean }) {
  return (
    <section className="feditor__evidence" aria-label="Original evidence">
      <h4 className="feditor__evidence-title">Original evidence</h4>
      <ul className="feditor__evidence-list">
        {step.evidence.map((ev, i) => (
          <li key={`${ev.source}-${ev.at}-${i}`} className="feditor__evidence-item">
            {winter && ev.source === "speech" ? <span>Hindi summary</span> : <SourceBadge source={ev.source} />}
            <span className="feditor__time">{formatTime(ev.at)}</span>
            {winter ? <span dir="auto">{ev.text}</span> : <q dir="auto">{ev.text}</q>}
          </li>
        ))}
      </ul>
      {!sample && <p className="feditor__hint">Evidence can’t be edited.</p>}
    </section>
  );
}
