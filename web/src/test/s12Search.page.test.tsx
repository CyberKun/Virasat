/**
 * My cookbook with the optional local search service. The service is MOCKED (s12SearchFake.ts).
 * jsdom runs at http://localhost, so the local-app gate is open; the public build is covered in
 * s12Search.public.test.tsx.
 */
import { afterEach, beforeEach, expect, it } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import fixture from "../../../integrations/opensearch/fixtures/synthetic_cookbook.json";
import { parseFamilyEntry } from "../lib/family";
import { RouterProvider } from "../lib/router";
import { CLEANUP_KEY, CONSENT_KEY, consentedDoc } from "../lib/s12Search";
import { VAULT_PREFIX, saveEntry } from "../lib/vault";
import { VaultPage } from "../pages/VaultPage";
import { FakeService } from "./s12SearchFake";

const page = () => render(<RouterProvider><VaultPage /></RouterProvider>);
const titles = () => screen.queryAllByRole("heading", { level: 3 }).map((h) => h.textContent);
const vaultSnapshot = () =>
  Object.fromEntries(Object.keys(localStorage).filter((k) => k.startsWith(VAULT_PREFIX)).map((k) => [k, localStorage.getItem(k)]));
let fake: FakeService;

beforeEach(() => {
  localStorage.clear();
  for (const e of fixture.entries) saveEntry(parseFamilyEntry(e));
  fake = new FakeService();
});
afterEach(() => localStorage.clear());

async function turnOnWithKeyboard(user: ReturnType<typeof userEvent.setup>, labels: string[]) {
  const about = screen.getByRole("button", { name: "About local search on this computer" });
  about.focus();
  await user.keyboard("{Enter}");
  expect(about).toHaveAttribute("aria-expanded", "true");
  for (const label of labels) {
    const box = screen.getByRole("checkbox", { name: label });
    box.focus();
    await user.keyboard(" ");
    expect(box).toBeChecked();
  }
  const agree = screen.getByRole("checkbox", { name: /I understand what is copied/ });
  agree.focus();
  await user.keyboard(" ");
  const submit = screen.getByRole("button", { name: "Turn on local search" });
  expect(submit).toBeEnabled();
  await user.tab();
  expect(submit).toHaveFocus();
  await user.keyboard("{Enter}");
}

it("explains the choice and sends nothing before consent", async () => {
  const fetchSpy = fake.install();
  const user = userEvent.setup();
  page();
  expect(screen.getByText("Off. Search runs in this browser only.")).toBeInTheDocument();
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "chai");
  expect(titles()).toEqual(["Dadi’s adrak chai"]);
  await user.click(screen.getByRole("button", { name: "About local search on this computer" }));
  expect(screen.getByText(/video files, photos, raw transcripts or evidence records/)).toBeInTheDocument();
  expect(screen.getByText(/also receives your search terms/)).toBeInTheDocument();
  expect(screen.getByText(/expire after 30 minutes by default/)).toBeInTheDocument();
  expect(screen.getByText(/turn it off at any time/)).toBeInTheDocument();
  expect(screen.getByText(/only this browser searches, as it does now/)).toBeInTheDocument();
  expect(screen.getByText(/not a shared or protected account/)).toBeInTheDocument();
  // Choosing fields without agreeing still sends nothing.
  await user.click(screen.getByRole("checkbox", { name: "Recipe titles" }));
  const submit = screen.getByRole("button", { name: "Turn on local search" });
  expect(submit).toBeDisabled();
  await user.click(submit);
  await new Promise((r) => setTimeout(r, 300));
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(localStorage.getItem(CONSENT_KEY)).toBeNull();
  expect(screen.getByRole("searchbox", { name: "Search your recipes" })).toHaveAttribute("enterkeyhint", "search");
});

