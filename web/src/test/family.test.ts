import { expect, it } from "vitest";
import { familyRecipe, initialEdits, parseFamilyEntry } from "../lib/family";
import { parseRecipe } from "../lib/api";
import pasta from "../../../contracts/pasta.json";

function example() {
  const original = parseRecipe(pasta);
  return { version: 1, id: "test-1", updatedAt: 123, source: "recording", original,
    edits: initialEdits(original) };
}

it("keeps family corrections separate from the original words and evidence", () => {
  const raw = example();
  raw.edits.title = "दादी की रसोई";
  raw.edits.steps.push({ stepId: "s4", instruction: "Mix gently", answer: "Use a fork" });
  const entry = parseFamilyEntry({ ...raw, file: new Blob(["private"]) });
  const result = familyRecipe(entry);
  expect(result.title).toBe(raw.edits.title);
  expect(result.steps[3].instruction).toBe("Mix gently");
  expect(result.steps[3].evidence).toEqual(raw.original.steps[3].evidence);
  result.steps[3].evidence[0].text = "changed";
  expect(entry.original.steps[3].evidence[0].text).toBe("Combine them.");
  expect(entry.original.steps[3].instruction).toBe("Combine them.");
  expect(entry).not.toHaveProperty("file");
  expect(result.draft).toBe("matched");
});

it("rejects incompatible, ambiguous or misdirected changes", () => {
  for (const patch of [{ version: 2 }, { source: "demo" }, { id: "../" }, { updatedAt: 0 }]) {
    expect(() => parseFamilyEntry({ ...example(), ...patch })).toThrow();
  }
  for (const steps of [[{stepId:"missing"}], [{stepId:"s1"}, {stepId:"s1"}],
    [{stepId:"s1", cue:" "}], [{stepId:"s1", answer:"a".repeat(2001)}]]) {
    const entry = example();
    entry.edits.steps = steps;
    expect(() => parseFamilyEntry(entry)).toThrow();
  }
});
