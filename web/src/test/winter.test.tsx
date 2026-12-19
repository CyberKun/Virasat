import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { initialEdits } from "../lib/family";
import { listEntries, saveEntry } from "../lib/vault";
import { parseRecipe } from "../lib/api";
import winter from "../../../contracts/winter.json";

// Reopen a real v1 entry rather than publishing a built-in recipe route.
function openLegacyCopy() {
  const original = parseRecipe(winter);
  saveEntry({ version: 1, id: "legacy", source: "winter", updatedAt: 100, original, edits: initialEdits(original) });
  history.replaceState({}, "", "/vault/legacy");
  return render(<App />);
}

it("links the Hindi summary to the original and keeps family answers separate", async () => {
  const user = userEvent.setup();
  localStorage.clear();
  sessionStorage.clear();
  const recipe = parseRecipe(winter);
  expect(recipe.steps).toHaveLength(14);
  expect(recipe.measurements).toHaveLength(7);
  expect(recipe.steps.flatMap(s => s.captions ?? [])).toHaveLength(11);
  expect(recipe.steps.filter(s => s.question)).toHaveLength(10);
  const {container} = openLegacyCopy();
  await user.click(screen.getByRole("button", { name: /^Step 6:/ }));
  expect(container.querySelector("video,iframe")).toBeNull();
  expect(screen.getByRole("link", {name:/YouTube · 1:38/})).toHaveAttribute("href",
    "https://www.youtube.com/watch?v=Itmgm80jDJA&t=98s");
  await user.click(screen.getByRole("button",{name:/Step 8:/}));
  expect(screen.getByRole("link",{name:/YouTube · 2:01/})).toHaveAttribute("href",
    "https://www.youtube.com/watch?v=Itmgm80jDJA&t=121s");
  await user.click(screen.getByRole("button", { name: /Add the family’s answer/ }));
  await user.type(screen.getByRole("textbox", { name: /Your answer/ }), "Keep stirring");
  expect(screen.getByRole("textbox", {name:/Your answer/})).toHaveValue("Keep stirring");
  expect(screen.getByRole("heading", {name:"Step 8 of 14"})).toBeVisible();
  await user.click(screen.getByRole("button", {name:"Save corrections"}));
  expect(listEntries()[0].source).toBe("winter");
  expect(listEntries()[0].edits.steps).toContainEqual({stepId:"s7",answer:"Keep stirring"});
  expect(listEntries()[0].original).toEqual(recipe);
  history.replaceState({}, "", "/");
  localStorage.clear();
  sessionStorage.clear();
});

// ---- Sprint 7 · winter notebook reader -----------------------------------
import { describe, afterEach } from "vitest";
import { within } from "@testing-library/react";
import { RecipeView } from "../components/RecipeView";
import type { Recipe } from "../lib/api";

const YT = "https://www.youtube.com/watch?v=Itmgm80jDJA&t=";
const winterRecipe = () => parseRecipe(structuredClone(winter));

