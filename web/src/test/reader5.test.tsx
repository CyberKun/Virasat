import { afterEach, describe, expect, it } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { MOMENTS_SHOWN, RecipeView } from "../components/RecipeView";
import type { Recipe } from "../lib/api";
import { initialEdits, type FamilyEntry } from "../lib/family";
import { recording } from "../lib/recording";
import { saveEntry } from "../lib/vault";
import { demo, json, mockFetch, realRecipe } from "./helpers";

afterEach(() => localStorage.clear());

const at = (path: string) => window.history.replaceState(null, "", path);

function entry(patch: Partial<FamilyEntry> = {}): FamilyEntry {
  return { version: 1, id: "e1", source: "upload", updatedAt: 100, original: recording,
    edits: initialEdits(recording), ...patch };
}

describe("recipe reader focus", () => {
  it("opens the saved recording on its matched step with evidence open and sources marked", () => {
    at("/recording");
    const { container } = render(<App />);
    expect(screen.getByText("Step 4 of 4")).toBeInTheDocument();
    const step = screen.getByRole("article");
    expect(within(step).getByRole("heading", { level: 2, name: recording.steps[3].instruction }))
      .toBeInTheDocument();
    expect(within(step).getByRole("button", { name: /see the evidence/i }))
      .toHaveAttribute("aria-expanded", "true");
    expect(within(step).getByText("What the cook said")).toBeInTheDocument();
    expect(within(step).getByText("What the model saw")).toBeInTheDocument();
    expect(within(step).queryByText("What family changed")).toBeNull();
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

  it("keeps the halwa sample checkpoint and labels", async () => {
    mockFetch({ "/api/demo": () => json(200, demo) });
    at("/demo");
    render(<App />);
    expect(await screen.findByText(/Illustrative sample/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Check your pan" })).toBeInTheDocument();
    expect(screen.getByText("Move on when")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Step 1:/ }));
    expect(screen.getByRole("button", { name: "Go to step 2" })).toBeInTheDocument();
  });
});
