/**
 * Sprint 11 cookbook search, entirely in the browser.
 *
 * - projectEntry turns one valid FamilyEntry into the minimal text that search may see:
 *   titles, cook, memory, measurements, the family's current instructions and cues, and
 *   family answers. Explicit edits replace the original step text. Evidence, timestamps,
 *   questions, source labels and anything URL-like are left out. The entry is not changed.
 * - Search keeps the previous behaviour as a superset: a substring of the edited title, cook,
 *   memory or original title still matches exactly as before.
 * - The other fields match whole normalized words only. There is no stemming, prefix or fuzzy
 *   matching, so "salt" never finds "unsalted" and "चिनी" never finds "चीनी".
 * - A few reviewed bilingual aliases (paneer/पनीर, chai/चाय, ...) widen one word to its
 *   spelling variants. Every query word must match somewhere in the recipe.
 * - A match means the text was found. Absence of a word never implies a recipe is free of it.
 *
 * integrations/opensearch/virasat_search.py mirrors normalizeSearchText, searchTokens and
 * SEARCH_ALIASES. The shared synthetic fixture checks that both stay identical.
 */
import type { FamilyEntry } from "./family";

export const SEARCH_LIST_FIELDS = ["ingredients", "instructions", "cues", "answers"] as const;
export const SEARCH_TEXT_FIELDS = ["title", "originalTitle", "cook", "memory"] as const;
export type SearchListField = (typeof SEARCH_LIST_FIELDS)[number];
export type SearchField = (typeof SEARCH_TEXT_FIELDS)[number] | SearchListField;
export const SEARCH_FIELDS: readonly SearchField[] = [...SEARCH_TEXT_FIELDS, ...SEARCH_LIST_FIELDS];

/** The only data search uses. The optional OpenSearch adapter accepts exactly these fields. */
export interface SearchProjection {
  id: string;
  title: string;
  originalTitle: string;
  cook: string;
  memory: string;
  ingredients: string[];
  instructions: string[];
  cues: string[];
  answers: string[];
}

/**
 * Reviewed spelling variants and direct translations of common ingredients and dishes.
 * Each group is symmetric. Words here are already normalized single tokens.
 * Never add "-free", "-less" or "without" forms: an alias must not change meaning.
 */
export const SEARCH_ALIASES: readonly (readonly string[])[] = [
  ["paneer", "पनीर"],
  ["chai", "chay", "चाय"],
  ["ghee", "घी"],
  ["dal", "daal", "दाल"],
  ["aloo", "alu", "आलू"],
  ["gajar", "carrot", "गाजर"],
  ["chini", "cheeni", "sugar", "चीनी"],
  ["doodh", "dudh", "milk", "दूध"],
  ["elaichi", "ilaichi", "cardamom", "इलायची"],
  ["jeera", "zeera", "cumin", "जीरा"],
  ["haldi", "turmeric", "हल्दी"],
  ["adrak", "ginger", "अदरक"],
  ["halwa", "halva", "हलवा"],
  ["kheer", "खीर"],
];

