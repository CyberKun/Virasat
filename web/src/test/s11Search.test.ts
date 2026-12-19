import { describe, expect, it } from "vitest";
import fixture from "../../../integrations/opensearch/fixtures/synthetic_cookbook.json";
import pasta from "../../../contracts/pasta.json";
import { parseRecipe } from "../lib/api";
import { initialEdits, parseFamilyEntry, type FamilyEntry } from "../lib/family";
import {
  SEARCH_ALIASES,
  indexEntry,
  matchRecord,
  normalizeSearchText,
  parseSearchQuery,
  projectEntry,
  projectionTokens,
  searchIds,
  searchTokens,
} from "../lib/s11Search";

const entries: FamilyEntry[] = fixture.entries.map((e) => parseFamilyEntry(e));

describe("shared synthetic fixture", () => {
  it("is valid family data and projects exactly as the adapter expects", () => {
    expect(entries.map((e) => e.id)).toEqual(["fx-halwa", "fx-paneer", "fx-chai", "fx-dal"]);
    expect(entries.map(projectEntry)).toEqual(fixture.projections);
    for (const p of fixture.projections) {
      expect(projectionTokens(p)).toEqual((fixture.tokens as Record<string, string[]>)[p.id]);
    }
    expect(SEARCH_ALIASES).toEqual(fixture.aliases);
  });

  it.each(fixture.cases)("query %j returns the expected ids in vault order", ({ query, expected }) => {
    expect(searchIds(entries, query)).toEqual(expected);
  });
});

describe("projection", () => {
  it("uses explicit edits, keeps the original untouched and leaves evidence out", () => {
    const halwa = entries[0];
    const before = structuredClone(halwa);
    const p = projectEntry(halwa);
    expect(p.instructions[0]).toBe("Cook the carrots in desi ghee on low heat.");
    expect(JSON.stringify(p)).not.toMatch(/Grate|cardamom|Synthetic|speech|visual|upload|1766100000000/);
    expect(halwa).toEqual(before);
    expect(halwa.original.steps[0].instruction).toBe("Grate the carrots and cook them.");
  });

  it("strips URLs and handles missing optional fields", () => {
    const original = parseRecipe(pasta);
    const entry: FamilyEntry = { version: 1, id: "u", updatedAt: 1, source: "recording", original,
      edits: { ...initialEdits(original), memory: "Card at https://example.invalid/x and blob:abc, www.example.invalid ok" } };
    const p = projectEntry(entry);
    expect(p.memory).not.toMatch(/https|blob:|www\.|example/);
    expect(p.memory).toMatch(/Card at/);
    expect(p.ingredients).toEqual([]);
    expect(p.answers).toEqual([]);
    expect(p.cook).toBe("");
    expect(searchIds([entry], "semolina")).toEqual(["u"]);
    expect(searchIds([entry], "nonexistent")).toEqual([]);
  });
});

describe("normalization and matching", () => {
  it("keeps Hindi vowel marks and folds only reviewed variants", () => {
    expect(searchTokens("ज़ीरा")).toEqual(["जीरा"]);
    expect(searchTokens("चीनी")).not.toEqual(searchTokens("चिनी"));
    expect(searchTokens("२ कप, Nani’s  GHEE!!")).toEqual(["2", "कप", "nanis", "ghee"]);
    expect(normalizeSearchText("pa\u200dneer")).toBe("paneer");
    expect(normalizeSearchText("Ｐａｎｅｅｒ")).toBe("paneer");
    for (const group of SEARCH_ALIASES) for (const w of group) expect(searchTokens(w)).toEqual([w]);
    expect(SEARCH_ALIASES.flat().some((w) => /free|less|without|bina/.test(w))).toBe(false);
  });

  it("never treats absence or negation as a match", () => {
    expect(searchIds(entries, "salt")).toEqual([]); // "unsalted" is a different word
    expect(searchIds(entries, "nut-free")).toEqual([]);
    expect(searchIds(entries, "no paneer")).toEqual([]);
    expect(searchIds(entries, "without sugar")).toEqual([]);
    // Literal text is found even next to punctuation; it is a text match, not an exclusion.
    expect(searchIds(entries, "-paneer")).toEqual(["fx-paneer"]);
  });

  it("reports where a word was found and keeps substring matches label-free", () => {
    const [halwa, , chai] = entries.map(indexEntry);
    expect(matchRecord(chai, parseSearchQuery("cardamom"))).toEqual({ matched: true, fields: ["answers"] });
    expect(matchRecord(halwa, parseSearchQuery("घी"))).toEqual({ matched: true, fields: ["ingredients", "instructions"] });
    expect(matchRecord(halwa, parseSearchQuery("gajar"))).toEqual({ matched: true, fields: [] });
    expect(matchRecord(halwa, parseSearchQuery(""))).toEqual({ matched: true, fields: [] });
  });

  it("is deterministic", () => {
    expect(entries.map(projectEntry)).toEqual(entries.map(projectEntry));
    expect(searchIds(entries, "milk")).toEqual(searchIds([...entries], "milk"));
  });
});
