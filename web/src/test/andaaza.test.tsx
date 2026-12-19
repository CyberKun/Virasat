import { afterEach, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FamilyBook } from "../components/FamilyBook";
import { RecipeView } from "../components/RecipeView";
import { listEntries } from "../lib/vault";
import { parseRecipe } from "../lib/api";
import { demo, realRecipe } from "./helpers";

afterEach(() => localStorage.clear());

it("replays a timer and its sensory question separately and saves the family answer", async () => {
  const user = userEvent.setup();
  const recipe = parseRecipe(realRecipe());
  const step = recipe.steps[2];
  step.question = "दादी, दूध कितना सूखना चाहिए?";
  step.questionAt = 38;
  step.questionKind = "texture";
  step.evidence.push({source:"speech", at:38, text:"दूध सूखने पर देखिए।"});
  step.captions = [{at:32, confirmedAt:33, kind:"timer", text:"Cook it for 8-10 mins"}];
  const { container } = render(<FamilyBook source="upload" recipe={parseRecipe(recipe)} initialStepId="s3"
    notesKey="reduction" videoUrl="blob:clip" />);
  expect(screen.queryByRole("group", {name:"Example amounts"})).toBeNull();
  await user.click(screen.getByRole("button", {name:/Replay caption Cook it for 8-10 mins/}));
  expect(container.querySelector("video")?.currentTime).toBe(32);
  await user.click(screen.getByRole("button", {name:/Replay at 0:38/}));
  expect(container.querySelector("video")?.currentTime).toBe(38);
  expect(screen.getByLabelText(step.question)).toHaveAttribute("placeholder", expect.stringContaining("नमी"));
  await user.type(screen.getByLabelText(step.question), "दूध अलग न दिखे");
  await user.click(screen.getByRole("button", {name:/Review & save/}));
  await user.click(screen.getByRole("button", {name:"Save corrections"}));
  const [entry] = listEntries();
  expect(entry.original.steps[2]).toEqual(step);
  expect(entry.edits.steps).toContainEqual({stepId:"s3", answer:"दूध अलग न दिखे"});
});

it("offers English guidance without suggesting a quantity for an unmeasured ingredient", () => {
  const recipe = parseRecipe(realRecipe());
  const step = recipe.steps[2];
  step.question = "Dadi, how much do you add here?";
  step.questionKind = "amount";
  step.questionAt = step.evidence.find(ev => ev.source === "speech")!.at;
  render(<RecipeView recipe={parseRecipe(recipe)} initialStepId="s3" notesKey="english" />);
  expect(screen.getByLabelText(step.question)).toHaveAttribute("placeholder", "Name each ingredient, amount and unit");
  expect(screen.queryByRole("group", {name:"Example amounts"})).toBeNull();
});

it("rejects unsupported question timestamps and captions from a single frame", () => {
  const recipe = parseRecipe(realRecipe());
  recipe.steps[2].questionKind = "timing";
  recipe.steps[2].questionAt = 299;
  expect(() => parseRecipe(recipe)).toThrow();
  recipe.steps[2].questionAt = 30;
  recipe.steps[2].captions = [{at:32, confirmedAt:32, kind:"timer", text:"Cook for 5 mins"}];
  expect(() => parseRecipe(recipe)).toThrow();
});

it("replays speech and saves a confirmed amount separately from the evidence", async () => {
  const user = userEvent.setup();
  const recipe = parseRecipe(realRecipe());
  const { container } = render(<FamilyBook source="upload" recipe={recipe} initialStepId="s3"
    notesKey="ghee" videoUrl="blob:clip" />);
  await user.click(screen.getByRole("button", {name: /Replay at 0:30/}));
  expect(container.querySelector("video")?.currentTime).toBe(30);
  await user.click(screen.getByRole("button", {name: "Ask Dadi later"}));
  expect(sessionStorage.getItem("virasat:ghee:s3")).toBeNull();
  await user.click(screen.getByRole("button", {name: "1 tablespoon"}));
  expect(sessionStorage.getItem("virasat:ghee:s3:later")).toBeNull();
  expect(screen.getByLabelText(recipe.steps[2].question!)).toHaveValue("1 tablespoon");
  expect(listEntries()).toHaveLength(0);
  await user.click(screen.getByRole("button", {name: /Review & save/}));
  await user.click(screen.getByRole("button", {name: "Save corrections"}));
  const [entry] = listEntries();
  expect(entry.edits.steps).toContainEqual({stepId:"s3", answer:"1 tablespoon"});
  expect(entry.original.steps[2]).toEqual(recipe.steps[2]);
});

it("keeps custom amounts in the illustrated tab without offering fake playback", async () => {
  const user = userEvent.setup();
  render(<RecipeView recipe={parseRecipe(demo)} initialStepId="s3" notesKey="sample" />);
  expect(screen.queryByRole("button", {name: /Replay at/})).toBeNull();
  await user.click(screen.getByRole("button", {name: "Other amount"}));
  const field = screen.getByLabelText(demo.steps[2].question!);
  expect(field).toHaveFocus();
  await user.keyboard("आधी कटोरी");
  expect(sessionStorage.getItem("virasat:sample:s3")).toBe("आधी कटोरी");
  expect(listEntries()).toHaveLength(0);
});
