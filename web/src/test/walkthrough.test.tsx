import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { getEntry } from "../lib/vault";
import { recording } from "../lib/recording";

afterEach(() => localStorage.clear());

it("opens the recording only by choice and preserves the original notes when saving", async () => {
  const user = userEvent.setup();
  const play = vi.spyOn(HTMLMediaElement.prototype, "play");
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  const { container } = render(<App />);
  expect(screen.getByRole("main")).not.toHaveTextContent(/Laura|pasta|halwa/i);
  expect(container.querySelector("video")).toBeNull();
  await user.click(screen.getByRole("link", { name: "See how it works" }));
  const player = container.querySelector("video")!;
  fireEvent.loadedMetadata(player);
  expect(player.currentTime).toBeCloseTo(30.88);
  expect(player.querySelector("track")).toHaveAttribute("kind", "captions");
  expect(play).not.toHaveBeenCalled();
  await user.click(screen.getByRole("button", { name: "Watch the action" }));
  expect(screen.getByText(/AI observation/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "1:08" }));
  expect(player.currentTime).toBeCloseTo(68.43);
  expect(play).toHaveBeenCalledOnce();
  await user.click(screen.getByRole("button", { name: "Add your note" }));
  await user.type(screen.getByRole("textbox"), "Two cups of each flour");
  await user.click(screen.getByRole("button", { name: "Back" }));
  await user.click(screen.getByRole("button", { name: "Add your note" }));
  expect(localStorage.length).toBe(0);
  await user.click(screen.getByRole("button", { name: "Save to My cookbook" }));
  const copy = getEntry(location.pathname.split("/").pop()!);
  expect(copy?.original).toEqual(recording);
  expect(screen.getByRole("link", { name: "Replay the walkthrough" })).toHaveAttribute("href", "/walkthrough");
  expect(copy?.edits.steps).toEqual([{ stepId: "s3", answer: "Two cups of each flour" }]);
  expect(container.querySelector("video")).toBeNull();
  expect(screen.getByRole("link", { name: "CC BY 3.0" })).toBeVisible();
});

it("keeps the transcript and answer usable when playback or storage fails", async () => {
  const user = userEvent.setup();
  history.replaceState(null, "", "/walkthrough");
  const { container } = render(<App />);
  fireEvent.error(container.querySelector("video")!);
  expect(screen.getByText(/clip couldn’t load/)).toBeVisible();
  expect(screen.getByRole("button", {name:"0:30"})).toBeDisabled();
  await user.click(screen.getByRole("button", {name:/Add a note/}));
  await user.type(screen.getByRole("textbox"), "Check with family");
  vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new DOMException("", "QuotaExceededError"); });
  await user.click(screen.getByRole("button", {name:"Save to My cookbook"}));
  expect(screen.getByRole("alert")).toBeVisible();
  expect(screen.getByRole("textbox")).toHaveValue("Check with family");
  expect(location.pathname).toBe("/walkthrough");
});
