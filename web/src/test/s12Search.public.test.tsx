/** The public demo build must never offer or contact the local search service. */
import { beforeEach, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import fixture from "../../../integrations/opensearch/fixtures/synthetic_cookbook.json";
import { parseFamilyEntry } from "../lib/family";
import { RouterProvider } from "../lib/router";
import { CLEANUP_KEY, CONSENT_KEY, LocalSearch, localSearchAllowed } from "../lib/s12Search";
import { saveEntry } from "../lib/vault";
import { VaultPage } from "../pages/VaultPage";

vi.mock("../lib/site", async (importOriginal) => ({ ...(await importOriginal<object>()), publicDemo: true }));

beforeEach(() => {
  localStorage.clear();
  for (const e of fixture.entries) saveEntry(parseFamilyEntry(e));
  // Even with consent and pending cleanup stored by a local session, the public build stays silent.
  localStorage.setItem(CONSENT_KEY, JSON.stringify({ version: 1, fields: ["title"], at: 1 }));
  localStorage.setItem(CLEANUP_KEY, JSON.stringify(["A".repeat(43)]));
});

it("makes zero search requests and shows no opt-in in public mode", async () => {
  const fetchSpy = vi.fn();
  vi.stubGlobal("fetch", fetchSpy);
  expect(localSearchAllowed({ protocol: "http:", hostname: "127.0.0.1" })).toBe(false);
  const user = userEvent.setup();
  render(<RouterProvider><VaultPage /></RouterProvider>);
  expect(screen.queryByText(/Local search service/)).toBeNull();
  await user.type(screen.getByRole("searchbox", { name: "Search your recipes" }), "chai");
  expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["Dadi’s adrak chai"]);
  window.dispatchEvent(new StorageEvent("storage", { key: CONSENT_KEY }));
  const c = new LocalSearch();
  c.start([]);
  c.enable(["title"]);
  await c.retryCleanup();
  await new Promise((r) => setTimeout(r, 300));
  expect(fetchSpy).not.toHaveBeenCalled();
});
