import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import fixture from "../../../integrations/opensearch/fixtures/synthetic_cookbook.json";
import { parseFamilyEntry } from "../lib/family";
import { RouterProvider } from "../lib/router";
import * as search from "../lib/s11Search";
import { VAULT_PREFIX, listEntries, saveEntry } from "../lib/vault";
import { VaultPage } from "../pages/VaultPage";

const page = () => render(<RouterProvider><VaultPage /></RouterProvider>);
const titles = () => screen.queryAllByRole("heading", { level: 3 }).map((h) => h.textContent);

beforeEach(() => {
  localStorage.clear();
  for (const e of fixture.entries) saveEntry(parseFamilyEntry(e));
});
afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

it("finds recipes by ingredient, cue and family answer in English and Hindi", async () => {
  const user = userEvent.setup();
  const stored = Object.fromEntries(Object.keys(localStorage).map((k) => [k, localStorage.getItem(k)]));
  page();
  const box = screen.getByRole("searchbox", { name: "Search your recipes" });
  expect(box).toHaveAttribute("placeholder", "Title, ingredient, step or family answer");

  await user.type(box, "पनीर");
  expect(titles()).toEqual(["Paneer bhurji"]);
  expect(screen.getByText("1 of 4 recipes match")).toBeInTheDocument();
  expect(screen.getByText("Found in original title, ingredients, steps")).toBeInTheDocument();

  await user.clear(box);
  await user.type(box, "cardamom");
  expect(titles()).toEqual(["Dadi’s adrak chai"]);
  expect(within(screen.getByRole("listitem")).getByText("Found in family answers")).toBeInTheDocument();

  await user.clear(box);
  await user.type(box, "milk");
  expect(titles()).toEqual(["Nani's gajar halwa", "Dadi’s adrak chai"]);
  await user.selectOptions(screen.getByLabelText("Sort by"), "Title A–Z");
  expect(titles()).toEqual(["Dadi’s adrak chai", "Nani's gajar halwa"]);

  await user.clear(box);
  await user.type(box, "salt");
  expect(screen.getByText("No saved recipe matches “salt”.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Clear search" }));
  expect(box).toHaveFocus();
  expect(titles()).toHaveLength(4);
  expect(screen.queryByText(/^Found in/)).toBeNull();

  // Searching never writes storage.
  expect(Object.fromEntries(Object.keys(localStorage).map((k) => [k, localStorage.getItem(k)]))).toEqual(stored);
});

it("indexes saved recipes once per load, not on every keystroke", async () => {
  const user = userEvent.setup();
  const spy = vi.spyOn(search, "indexEntry");
  page();
  const built = spy.mock.calls.length;
  expect(built).toBeGreaterThanOrEqual(4);
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "winter evening");
  expect(spy.mock.calls.length).toBe(built);
  expect(titles()).toEqual(["Dadi’s adrak chai"]);
});

it("keeps removal working on a filtered list", async () => {
  const user = userEvent.setup();
  page();
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "jeera");
  expect(titles()).toEqual(["Moong daal"]);
  await user.click(screen.getByRole("button", { name: /^Remove Moong daal/ }));
  await user.click(screen.getByRole("button", { name: "Remove recipe" }));
  expect(listEntries().map((e) => e.id)).toEqual(["fx-halwa", "fx-paneer", "fx-chai"]);
  expect(localStorage.getItem(`${VAULT_PREFIX}fx-dal`)).toBeNull();
  expect(screen.getByText("No saved recipe matches “jeera”.")).toBeInTheDocument();
});
