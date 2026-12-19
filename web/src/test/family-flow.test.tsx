import { afterEach, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { FamilyBook } from "../components/FamilyBook";
import { RouterProvider } from "../lib/router";
import { listEntries, saveEntry } from "../lib/vault";
import { initialEdits } from "../lib/family";
import { RecordingCredit, recording } from "../lib/recording";

afterEach(() => localStorage.clear());

it("saves the recording's tab notes, reopens a named copy and keeps attribution", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/recipe");
  const page = render(<RouterProvider><FamilyBook source="recording" recipe={recording} initialStepId="s4"
    notesKey="flow" videoUrl="blob:clip" recordingCredit={<RecordingCredit />} /></RouterProvider>);
  await user.click(screen.getByRole("button", {name: /^Step 2:/}));
  await user.type(screen.getByLabelText(recording.steps[1].question!), "Equal amounts");
  await user.click(screen.getByRole("button", {name: "Save a family copy"}));
  const title = screen.getByRole("textbox", {name: /Recipe title/i});
  await user.clear(title);
  await user.type(title, "दादी की रसोई");
  await user.click(screen.getByRole("button", {name: "Save corrections"}));
  const entries = listEntries();
  expect(entries).toHaveLength(1);
  expect(window.location.pathname).toBe("/vault/" + entries[0].id);
  page.unmount();
  // The saved copy opens with a confirmation that it is in My cookbook.
  const reopened = render(<App />);
  expect(screen.getByRole("heading", {name: "दादी की रसोई"})).toHaveFocus();
  expect(screen.getByText("Saved to My cookbook in this browser.")).toBeInTheDocument();
  reopened.unmount();
  sessionStorage.clear();
  render(<App />);
  expect(screen.queryByText("Saved to My cookbook in this browser.")).toBeNull();
  expect(screen.getByRole("heading", {name: "दादी की रसोई"})).toBeVisible();
  expect(screen.getByRole("link", {name: "CC BY 3.0"})).toBeVisible();
  await user.click(screen.getByRole("button", {name: /^Step 2:/}));
  expect(screen.getByText("Equal amounts")).toBeVisible();
  await user.click(within(screen.getByRole("main")).getByRole("link", {name: "My cookbook"}));
  expect(screen.getByRole("link", {name: "दादी की रसोई"})).toBeVisible();
});

it("keeps the newer family copy if another tab saved first", async () => {
  const user = userEvent.setup();
  const first = {version: 1, id: "shared", source: "recording", updatedAt: 100,
    original: recording, edits: initialEdits(recording)} as const;
  saveEntry(first);
  window.history.replaceState(null, "", "/vault/shared");
  render(<App />);
  await user.click(screen.getByRole("button", {name: "Edit family recipe"}));
  saveEntry({...first, updatedAt: 101, edits: {...first.edits, title: "Newer title"}});
  await user.click(screen.getByRole("button", {name: "Save corrections"}));
  expect(screen.getByRole("alert")).toHaveTextContent(/another tab/);
  expect(listEntries()[0].edits.title).toBe("Newer title");
});

it("opens a saved upload without borrowing the sample player or mislabelling a correction", () => {
  saveEntry({ version: 1, id: "own", source: "upload", updatedAt: 100,
    original: recording, edits: {...initialEdits(recording),
      steps: [{stepId: "s1", instruction: "Family instruction"}]} });
  window.history.replaceState(null, "", "/vault/own");
  const { container } = render(<App />);
  expect(container.querySelector("video")).toBeNull();
  expect(screen.getByText("Edited by family")).toBeVisible();
  expect(screen.getByText("Family instruction")).toBeVisible();
  expect(screen.getByText(recording.steps[0].instruction)).toBeVisible();
});