const ZERO_WIDTH = /[\u200B-\u200D\u2060\uFEFF]/g;
const APOSTROPHES = /['\u2019\u02BC]/g;
const NUKTA = /\u093C/g;
const DEVANAGARI_DIGIT = /[\u0966-\u096F]/g;
const WORD = /[\p{L}\p{M}\p{N}]+/gu;
const URLISH = /\b(?:https?|blob|data|file):\S*|\bwww\.\S+/gi;

/**
 * NFKC, lower case, no zero-width joiners or apostrophes, Devanagari digits as ASCII and the
 * nukta dropped (ज़ीरा and जीरा are common spellings of one word). Vowel signs and virama are
 * kept, so different vowels stay different words.
 */
export function normalizeSearchText(text: string): string {
  return text
    .normalize("NFKC")
    .toLowerCase()
    .replace(ZERO_WIDTH, "")
    .replace(APOSTROPHES, "")
    .replace(NUKTA, "")
    .replace(DEVANAGARI_DIGIT, (d) => String(d.charCodeAt(0) - 0x0966));
}

/** Words are runs of letters, combining marks and digits; everything else separates them. */
export function searchTokens(text: string): string[] {
  return normalizeSearchText(text).match(WORD) ?? [];
}

const aliasOf = new Map<string, readonly string[]>();
for (const group of SEARCH_ALIASES) for (const word of group) aliasOf.set(word, group);

/** The previous vault search folding, kept for the title, cook and memory substring match. */
const legacyFold = (text: string) => text.normalize("NFKC").toLocaleLowerCase();

const clean = (text: string) => text.replace(URLISH, " ").trim();
const list = (values: string[]) => values.map(clean).filter(Boolean);

/** Pure and deterministic. Reads the entry without changing it. */
export function projectEntry(entry: FamilyEntry): SearchProjection {
  const { original, edits } = entry;
  const changes = new Map(edits.steps.map((s) => [s.stepId, s]));
  return {
    id: entry.id,
    title: clean(edits.title),
    originalTitle: clean(original.title),
    cook: clean(edits.cook),
    memory: clean(edits.memory),
    ingredients: list((original.measurements ?? []).map((m) => `${m.amount} ${m.unit} ${m.ingredient}`)),
    instructions: list(original.steps.map((s) => changes.get(s.id)?.instruction ?? s.instruction)),
    cues: list(original.steps.map((s) => changes.get(s.id)?.cue ?? s.cue)),
    answers: list(original.steps.map((s) => changes.get(s.id)?.answer ?? "")),
  };
}

/** Sorted unique words of a projection, the same list the adapter stores as `tokens`. */
export function projectionTokens(p: SearchProjection): string[] {
  const words = new Set<string>();
  for (const field of SEARCH_FIELDS) {
    const value = p[field];
    for (const text of typeof value === "string" ? [value] : value) for (const w of searchTokens(text)) words.add(w);
  }
  return [...words].sort();
}

export interface SearchRecord {
  id: string;
  /** Previous search text: edited title, cook, memory and original title. */
  legacy: string;
  fields: Record<SearchField, ReadonlySet<string>>;
  words: ReadonlySet<string>;
}

/** Build once per loaded entry, not per keystroke. */
export function indexEntry(entry: FamilyEntry): SearchRecord {
  const p = projectEntry(entry);
  const fields = {} as Record<SearchField, ReadonlySet<string>>;
  const words = new Set<string>();
  for (const field of SEARCH_FIELDS) {
    const value = p[field];
    const set = new Set<string>();
    for (const text of typeof value === "string" ? [value] : value) {
      for (const w of searchTokens(text)) {
        set.add(w);
        words.add(w);
      }
    }
    fields[field] = set;
  }
  const { title, cook, memory } = entry.edits;
  return { id: entry.id, legacy: legacyFold([title, cook, memory, entry.original.title].join(" ")), fields, words };
}

export interface SearchQuery {
  /** Empty means "show everything". */
  legacy: string;
  /** One list of accepted spellings per distinct query word. */
  terms: (readonly string[])[];
}

export function parseSearchQuery(query: string): SearchQuery {
  const seen = new Set<string>();
  const terms: (readonly string[])[] = [];
  for (const word of searchTokens(query)) {
    if (seen.has(word)) continue;
    seen.add(word);
    terms.push(aliasOf.get(word) ?? [word]);
  }
  return { legacy: legacyFold(query.trim()), terms };
}

export interface SearchMatch {
  matched: boolean;
  /** Fields where a query word was found, in SEARCH_FIELDS order. Empty for substring and empty-query matches. */
  fields: SearchField[];
}

const NO_MATCH: SearchMatch = { matched: false, fields: [] };
const SHOW: SearchMatch = { matched: true, fields: [] };

export function matchRecord(record: SearchRecord, query: SearchQuery): SearchMatch {
  if (!query.legacy || record.legacy.includes(query.legacy)) return SHOW;
  if (query.terms.length === 0) return NO_MATCH;
  for (const term of query.terms) if (!term.some((w) => record.words.has(w))) return NO_MATCH;
  const fields = SEARCH_FIELDS.filter((f) => query.terms.some((term) => term.some((w) => record.fields[f].has(w))));
  return { matched: true, fields };
}

/** Matching ids in input order. Used by the parity tests. */
export function searchIds(entries: readonly FamilyEntry[], query: string): string[] {
  const q = parseSearchQuery(query);
  return entries.map(indexEntry).filter((r) => matchRecord(r, q).matched).map((r) => r.id);
}
