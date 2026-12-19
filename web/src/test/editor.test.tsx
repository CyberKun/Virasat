import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FamilyEditor, LIMITS } from "../components/FamilyEditor";
import { parseRecipe, type Recipe } from "../lib/api";
import { initialEdits, parseFamilyEntry, type FamilyEdits } from "../lib/family";
import pasta from "../../../contracts/pasta.json";

const hindi: Recipe = {
  title: "गाजर का हलवा",
  sample: false,
  draft: "speech",
  steps: [
    { id: "a1", instruction: "Thoda sa ghee daal do.", cue: "घी गरम हो जाए।",
      evidence: [{ source: "speech", at: 3, text: "Thoda sa ghee daal do." }] },
    { id: "b2", instruction: "Cheeni daalo.", cue: "Replay the cook’s words.",
      question: "कितनी चीनी?", evidence: [{ source: "speech", at: 30.5, text: "Bas itni si cheeni." },
        { source: "visual", at: 31, text: "A spoon over the pan." }] },
  ],
};

function setup(original: Recipe = parseRecipe(pasta), initial?: FamilyEdits,
  onSave = vi.fn<(e: FamilyEdits) => void>()) {
  const frozen = structuredClone(original);
  const onCancel = vi.fn();
  const user = userEvent.setup();
  render(<FamilyEditor original={original} initial={initial ?? initialEdits(original)}
    onSave={onSave} onCancel={onCancel} />);
  return { user, onSave, onCancel, frozen, original };
}

const field = (name: RegExp | string) => screen.getByRole("textbox", { name });
const save = () => screen.getByRole("button", { name: "Save corrections" });

