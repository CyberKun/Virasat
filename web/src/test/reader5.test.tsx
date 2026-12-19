import { afterEach, describe, expect, it } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { MOMENTS_SHOWN, RecipeView } from "../components/RecipeView";
import type { Recipe } from "../lib/api";
import { initialEdits, type FamilyEntry } from "../lib/family";
import { RecordingCredit, recording } from "../lib/recording";
import { FamilyBook } from "../components/FamilyBook";
import { RouterProvider } from "../lib/router";
import { parseRecipe } from "../lib/api";
import { saveEntry } from "../lib/vault";
import { demo, realRecipe } from "./helpers";

afterEach(() => localStorage.clear());

const at = (path: string) => window.history.replaceState(null, "", path);

function entry(patch: Partial<FamilyEntry> = {}): FamilyEntry {
  return { version: 1, id: "e1", source: "upload", updatedAt: 100, original: recording,
    edits: initialEdits(recording), ...patch };
}

describe("recipe reader focus", () => {
  it("opens the processed recording on its matched step with evidence open and sources marked", () => {
    const { container } = render(<RouterProvider><FamilyBook source="recording" recipe={recording}
      initialStepId="s4" notesKey="rec" videoUrl="blob:clip" recordingCredit={<RecordingCredit />} /></RouterProvider>);
    expect(screen.getByText("Step 4 of 4")).toBeInTheDocument();
    const step = screen.getByRole("article");
    expect(within(step).getByRole("heading", { level: 2, name: recording.steps[3].instruction }))
      .toBeInTheDocument();
    expect(within(step).getByRole("button", { name: /see the evidence/i }))
      .toHaveAttribute("aria-expanded", "true");
    expect(within(step).getByText("What the cook said")).toBeInTheDocument();
    expect(within(step).getByText("What the model saw")).toBeInTheDocument();
    expect(within(step).queryByText("What family changed")).toBeNull();
    expect(screen.getByText("Processed in advance")).toBeInTheDocument();
    // The cue sits directly after the instruction.
    const heading = within(step).getByRole("heading", { level: 2 });
    expect(heading.nextElementSibling).toHaveClass("step__cue");
    expect(container.querySelector(".recipe__media video")).not.toBeNull();
    expect(screen.getByRole("link", { name: "CC BY 3.0" })).toBeInTheDocument();
  });

  it("moves through steps by keyboard and keeps focus on the new instruction", async () => {
    const user = userEvent.setup();
    const recipe = realRecipe() as Recipe;
    render(<RecipeView recipe={recipe} videoUrl="blob:x" notesKey="k" />);
    const dot = screen.getByRole("button", { name: `Step 3: ${recipe.steps[2].instruction}` });
    dot.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("heading", { level: 2, name: recipe.steps[2].instruction })).toHaveFocus();
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    screen.getByRole("button", { name: /Back/ }).focus();
    await user.keyboard(" ");
    expect(screen.getByRole("heading", { level: 2, name: recipe.steps[1].instruction })).toHaveFocus();
    const next = screen.getByRole("button", { name: /Next/ });
    next.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    expect(next).toBeDisabled();
  });

  it("shows a saved upload without a video player and with plain timestamps", async () => {
    const user = userEvent.setup();
    saveEntry(entry());
    at("/vault/e1");
    const { container } = render(<App />);
    expect(container.querySelector("video")).toBeNull();
    expect(screen.queryByRole("region", { name: "Moments in this clip" })).toBeNull();
    expect(screen.getByText(/Only the text was saved/)).toBeInTheDocument();
    expect(screen.getByText(/Cooking notes, not a complete recipe/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Replay this instruction" })).toBeNull();
    expect(screen.getByText("Check this step and its amounts with the cook.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /see the evidence/i }));
    expect(screen.getByText(/^At \d+:\d\d$/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Play from/ })).toBeNull();
  });

  it("marks only corrected steps as family changes and keeps the cook's wording", async () => {
    const user = userEvent.setup();
    saveEntry(entry({ edits: { ...initialEdits(recording), steps: [
      { stepId: "s2", cue: "जब आटा बराबर हो जाए" },
      { stepId: "s3", answer: "Two katori" },
    ] } }));
    at("/vault/e1");
    render(<App />);
    // Step 1 is unedited.
    let step = screen.getByRole("article");
    expect(within(step).queryByText("Edited by family")).toBeNull();
    expect(within(step).queryByText("What family changed")).toBeNull();
    expect(within(step).getByText("What to check")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Step 2:/ }));
    step = screen.getByRole("article");
    expect(within(step).getByText("Edited by family")).toBeInTheDocument();
    expect(within(step).getByText("Family cue")).toBeInTheDocument();
    expect(within(step).getByText("जब आटा बराबर हो जाए")).toHaveAttribute("dir", "auto");
    expect(within(step).getByText(recording.steps[1].cue)).toBeInTheDocument();
    expect(within(step).getByText("What family changed")).toBeInTheDocument();
    // The instruction itself was not edited, so no "draft" line repeats it.
    expect(within(step).queryByText(/The cook’s draft:/)).toBeNull();
    expect(screen.getByText("Family version")).toBeInTheDocument();
    // Evidence is the original.
    expect(within(step).getByText(`“${recording.steps[1].evidence[0].text}”`)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^Step 3:/ }));
    step = screen.getByRole("article");
    expect(within(step).queryByText("Edited by family")).toBeNull();
    expect(within(step).getByText("Two katori")).toBeVisible();
    expect(within(step).getByText("What family changed")).toBeInTheDocument();
  });

  it("collapses a long moments list behind a keyboard-accessible button", async () => {
    const user = userEvent.setup();
    const base = realRecipe() as Recipe;
    const steps = base.steps.map((s, i) => ({ ...s, evidence: Array.from({ length: 4 }, (_, k) => ({
      source: "speech" as const, at: i * 10 + k, text: `line ${i}-${k}` })) }));
    const recipe = { ...base, steps };
    const { container } = render(<RecipeView recipe={recipe} videoUrl="blob:x" notesKey="long" />);
    const timeline = screen.getByRole("region", { name: "Moments in this clip" });
    const toggle = within(timeline).getByRole("button", { name: "Show all 12 moments" });
    expect(12).toBeGreaterThan(MOMENTS_SHOWN);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(container.querySelector("#timeline-list")).not.toBeVisible();
    toggle.focus();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAccessibleName("Hide the moments list");
    const rows = within(container.querySelector<HTMLElement>("#timeline-list")!).getAllByRole("button");
    expect(rows).toHaveLength(12);
    await user.click(within(timeline).getByRole("button", { name: /line 2-1/ }));
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    expect(container.querySelector<HTMLVideoElement>("video")!.currentTime).toBeCloseTo(21);
    // Existing behaviour: choosing a moment on another step focuses that step.
    expect(screen.getByRole("heading", { level: 2, name: recipe.steps[2].instruction })).toHaveFocus();
    toggle.focus();
    await user.keyboard(" ");
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
  });

  it("lists on-screen ingredients with their times, and says plainly when there are none", () => {
    const base = realRecipe() as Recipe;
    const withAmounts: Recipe = { ...base, measurements: [
      { at: 12, confirmedAt: 13, ingredient: "Sugar", amount: "1/2–3/4", unit: "cup" },
      { at: 40, confirmedAt: 41, ingredient: "Cardamom (optional)", amount: "4", unit: "pods" },
    ] };
    const { unmount } = render(<RecipeView recipe={withAmounts} videoUrl="blob:x" notesKey="ing" />);
    const region = screen.getByRole("region", { name: "On-screen measurements" });
    expect(within(region).getByRole("heading", { name: "Ingredients" })).toBeInTheDocument();
    const rows = within(region).getAllByRole("listitem");
    expect(rows).toHaveLength(2);
    // Ranges and "optional" are shown exactly as read; nothing is rounded or inferred.
    expect(within(rows[0]).getByText("1/2–3/4 cup")).toBeVisible();
    expect(within(rows[1]).getByText("Cardamom (optional)")).toBeVisible();
    expect(within(region).getByText(/may be\s+misread/)).toBeInTheDocument();
    expect(within(rows[1]).getByRole("button", { name: "Replay Cardamom (optional) label at 0:40" }))
      .toBeInTheDocument();
    expect(screen.getByText("2 on-screen amounts")).toBeInTheDocument();
    unmount();
    render(<RecipeView recipe={base} notesKey="none" />);
    const none = screen.getByRole("region", { name: "Ingredients" });
    expect(none).toHaveTextContent(/No on-screen amounts were confirmed/);
    expect(screen.queryByRole("region", { name: "On-screen measurements" })).toBeNull();
  });

  it("shows legacy saved examples neutrally, with no links to retired pages", () => {
    saveEntry(entry({ source: "winter" }));
    at("/vault/e1");
    const { container } = render(<App />);
    expect(container.querySelector(".tag--real")).toHaveTextContent("Reviewed notes");
    expect(container.querySelector("main")?.textContent).not.toMatch(/winter|hackathon/i);
    const hrefs = [...container.querySelectorAll("main a")].map((a) => a.getAttribute("href"));
    expect(hrefs.some((h) => /^\/(winter|demo|recording)\b/.test(h ?? ""))).toBe(false);
    expect(screen.getAllByRole("link", { name: "My cookbook" }).some((a) => a.getAttribute("href") === "/vault"))
      .toBe(true);
  });

  it("offers to answer an open question in a saved copy and confirms the save", async () => {
    const user = userEvent.setup();
    saveEntry(entry());
    at("/vault/e1");
    render(<App />);
    const questionStep = recording.steps.findIndex((s) => s.question);
    await user.click(screen.getByRole("button", { name: new RegExp(`^Step ${questionStep + 1}:`) }));
    const step = screen.getByRole("article");
    expect(within(step).getByText(/not answered yet/)).toBeInTheDocument();
    await user.click(within(step).getByRole("button", { name: "Add the family’s answer" }));
    // The editor opens on the same step.
    expect(screen.getByRole("heading", { name: new RegExp(`step ${questionStep + 1} of`, "i") })).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: /your answer/i }), "Do katori");
    await user.click(screen.getByRole("button", { name: "Save corrections" }));
    expect(screen.getByText(/Your changes are saved in My cookbook/)).toBeInTheDocument();
    expect(within(screen.getByRole("article")).getByText(/answered/)).toBeInTheDocument();
    expect(within(screen.getByRole("article")).getByText("Do katori")).toBeVisible();
  });

  it("keeps winter ornaments decorative and removes them in cook along", async () => {
    const user = userEvent.setup();
    const recipe = realRecipe() as Recipe;
    const { container } = render(<RecipeView recipe={recipe} videoUrl="blob:x" notesKey="art" />);
    const ornaments = container.querySelectorAll(".cookbook__mark, .cookbook__ribbon");
    expect(ornaments).toHaveLength(2);
    ornaments.forEach((el) => expect(el).toHaveAttribute("aria-hidden", "true"));
    // The bookmark sits outside the step, so the cue still follows the instruction directly.
    const heading = screen.getByRole("heading", { level: 2, name: recipe.steps[0].instruction });
    expect(heading.nextElementSibling).toHaveClass("step__cue");
    await user.click(screen.getByRole("button", { name: "Cook along" }));
    expect(container.querySelectorAll(".cookbook__mark, .cookbook__ribbon")).toHaveLength(0);
    expect(screen.getByRole("heading", { level: 2, name: recipe.steps[0].instruction })).toBeVisible();
  });

  it("keeps sample labelling and the sample checkpoint", async () => {
    render(<RouterProvider><RecipeView recipe={parseRecipe(demo)} initialStepId="s2" notesKey="sample" /></RouterProvider>);
    expect(await screen.findByText(/Illustrative sample/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Check your pan" })).toBeInTheDocument();
    expect(screen.getByText("Move on when")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Step 1:/ }));
    expect(screen.getByRole("button", { name: "Go to step 2" })).toBeInTheDocument();
  });
});
