import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import pasta from "../../../contracts/pasta.json";
import demo from "../../../contracts/demo.json";
import { parseRecipe } from "../lib/api";
import { initialEdits, type FamilyEntry } from "../lib/family";
import { RouterProvider } from "../lib/router";
import { VAULT_PREFIX, VaultError, getEntry, listEntries, readVault, removeEntry, saveEntry } from "../lib/vault";
import { VaultPage } from "../pages/VaultPage";

function entry(id: string, updatedAt: number, patch: Partial<FamilyEntry["edits"]> = {}, source: FamilyEntry["source"] = "recording"): FamilyEntry {
  const original = source === "recording" ? parseRecipe(pasta) : parseRecipe({ ...demo, sample: false });
  return { version: 1, id, updatedAt, source, original, edits: { ...initialEdits(original), ...patch } };
}

const quota = () => new DOMException("The quota has been exceeded.", "QuotaExceededError");

function blockStorage() {
  const original = Object.getOwnPropertyDescriptor(window, "localStorage");
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    get() {
      throw new DOMException("The operation is insecure.", "SecurityError");
    },
  });
  return () => {
    if (original) Object.defineProperty(window, "localStorage", original);
    else delete (window as { localStorage?: Storage }).localStorage;
  };
}

const page = () =>
  render(
    <RouterProvider>
      <VaultPage />
    </RouterProvider>,
  );

beforeEach(() => localStorage.clear());
afterEach(() => localStorage.clear());

describe("vault storage", () => {
  it("stores one key per entry, strips extras and survives a reload of the module", async () => {
    const withExtras = { ...entry("a1", 100), file: new Blob(["video"]), objectUrl: "blob:x" } as FamilyEntry;
    saveEntry(withExtras);
    const raw = JSON.parse(localStorage.getItem(`${VAULT_PREFIX}a1`)!);
    expect(raw).not.toHaveProperty("file");
    expect(raw).not.toHaveProperty("objectUrl");
    expect(Object.keys(localStorage)).toEqual([`${VAULT_PREFIX}a1`]);

    // A fresh copy of the module has no in-memory state: it reads storage again.
    vi.resetModules();
    const fresh = await import("../lib/vault");
    expect(fresh.getEntry("a1")?.edits.title).toBe("Cooking notes");
    expect(fresh.listEntries().map((e) => e.id)).toEqual(["a1"]);
  });

  it("lists newest first, keeps same-title recipes apart and leaves other keys alone", () => {
    localStorage.setItem("virasat:other", "keep me");
    localStorage.setItem("unrelated", "{}");
    saveEntry(entry("old", 100, { title: "Halwa" }));
    saveEntry(entry("new", 300, { title: "Halwa" }));
    saveEntry(entry("mid", 200, { title: "Dal" }));
    expect(listEntries().map((e) => e.id)).toEqual(["new", "mid", "old"]);

    removeEntry("mid");
    expect(listEntries().map((e) => e.id)).toEqual(["new", "old"]);
    expect(localStorage.getItem("virasat:other")).toBe("keep me");
    expect(localStorage.getItem("unrelated")).toBe("{}");

    // Saving the same id again replaces that entry only.
    saveEntry(entry("old", 400, { title: "Halwa", cook: "Nani" }));
    expect(listEntries().map((e) => [e.id, e.edits.cook])).toEqual([["old", "Nani"], ["new", ""]]);
  });

  it("ignores malformed and misfiled entries without deleting them", () => {
    saveEntry(entry("good", 100));
    localStorage.setItem(`${VAULT_PREFIX}broken`, "{not json");
    localStorage.setItem(`${VAULT_PREFIX}wrongkey`, JSON.stringify(entry("someone-else", 50)));
    localStorage.setItem(`${VAULT_PREFIX}sample`, JSON.stringify({ ...entry("sample", 50), original: { ...demo } }));
    expect(readVault()).toMatchObject({ unreadable: 3 });
    expect(listEntries().map((e) => e.id)).toEqual(["good"]);
    expect(getEntry("broken")).toBeNull();
    expect(getEntry("wrongkey")).toBeNull();
    expect(getEntry("missing")).toBeNull();
    expect(getEntry("../escape")).toBeNull();
    expect(localStorage.getItem(`${VAULT_PREFIX}broken`)).toBe("{not json");
    expect(localStorage.getItem(`${VAULT_PREFIX}wrongkey`)).not.toBeNull();
  });

  it("rejects invalid entries before writing anything", () => {
    expect(() => saveEntry({ ...entry("x", 1), id: "../x" })).toThrow(VaultError);
    expect(() => saveEntry(entry("x", 1, { title: "  " }))).toThrow(expect.objectContaining({ kind: "invalid" }));
    expect(localStorage.length).toBe(0);
  });

  it("reports a full quota and blocked storage as VaultErrors", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw quota();
    });
    expect(() => saveEntry(entry("a", 1))).toThrow(expect.objectContaining({ kind: "quota" }));
    vi.restoreAllMocks();

    const restore = blockStorage();
    try {
      expect(() => listEntries()).toThrow(expect.objectContaining({ kind: "blocked" }));
      expect(() => saveEntry(entry("a", 1))).toThrow(expect.objectContaining({ kind: "blocked" }));
      expect(() => removeEntry("a")).toThrow(expect.objectContaining({ kind: "blocked" }));
    } finally {
      restore();
    }
  });
});