describe("winter reader", () => {
  it("keeps the source file chronological and family questions tied to speech", () => {
    for (const step of winter.steps) {
      const times = step.evidence.map(e => e.at);
      expect(times, step.id).toEqual([...times].sort((a, b) => a - b));
      if (step.questionAt !== undefined) {
        expect(step.evidence).toContainEqual(expect.objectContaining({ source: "speech", at: step.questionAt }));
      }
    }
    const sugar = winter.steps.find(step => step.id === "s7")!;
    expect(sugar.evidence.map(e => [e.source, e.at])).toEqual([["visual", 121.45], ["speech", 128.8]]);
    expect(sugar.questionAt).toBe(128.8);
  });

  afterEach(() => {
    history.replaceState({}, "", "/");
    localStorage.clear();
    sessionStorage.clear();
  });

  it("labels step 8's earlier visual pour and later Hindi summary by source and time", async () => {
    const user = userEvent.setup();
    openLegacyCopy();
    await user.click(screen.getByRole("button", { name: /Step 8:/ }));
    const step = screen.getByRole("article");
    const sources = within(step).getByRole("region", { name: "Where this step comes from" });
    const links = within(sources).getAllByRole("link");
    expect(links).toHaveLength(2);
    // The linked summary is later than the pour, but narration can span both.
    expect(links[0]).toHaveAccessibleName(/^Visual observation YouTube · 2:01/);
    expect(links[0]).toHaveAttribute("href", `${YT}121s`);
    expect(links[1]).toHaveAccessibleName(/^Hindi summary YouTube · 2:08/);
    expect(links[1]).toHaveAttribute("href", `${YT}128s`);
    // The existing link names still resolve uniquely.
    expect(screen.getByRole("link", { name: /YouTube · 2:01/ })).toBe(links[0]);
    expect(screen.getByRole("link", { name: /YouTube · 2:08/ })).toBe(links[1]);
    // The visual note repeats the detector's word only; it never names an ingredient.
    const seen = links[0].closest("li")!;
    expect(seen).toHaveTextContent("Detected in a frame: Pouring");
    expect(seen.textContent).not.toMatch(/sugar|cardamom|चीनी/i);
    expect(within(step).getByText(/frame at 2:01.*later moment at 2:08/))
      .toBeInTheDocument();
    // The Hindi text is a labelled summary, never presented as a quotation.
    const summary = within(step).getByText(winter.steps[7].evidence.find(e => e.source === "speech")!.text);
    expect(summary).toHaveAttribute("lang", "hi");
    expect(summary.closest("q")).toBeNull();
    expect(within(step).getByText(/Reviewed Hindi summary/)).toBeInTheDocument();
    // OCR captions are labelled separately from narration and the visual observation.
    expect(within(step).getByRole("link", { name: /^Caption YouTube · 2:07/ }))
      .toHaveAttribute("href", `${YT}127s`);
    expect(within(step).getByText(/edited the English steps and Hindi summaries/)).toBeInTheDocument();
  });

  it("orders evidence by time for any step, without step-specific rules", () => {
    const recipe = winterRecipe();
    const later: Recipe = { ...recipe, steps: [{ id: "x1", instruction: "Stir.", cue: "Watch it.",
      evidence: [{ source: "speech", at: 30, text: "चलाते रहें।" }, { source: "visual", at: 41, text: "Stirring" }] }] };
    const { unmount } = render(<RecipeView winter recipe={later} notesKey="a" />);
    let links = within(screen.getByRole("region", { name: "Where this step comes from" })).getAllByRole("link");
    expect(links.map((l) => l.getAttribute("href"))).toEqual([`${YT}30s`, `${YT}41s`]);
    expect(screen.queryByText(/later moment at/)).toBeNull();
    unmount();
    const earlier = { ...later, steps: [{ ...later.steps[0], evidence: [later.steps[0].evidence[0],
      { source: "visual" as const, at: 22.9, text: "Stirring" }] }] };
    render(<RecipeView winter recipe={earlier} notesKey="b" />);
    links = within(screen.getByRole("region", { name: "Where this step comes from" })).getAllByRole("link");
    expect(links[0]).toHaveAccessibleName(/^Visual observation YouTube · 0:22/);
    expect(screen.getByText(/frame at 0:22.*later moment at 0:30/)).toBeInTheDocument();
  });

  it("lists all seven on-screen measurements unchanged, in order, with repeated ghee kept separate", () => {
    openLegacyCopy();
    const region = screen.getByRole("region", { name: "On-screen measurements" });
    const rows = within(region).getAllByRole("listitem");
    expect(rows).toHaveLength(7);
    winter.measurements.forEach((m, i) => {
      expect(within(rows[i]).getByText(m.ingredient)).toBeInTheDocument();
      expect(within(rows[i]).getByText(`${m.amount} ${m.unit}`)).toBeInTheDocument();
      expect(within(rows[i]).getByRole("link")).toHaveAttribute("href", `${YT}${Math.floor(m.at)}s`);
      expect(within(rows[i]).getByRole("link")).toHaveAccessibleName(/^On-screen label YouTube/);
    });
    expect(rows.filter((r) => /ghee/i.test(r.textContent ?? ""))).toHaveLength(2);
    expect(within(region).getByText(/Family edits never change\s+these readings/)).toBeInTheDocument();
    expect(screen.getAllByText(/Reviewed notes/).length).toBeGreaterThan(0);
    expect(screen.getByText(/analysed the video from Kabita’s Kitchen locally/)).toBeInTheDocument();
    expect(screen.getByText(/does not process video/)).toBeInTheDocument();
  });

  it("shows done, current and upcoming steps and keeps keyboard and cook-along controls", async () => {
    const user = userEvent.setup();
    openLegacyCopy();
    const nav = screen.getByRole("navigation", { name: "Steps" });
    const dots = within(nav).getAllByRole("button");
    expect(dots).toHaveLength(14);
    expect(dots[0]).toHaveAttribute("aria-current", "step");
    await user.click(dots[5]);
    expect(dots[5]).toHaveAttribute("aria-current", "step");
    expect(dots.filter((d) => d.classList.contains("is-done"))).toHaveLength(5);
    expect(screen.getByText("Step 6 of 14")).toBeVisible();
    expect(within(nav).getByText("Step 6 of 14")).toBeInTheDocument();
    expect(screen.queryByText("Now · step 6/14")).toBeNull();

    dots[7].focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("heading", { level: 2, name: winter.steps[7].instruction })).toHaveFocus();
    expect(dots.filter((d) => d.classList.contains("is-done"))).toHaveLength(7);

    await user.click(screen.getByRole("button", { name: "Cook along" }));
    expect(screen.getByRole("status")).toHaveTextContent("Esc to leave");
    expect(screen.getByText(winter.steps[8].instruction, { selector: ".reader7-upnext span" }))
      .toBeInTheDocument();
    await user.keyboard("{ArrowRight}");
    expect(screen.getByText("Step 9 of 14")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Next/ }));
    expect(screen.getByText("Step 10 of 14")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Cook along" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByText(/^Up next/)).toBeNull();
  });
});