describe("FamilyEditor", () => {
  it("shows the draft status, one step at a time, and the original evidence", () => {
    setup();
    expect(screen.getByRole("heading", { name: /correct this recipe/i })).toHaveFocus();
    expect(screen.getByText(/drafted from the cook’s words and a matching frame/i)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /step 1 of 4/i })).toBeInTheDocument();
    const evidence = screen.getByRole("region", { name: "Original evidence" });
    expect(within(evidence).getByText(/start with something called semolina/i)).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /evidence/i })).toBeNull();
    expect(screen.getByRole("button", { name: "Previous step" })).toBeDisabled();
  });

  it("keeps edits across steps and saves only the differences", async () => {
    const { user, onSave, original, frozen } = setup();
    await user.clear(field("Instruction"));
    await user.type(field("Instruction"), "Start with semolina flour");
    await user.click(screen.getByRole("button", { name: "Next step" }));
    expect(screen.getByRole("heading", { name: /step 2 of 4/i })).toHaveFocus();
    await user.type(field(/your answer/i), "  Two cups each  ");
    await user.click(screen.getByRole("button", { name: "Next step" }));
    await user.click(screen.getByRole("button", { name: "Next step" }));
    await user.clear(field("What to watch for"));
    await user.type(field("What to watch for"), "The flours look evenly mixed");
    await user.click(screen.getByRole("button", { name: "Previous step" }));
    await user.click(screen.getByRole("button", { name: "Previous step" }));
    await user.click(screen.getByRole("button", { name: "Previous step" }));
    expect(field("Instruction")).toHaveValue("Start with semolina flour");
    expect(screen.getByText("3 steps edited")).toBeInTheDocument();

    await user.click(save());
    expect(onSave).toHaveBeenCalledTimes(1);
    const edits = onSave.mock.calls[0][0];
    expect(edits).toEqual({ title: "Cooking notes", cook: "", memory: "", steps: [
      { stepId: "s1", instruction: "Start with semolina flour" },
      { stepId: "s2", answer: "Two cups each" },
      { stepId: "s4", cue: "The flours look evenly mixed" },
    ] });
    expect(original).toEqual(frozen);
    // The output is accepted by the shared validator.
    expect(() => parseFamilyEntry({ version: 1, id: "x", updatedAt: 1, source: "recording",
      original, edits })).not.toThrow();
  });

  it("saves no step edits when nothing changed and ignores blank answers", async () => {
    const { user, onSave } = setup();
    await user.click(screen.getByRole("button", { name: "Next step" }));
    await user.type(field(/your answer/i), "   ");
    await user.click(save());
    expect(onSave).toHaveBeenCalledWith({ title: "Cooking notes", cook: "", memory: "", steps: [] });
  });

  it("labels family edits and restores the original wording", async () => {
    const { user, onSave } = setup();
    expect(screen.queryByText("Family edit")).toBeNull();
    await user.type(field("Instruction"), " now");
    expect(screen.getAllByText("Family edit").length).toBeGreaterThan(0);
    expect(screen.getByText(/original wording/i)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /restore original instruction/i }));
    expect(field("Instruction")).toHaveFocus();
    expect(screen.queryByText("Family edit")).toBeNull();
    // Retyping the original text is not an edit either.
    await user.clear(field("Instruction"));
    await user.type(field("Instruction"), parseRecipe(pasta).steps[0].instruction + "  ");
    await user.click(save());
    expect(onSave.mock.calls[0][0].steps).toEqual([]);
  });

  it("accepts Hindi text and preserves step ids and evidence", async () => {
    const { user, onSave, original, frozen } = setup(hindi);
    expect(screen.getByText(/drafted from the cook’s words\./i)).toBeInTheDocument();
    await user.clear(field("Recipe title"));
    await user.type(field("Recipe title"), "नानी का गाजर का हलवा");
    await user.type(field(/cook’s name/i), "नानी");
    await user.type(field(/family memory/i), "हर सर्दी में बनता था");
    await user.click(screen.getByRole("button", { name: "Next step" }));
    expect(screen.getByText("Bas itni si cheeni.")).toBeInTheDocument();
    expect(screen.getByText("0:30")).toBeInTheDocument();
    await user.type(field(/कितनी चीनी/), "आधी कटोरी");
    await user.clear(field("What to watch for"));
    await user.type(field("What to watch for"), "जब तक दूध सूख न जाए");
    await user.click(save());
    expect(onSave.mock.calls[0][0]).toEqual({ title: "नानी का गाजर का हलवा", cook: "नानी",
      memory: "हर सर्दी में बनता था",
      steps: [{ stepId: "b2", cue: "जब तक दूध सूख न जाए", answer: "आधी कटोरी" }] });
    expect(original).toEqual(frozen);
  });

  it("starts from existing family edits", async () => {
    const original = parseRecipe(pasta);
    const initial = { title: "Nani’s pasta", cook: "Nani", memory: "",
      steps: [{ stepId: "s2", answer: "Two cups" }, { stepId: "s4", instruction: "Mix gently" }] };
    const { user, onSave } = setup(original, initial);
    expect(field("Recipe title")).toHaveValue("Nani’s pasta");
    await user.click(screen.getByRole("button", { name: "Next step" }));
    expect(field(/your answer/i)).toHaveValue("Two cups");
    await user.click(save());
    expect(onSave.mock.calls[0][0]).toEqual(initial);
  });

  it("requires a title, instruction and cue, and jumps to the problem", async () => {
    const { user, onSave } = setup();
    await user.clear(field("Recipe title"));
    await user.click(screen.getByRole("button", { name: "Next step" }));
    await user.clear(field("What to watch for"));
    await user.click(screen.getByRole("button", { name: "Previous step" }));
    await user.click(save());
    expect(onSave).not.toHaveBeenCalled();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Give the recipe a title.");
    expect(alert).toHaveTextContent("Step 2 needs a stopping cue");
    expect(field("Recipe title")).toHaveFocus();
    expect(field("Recipe title")).toHaveAttribute("aria-invalid", "true");
    await user.click(within(alert).getByRole("button", { name: /step 2 needs a stopping cue/i }));
    expect(screen.getByRole("heading", { name: /step 2 of 4/i })).toBeInTheDocument();
    expect(field("What to watch for")).toHaveFocus();
    await user.click(screen.getByRole("button", { name: /restore original what to watch for/i }));
    await user.type(field("Recipe title"), "Pasta");
    await user.click(save());
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave.mock.calls[0][0].title).toBe("Pasta");
  });

  it("cancels straight away when nothing changed", async () => {
    const { user, onSave, onCancel } = setup();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("asks before discarding unsaved corrections, then cancels without saving", async () => {
    const { user, onSave, onCancel } = setup();
    await user.type(field("Instruction"), " changed");
    expect(screen.getByText(/You have unsaved corrections/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onCancel).not.toHaveBeenCalled();
    const ask = screen.getByRole("group", { name: "Discard unsaved corrections?" });
    expect(within(ask).getByRole("button", { name: "Keep editing" })).toHaveFocus();
    await user.click(within(ask).getByRole("button", { name: "Keep editing" }));
    expect(screen.queryByRole("group", { name: "Discard unsaved corrections?" })).toBeNull();
    expect(field("Instruction")).toHaveValue(parseRecipe(pasta).steps[0].instruction + " changed");
    await vi.waitFor(() => expect(screen.getByRole("button", { name: "Cancel" })).toHaveFocus());
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("warns before leaving the page only while corrections are unsaved", async () => {
    const { user } = setup();
    const before = () => {
      const event = new Event("beforeunload", { cancelable: true });
      window.dispatchEvent(event);
      return event.defaultPrevented;
    };
    expect(before()).toBe(false);
    await user.type(field(/cook’s name/i), "Nani");
    expect(before()).toBe(true);
    await user.clear(field(/cook’s name/i));
    expect(before()).toBe(false);
  });

  it("shows a recoverable error when saving throws, then saves once", async () => {
    const onSave = vi.fn<(e: FamilyEdits) => void>()
      .mockImplementationOnce(() => { throw new Error("Browser storage is full."); });
    const { user } = setup(parseRecipe(pasta), undefined, onSave);
    await user.type(field(/cook’s name/i), "Laura");
    await user.click(save());
    expect(screen.getByRole("alert")).toHaveTextContent(/not saved: browser storage is full/i);
    expect(field(/cook’s name/i)).toHaveValue("Laura");
    await user.click(save());
    expect(onSave).toHaveBeenCalledTimes(2);
    expect(onSave.mock.calls[1][0].cook).toBe("Laura");
    expect(screen.getByRole("button", { name: "Saved" })).toBeDisabled();
    await user.keyboard("{Enter}");
    expect(onSave).toHaveBeenCalledTimes(2);
  });

  it("works from the keyboard and matches the storage limits", async () => {
    const { user, onSave } = setup();
    await user.tab();
    expect(field("Recipe title")).toHaveFocus();
    await user.tab();
    await user.keyboard("Laura");
    expect(field(/cook’s name/i)).toHaveValue("Laura");
    screen.getByRole("button", { name: "Next step" }).focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("heading", { name: /step 2 of 4/i })).toHaveFocus();
    expect(field("Recipe title")).toHaveAttribute("maxLength", String(LIMITS.title));
    expect(field(/cook’s name/i)).toHaveAttribute("maxLength", "120");
    expect(field(/family memory/i)).toHaveAttribute("maxLength", "1000");
    expect(field("Instruction")).toHaveAttribute("maxLength", "2000");
    field(/cook’s name/i).focus();
    await user.keyboard("{Enter}");
    expect(onSave).toHaveBeenCalledTimes(1);
  });
});