describe("vault page", () => {
  it("invites a first save when empty, without sample recipes or retired pages", () => {
    const { container } = page();
    expect(screen.getByRole("heading", { level: 1, name: "My cookbook" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Nothing saved yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create a recipe" })).toHaveAttribute("href", "/upload");
    const hrefs = [...container.querySelectorAll("a")].map((a) => a.getAttribute("href"));
    expect(hrefs).toEqual(["/upload"]);
    expect(screen.queryByRole("listitem", { name: /./ })).toBeNull();
    expect(screen.queryByRole("search")).toBeNull();
    expect(screen.getByText(/no cloud copy/)).toBeInTheDocument();
    // The winter still life is decorative: hidden from assistive technology, no image role.
    expect(container.querySelector("svg.vault__art")).toHaveAttribute("aria-hidden", "true");
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText(/in this browser only/)).toBeInTheDocument();
    expect(screen.getByText(/Anyone using this browser profile/)).toBeInTheDocument();
    expect(screen.getByText(/without encryption and excludes videos and photos/)).toBeInTheDocument();
    expect(screen.getByText(/Clearing this site’s data/)).toBeInTheDocument();
  });

  it("shows title, cook, date, step count and honest labels, linking to each entry", () => {
    saveEntry(entry("rec", Date.UTC(2026, 11, 19, 10), { title: "दादी का हलवा", cook: "दादी", memory: "Sardiyon ki subah" }));
    saveEntry(entry("up", Date.UTC(2026, 11, 18, 10), { title: "Dal" }, "upload"));
    page();
    const cards = screen.getAllByRole("listitem");
    expect(cards).toHaveLength(2);
    const first = within(cards[0]);
    expect(first.getByRole("link", { name: "दादी का हलवा" })).toHaveAttribute("href", "/vault/rec");
    expect(first.getByText("दादी")).toBeInTheDocument();
    expect(first.getByText("Example recipe")).toBeInTheDocument();
    expect(first.getByRole("link", { name: /^Open recipe\s*दादी का हलवा$/ })).toHaveAttribute("href", "/vault/rec");
    expect(first.getByText("4 steps")).toBeInTheDocument();
    expect(first.getByText("Sardiyon ki subah")).toBeInTheDocument();
    expect(cards[0].querySelector("time")).toHaveAttribute("datetime", "2026-12-19T10:00:00.000Z");
    const second = within(cards[1]);
    expect(second.getByText("Made from your video")).toBeInTheDocument();
    expect(second.getByText("3 steps")).toBeInTheDocument();
    expect(second.queryByText(/^From/)).toBeNull();
  });

  it("searches titles, cooks and memories and sorts the saved list", async () => {
    const user = userEvent.setup();
    saveEntry(entry("a", 100, { title: "Moong dal", cook: "नानी" }, "upload"));
    saveEntry(entry("b", 300, { title: "Aloo paratha", memory: "Sunday breakfast" }, "upload"));
    saveEntry(entry("c", 200, { title: "Kheer" }, "upload"));
    page();
    const titles = () => screen.queryAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(titles()).toEqual(["Aloo paratha", "Kheer", "Moong dal"]);
    expect(screen.getByRole("link", { name: "Create a recipe" })).toHaveAttribute("href", "/upload");

    await user.selectOptions(screen.getByLabelText("Sort by"), "Title A–Z");
    expect(titles()).toEqual(["Aloo paratha", "Kheer", "Moong dal"]);
    await user.selectOptions(screen.getByLabelText("Sort by"), "Oldest first");
    expect(titles()).toEqual(["Moong dal", "Kheer", "Aloo paratha"]);

    const search = screen.getByRole("searchbox", { name: "Search your recipes" });
    await user.type(search, "नानी");
    expect(titles()).toEqual(["Moong dal"]);
    expect(screen.getByText("1 of 3 recipes match")).toBeInTheDocument();
    await user.clear(search);
    await user.type(search, "SUNDAY");
    expect(titles()).toEqual(["Aloo paratha"]);
    await user.clear(search);
    await user.type(search, "biryani");
    expect(titles()).toEqual([]);
    expect(screen.getByText("No saved recipe matches “biryani”.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(search).toHaveValue("");
    expect(search).toHaveFocus();
    expect(titles()).toHaveLength(3);
    // Searching and sorting never change what is stored.
    expect(listEntries().map((e) => e.id)).toEqual(["b", "c", "a"]);
  });

  it("labels speech-only uploads as draft notes", () => {
    const draft = entry("d", 5, {}, "upload");
    draft.original = { ...draft.original, draft: "speech" };
    saveEntry(draft);
    page();
    expect(screen.getByText("Cooking notes · draft")).toBeInTheDocument();
  });

  it("asks before removing, can be cancelled, and removes only the chosen same-title entry", async () => {
    const user = userEvent.setup();
    saveEntry(entry("first", Date.UTC(2026, 0, 1), { title: "Halwa" }));
    saveEntry(entry("second", Date.UTC(2026, 5, 1), { title: "Halwa" }));
    page();
    const removeButtons = screen.getAllByRole("button", { name: /^Remove Halwa, saved/ });
    expect(removeButtons).toHaveLength(2);

    // Cancel: nothing is removed and focus returns to the trigger.
    await user.click(removeButtons[1]);
    expect(screen.getByRole("button", { name: "Keep it" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Keep it" }));
    expect(listEntries()).toHaveLength(2);
    await vi.waitFor(() => expect(screen.getAllByRole("button", { name: /^Remove Halwa/ })[1]).toHaveFocus());

    // Keyboard confirm removes only the older entry.
    await user.click(screen.getAllByRole("button", { name: /^Remove Halwa/ })[1]);
    await user.keyboard("{Shift>}{Tab}{/Shift}{Enter}");
    expect(listEntries().map((e) => e.id)).toEqual(["second"]);
    expect(screen.getByRole("status")).toHaveTextContent("Removed “Halwa” from this browser.");
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Halwa" })).toHaveAttribute("href", "/vault/second");
  });

  it("notes unreadable items and leaves them in place", () => {
    saveEntry(entry("ok", 1));
    localStorage.setItem(`${VAULT_PREFIX}bad`, "[]");
    page();
    expect(screen.getByText(/One saved item could not be read/)).toBeInTheDocument();
    expect(localStorage.getItem(`${VAULT_PREFIX}bad`)).toBe("[]");
  });

  it("explains blocked storage and recovers with Try again", async () => {
    const user = userEvent.setup();
    saveEntry(entry("kept", 1, { title: "Kheer" }));
    const restore = blockStorage();
    try {
      page();
      expect(screen.getByRole("alert")).toHaveTextContent("not letting Virasat use local storage");
    } finally {
      restore();
    }
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.getByRole("link", { name: "Kheer" })).toBeInTheDocument();
  });

  it("keeps the entry and offers a retry when removal fails", async () => {
    const user = userEvent.setup();
    saveEntry(entry("stay", 1, { title: "Kheer" }));
    page();
    const spy = vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
      throw new DOMException("denied", "SecurityError");
    });
    await user.click(screen.getByRole("button", { name: /^Remove Kheer/ }));
    await user.click(screen.getByRole("button", { name: "Remove recipe" }));
    expect(screen.getByRole("alert")).toHaveTextContent("not letting Virasat use local storage");
    expect(getEntry("stay")).not.toBeNull();

    spy.mockRestore();
    await user.click(screen.getByRole("button", { name: "Try removing again" }));
    expect(getEntry("stay")).toBeNull();
    expect(screen.getByRole("heading", { name: "Nothing saved yet" })).toBeInTheDocument();
  });

  it("shows a quota failure from another action without losing the list", () => {
    saveEntry(entry("one", 1, { title: "Kheer" }));
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw quota();
    });
    expect(() => saveEntry(entry("two", 2))).toThrow(/storage for Virasat is full/);
    page();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
  });
});
