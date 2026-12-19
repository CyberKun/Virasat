import { expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { listEntries } from "../lib/vault";
import { parseRecipe } from "../lib/api";
import winter from "../../../contracts/winter.json";

it("links the Hindi summary to the original and keeps family answers separate", async () => {
  const user = userEvent.setup();
  history.replaceState({}, "", "/winter");
  localStorage.clear();
  sessionStorage.clear();
  const recipe = parseRecipe(winter);
  expect(recipe.steps).toHaveLength(14);
  expect(recipe.measurements).toHaveLength(7);
  expect(recipe.steps.flatMap(s => s.captions ?? [])).toHaveLength(11);
  expect(recipe.steps.filter(s => s.question)).toHaveLength(10);
  const {container} = render(<App />);
  expect(container.querySelector("video,iframe")).toBeNull();
  expect(screen.getByRole("link", {name:/YouTube · 1:38/})).toHaveAttribute("href",
    "https://www.youtube.com/watch?v=Itmgm80jDJA&t=98s");
  await user.click(screen.getByRole("button",{name:/Step 8:/}));
  expect(screen.getByRole("link",{name:/YouTube · 2:01/})).toHaveAttribute("href",
    "https://www.youtube.com/watch?v=Itmgm80jDJA&t=121s");
  await user.type(screen.getByLabelText(recipe.steps[7].question!), "Keep stirring");
  await user.click(screen.getByRole("button", {name:/Review & save/}));
  await user.click(screen.getByRole("button", {name:"Save corrections"}));
  expect(listEntries()[0].source).toBe("winter");
  expect(listEntries()[0].edits.steps).toContainEqual({stepId:"s7",answer:"Keep stirring"});
  expect(listEntries()[0].original).toEqual(recipe);
  history.replaceState({}, "", "/");
  localStorage.clear();
  sessionStorage.clear();
});