it("turns on with the keyboard, searches through the service and keeps vault order and labels", async () => {
  fake.install();
  fake.reverse = true; // the service answers in a different order; the page keeps the vault's
  fake.extraIds = ["fx-dal", "fx-unknown"]; // an extra engine match is added; an id not in this browser is not
  const user = userEvent.setup();
  const stored = vaultSnapshot();
  page();
  await turnOnWithKeyboard(user, ["Recipe titles", "Cook’s name", "Family memory", "Ingredients and amounts", "Steps",
    "Cooking cues", "Family answers"]);
  expect(await screen.findByText(/^On\. 4 recipes searchable by/)).toBeInTheDocument();
  const box = screen.getByRole("searchbox", { name: "Search your recipes" });
  await user.type(box, "milk");
  await waitFor(() => expect(fake.ops()).toContain("query"));
  expect(fake.calls.filter((c) => c.op === "query").at(-1)!.body).toEqual({ q: "milk" });
  await waitFor(() => expect(titles()).toEqual(["Nani's gajar halwa", "Dadi’s adrak chai", "Moong daal"]));
  expect(screen.getAllByText(/^Found in /)).toHaveLength(2); // labels come from the browser matcher
  expect(screen.getByText("Found by local search")).toBeInTheDocument();
  expect(screen.getByText("3 of 4 recipes match")).toBeInTheDocument();
  // A new keystroke drops the old answer at once; browser results show until the service replies.
  await user.type(box, "x");
  expect(titles()).toEqual([]);
  expect(vaultSnapshot()).toEqual(stored);
});

it("syncs a recipe saved in another tab and removal made here", async () => {
  fake.install();
  const user = userEvent.setup();
  page();
  await turnOnWithKeyboard(user, ["Recipe titles"]);
  await screen.findByText(/^On\. 4 recipes/);
  const extra = { ...parseFamilyEntry(fixture.entries[2]), id: "fx-new", updatedAt: 1 };
  extra.edits = { ...extra.edits, title: "Winter kheer" };
  act(() => {
    saveEntry(extra);
    window.dispatchEvent(new StorageEvent("storage", { key: VAULT_PREFIX + "fx-new" }));
  });
  await screen.findByText(/^On\. 5 recipes/);
  expect(fake.liveDocs().find((d) => d.id === "fx-new")).toEqual(consentedDoc(extra, ["title", "originalTitle"]));
  await user.click(screen.getByRole("button", { name: /^Remove Winter kheer/ }));
  await user.click(screen.getByRole("button", { name: "Remove recipe" }));
  await waitFor(() => expect(fake.calls.at(-1)).toMatchObject({ op: "remove", body: { ids: ["fx-new"] } }));
});

it("turns off, deletes the copy and stops all requests", async () => {
  fake.install();
  const user = userEvent.setup();
  page();
  await turnOnWithKeyboard(user, ["Steps"]);
  await screen.findByText(/^On\./);
  await user.click(screen.getByRole("button", { name: "Turn off and delete the copy" }));
  await screen.findByText("Off. Search runs in this browser only.");
  expect(localStorage.getItem(CONSENT_KEY)).toBeNull();
  expect(fake.ops().at(-1)).toBe("revoke");
  expect(fake.liveDocs()).toEqual([]);
  const n = fake.calls.length;
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "ghee");
  await new Promise((r) => setTimeout(r, 300));
  expect(fake.calls.length).toBe(n);
  expect(titles()).toEqual(["Nani's gajar halwa"]);
});

it("shows pending cleanup and lets the person retry", async () => {
  fake.install();
  const user = userEvent.setup();
  page();
  await turnOnWithKeyboard(user, ["Recipe titles"]);
  await screen.findByText(/^On\./);
  fake.mode.revoke = "pending";
  await user.click(screen.getByRole("button", { name: "Turn off and delete the copy" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("One earlier copy could not be confirmed deleted");
  expect(screen.getByText(/could not confirm that the copy was deleted/)).toBeInTheDocument();
  expect(localStorage.getItem(CLEANUP_KEY)).not.toBeNull();
  fake.mode.revoke = "ok";
  await user.click(screen.getByRole("button", { name: "Try deleting again" }));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(localStorage.getItem(CLEANUP_KEY)).toBeNull();
});

it("falls back honestly when the server has local search turned off", async () => {
  fake.install();
  fake.mode.session = "disabled";
  const user = userEvent.setup();
  page();
  await turnOnWithKeyboard(user, ["Recipe titles"]);
  expect(await screen.findByText(/turned off in the Virasat server/)).toBeInTheDocument();
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "पनीर");
  expect(titles()).toEqual(["Paneer bhurji"]);
  await new Promise((r) => setTimeout(r, 300));
  expect(fake.ops()).toEqual(["session"]);
});

it("restores a consented session on reload and deletes it on leaving the page", async () => {
  fake.install();
  localStorage.setItem(CONSENT_KEY, JSON.stringify({ version: 1, fields: ["title"], at: 1 }));
  const view = page();
  await screen.findByText(/^On\. 4 recipes searchable by recipe titles/);
  view.unmount();
  await waitFor(() => expect(fake.ops().at(-1)).toBe("revoke"));
  expect(fake.liveDocs()).toEqual([]);
});
