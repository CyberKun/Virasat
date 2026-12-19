import { parseRecipe, type Recipe } from "./api";

/** The original recipe and its evidence stay unchanged. */
export interface StepEdit {
  stepId: string;
  instruction?: string;
  cue?: string;
  answer?: string;
}

export interface FamilyEdits {
  title: string;
  cook: string;
  memory: string;
  steps: StepEdit[];
}

export interface FamilyEntry {
  version: 1;
  id: string;
  updatedAt: number;
  source: "upload" | "recording" | "winter";
  original: Recipe;
  edits: FamilyEdits;
}

export function initialEdits(recipe: Recipe): FamilyEdits {
  return { title: recipe.title, cook: "", memory: "", steps: [] };
}

function requireValid(ok: unknown): asserts ok {
  if (!ok) throw new Error("This saved recipe is incomplete or invalid.");
}

function field(value: unknown, limit = 2000, optional = false): string {
  requireValid(typeof value === "string" && value.length <= limit && (optional || value.trim()));
  return value.trim();
}

function object(value: unknown): Record<string, unknown> {
  requireValid(value && typeof value === "object" && !Array.isArray(value));
  return value as Record<string, unknown>;
}

/** Whitelist text fields. Never persist attached files, object URLs or extra properties. */
export function parseFamilyEntry(input: unknown): FamilyEntry {
  const data = object(input);
  requireValid(data.version === 1 && (data.source === "upload" || data.source === "recording" || data.source === "winter"));
  const id = field(data.id, 100);
  requireValid(/^[a-zA-Z0-9_-]+$/.test(id));
  const updatedAt = data.updatedAt;
  requireValid(typeof updatedAt === "number" && Number.isSafeInteger(updatedAt) &&
    updatedAt > 0 && updatedAt <= 8_640_000_000_000_000);
  const original = parseRecipe(data.original);
  requireValid(!original.sample && original.steps.length <= 100);
  const ids = new Set(original.steps.map(step => step.id));
  requireValid(ids.size === original.steps.length);
  const edits = object(data.edits);
  requireValid(Array.isArray(edits.steps) && edits.steps.length <= ids.size);
  const steps = edits.steps.map(raw => {
    const change = object(raw);
    const stepId = field(change.stepId);
    requireValid(ids.delete(stepId));
    const result: StepEdit = { stepId };
    for (const key of ["instruction", "cue", "answer"] as const) {
      if (change[key] !== undefined) result[key] = field(change[key]);
    }
    return result;
  });
  return { version: 1, id, updatedAt, source: data.source, original,
    edits: { title: field(edits.title), cook: field(edits.cook, 120, true),
      memory: field(edits.memory, 1000, true), steps } };
}

export function familyRecipe(entry: FamilyEntry): Recipe {
  const { original, edits } = entry;
  return { ...original, title: edits.title, steps: original.steps.map(step => {
    const change = edits.steps.find(edit => edit.stepId === step.id);
    return { ...step, instruction: change?.instruction ?? step.instruction, cue: change?.cue ?? step.cue,
      evidence: step.evidence.map(item => ({ ...item })) };
  }) };
}
