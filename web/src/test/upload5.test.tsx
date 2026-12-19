import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { FakeXhr, installFakeXhr, realRecipe } from "./helpers";
import { readVideoDuration } from "../lib/media";

vi.mock("../lib/media", async (importOriginal) => {
  const real = await importOriginal<typeof import("../lib/media")>();
  return { ...real, readVideoDuration: vi.fn(async () => 35) };
});

const durations = vi.mocked(readVideoDuration);
const clip = (name: string) => new File(["bytes"], name, { type: "video/mp4" });

/** Duration reads that the test resolves by hand, in any order. */
function manualDurations() {
  const pending: ((seconds: number) => void)[] = [];
  durations.mockImplementation(() => new Promise((resolve) => pending.push(resolve)));
  return pending;
}

function open() {
  window.history.replaceState(null, "", "/upload");
  return render(<App />);
}

describe("upload page modes", () => {
  it("opts into Hindi and replays a screen label separately from the spoken step", async () => {
    const user = userEvent.setup();
    let language = "";
    installFakeXhr(x => {
      language = x.headers["X-Virasat-Language"];
      x.finish(200, { ...realRecipe(), draft: "speech", measurements: [
        {at: 22.5, confirmedAt: 23, ingredient: "Sugar", amount: "1/2", unit: "cup"},
      ] });
    });
    durations.mockResolvedValue(35);
    const { container } = open();
    const hindi = screen.getByRole("checkbox", {name: /Hindi or Hinglish/});
    expect(hindi).not.toBeChecked();
    await user.click(hindi);
    await user.upload(screen.getByLabelText("Choose a video"), clip("halwa.mp4"));
    await user.click(screen.getByRole("button", {name: "Create recipe"}));
    const labels = await screen.findByRole("region", { name: "On-screen measurements" });
    expect(language).toBe("hi");
    expect(within(labels).getByText("1/2 cup")).toBeVisible();
    await user.click(within(labels).getByRole("button", {name: /Replay Sugar/}));
    expect(container.querySelector("video")?.currentTime).toBe(22.5);
    expect(screen.queryByText(/matching video evidence/)).toBeNull();
  });

  it("requests detailed notes and reports only steps with visual matches", async () => {
    const user = userEvent.setup();
    let mode = "";
    installFakeXhr(x => {
      mode = x.headers["X-Virasat-Mode"];
      const recipe = realRecipe();
      recipe.steps[0].evidence.push({source: "visual", at: 3, text: "Stirring"});
      x.finish(200, {...recipe, draft: "matched"});
    });
    durations.mockResolvedValue(35);
    open();
    await user.click(screen.getByText("Other options"));
    await user.click(screen.getByRole("radio", {name: /Detailed notes/}));
    await user.upload(screen.getByLabelText("Choose a video"), clip("d.mp4"));
    await user.click(screen.getByRole("button", {name: "Create recipe"}));
    expect(await screen.findByText(/2 steps have matching video evidence/)).toBeVisible();
    expect(mode).toBe("detailed");
  });

  it("defaults to cooking notes and keeps the other modes behind a disclosure", async () => {
    const user = userEvent.setup();
    const sent: string[] = [];
    installFakeXhr((x) => {
      sent.push(x.headers["X-Virasat-Mode"]);
      x.finish(200, { ...realRecipe(), draft: "speech" });
    });
    durations.mockResolvedValue(35);
    open();

    const group = screen.getByRole("group", { name: "What should Virasat make?" });
    const notes = within(group).getByRole("radio", { name: /Cooking notes/ });
    expect(notes).toBeChecked();
    expect(notes).toHaveAccessibleName(expect.stringMatching(/Notes \+ one action check/));
    expect(group.querySelector(".upload5__difference")).toHaveTextContent(
      "Notes keep the cook’s words with timestamps. A recipe adds steps",
    );

    const details = group.querySelector("details")!;
    expect(details.open).toBe(false);
    await user.click(within(group).getByText("Other options"));
    expect(details.open).toBe(true);
    await user.click(within(group).getByRole("radio", { name: /Full recipe · experimental/ }));
    expect(within(group).getByText(/Full recipe · experimental selected/)).toBeInTheDocument();
    expect(within(group).getByText(/at most one frame/)).toBeInTheDocument();
    expect(within(group).getByText(/Nothing is read from the picture/)).toBeInTheDocument();

    await user.upload(screen.getByLabelText("Choose a video"), clip("a.mp4"));
    const go = screen.getByRole("button", { name: "Create recipe" });
    expect(go).toHaveAccessibleDescription("You’ll get a full recipe (experimental).");
    await user.click(within(group).getByRole("radio", { name: /Cooking notes/ }));
    expect(go).toHaveAccessibleDescription("You’ll get cooking notes, not a complete recipe.");
    await user.click(go);
    await screen.findByText("From your video");
    expect(sent).toEqual(["quick"]);
  });

  it("shows the limits, privacy note and no speed promises", () => {
    open();
    expect(screen.getByText("MP4, WebM or MOV · up to 5 minutes · up to 200 MB")).toBeInTheDocument();
    expect(screen.getByText(/The video stays on this computer/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/fastest|seconds to|instantly|quick results/i);
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeDisabled();
  });
});

describe("replacing a clip while its length is read", () => {
  it("ignores the old clip's late result and clears its error", async () => {
    const user = userEvent.setup();
    const pending = manualDurations();
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("long.mp4"));
    await user.upload(screen.getByLabelText("Replace video"), clip("short.mp4"));
    expect(await screen.findByText("short.mp4")).toBeInTheDocument();

    // The first clip turns out to be too long, but it has been replaced.
    await act(async () => pending[0](400));
    expect(screen.queryByRole("alert")).toBeNull();
    await act(async () => pending[1](40));
    expect(screen.getByText(/0:40/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeEnabled();
  });

  it("clears a too-long error when a valid clip replaces it", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValueOnce(400).mockResolvedValueOnce(60);
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("long.mp4"));
    expect(await screen.findByRole("alert")).toHaveTextContent("5 minutes or less");
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeDisabled();
    await user.upload(screen.getByLabelText("Replace video"), clip("ok.mp4"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Create recipe" })).toBeEnabled());
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("waits for the length before sending and never sends a replaced clip", async () => {
    const user = userEvent.setup();
    const pending = manualDurations();
    const bodies: unknown[] = [];
    installFakeXhr((x) => {
      bodies.push(x.body);
      x.finish(200, realRecipe());
    });
    open();
    const first = clip("first.mp4");
    await user.upload(screen.getByLabelText("Choose a video"), first);
    // Tap twice while the length is still unknown, then replace the clip.
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    const second = clip("second.mp4");
    await user.upload(screen.getByLabelText("Replace video"), second);
    await act(async () => pending[0](30));
    expect(bodies).toEqual([]);

    await act(async () => pending[1](30));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    await screen.findByText("From your video");
    expect(bodies).toEqual([second]);
  });

  it("does not send a clip whose length turns out too long after the tap", async () => {
    const user = userEvent.setup();
    const pending = manualDurations();
    installFakeXhr(() => {
      throw new Error("should not upload");
    });
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("long.mp4"));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    await act(async () => pending[0](301));
    expect(screen.getByRole("alert")).toHaveTextContent("5 minutes or less");
    expect(FakeXhr.last).toBeNull();
  });
});

describe("progress, cancel and retry", () => {
  it("shows real bytes sent, cancels back to ready and can start again", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValue(35);
    let calls = 0;
    installFakeXhr((x) => {
      calls += 1;
      if (calls === 1) {
        x.upload.onprogress?.({ lengthComputable: true, loaded: 2, total: 5 } as ProgressEvent);
        return; // leave the first request hanging until cancelled
      }
      x.finish(200, realRecipe());
    });
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("a.mp4"));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    expect(await screen.findByRole("progressbar", { name: "Upload progress" })).toHaveAttribute("value", "2");
    expect(screen.getByRole("radio", { name: /Cooking notes/ })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(FakeXhr.last!.aborted).toBe(true);
    expect(screen.queryByRole("progressbar")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    await screen.findByText("From your video");
    expect(calls).toBe(2);
  });
});

describe("redesigned upload states", () => {
  it("shows a general empty state with no sample, seasonal or event links", () => {
    const { container } = open();
    expect(screen.getByRole("heading", { level: 1, name: "Create a recipe" })).toBeInTheDocument();
    expect(screen.getByText("Drop a cooking video here")).toBeInTheDocument();
    expect(screen.getByLabelText("Choose a video")).toHaveAccessibleDescription(
      "MP4, WebM or MOV · up to 5 minutes · up to 200 MB");
    const main = container.querySelector(".upload5")!;
    for (const a of main.querySelectorAll("a")) {
      expect(a.getAttribute("href")).not.toMatch(/\/(winter|demo|recording)/);
    }
    expect(main.textContent).not.toMatch(/halwa|Kabita|winter|hackathon|finished example/i);
    expect(screen.getByRole("button", { name: "Create recipe" })).toHaveAccessibleDescription("Choose a video first.");
  });

  it("previews the chosen clip, then replaces and removes it", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValueOnce(95).mockResolvedValueOnce(30);
    const { container } = open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("dal.mp4"));
    expect(await screen.findByText("dal.mp4")).toBeInTheDocument();
    expect(await screen.findByText(/1:35/)).toBeInTheDocument();
    expect(container.querySelector(".upload5__preview")).toHaveAttribute("aria-label", "Preview of dal.mp4");
    expect(screen.getByRole("status")).toHaveTextContent("dal.mp4 selected.");
    await user.upload(screen.getByLabelText("Replace video"), clip("chai.mp4"));
    expect(await screen.findByText("chai.mp4")).toBeInTheDocument();
    expect(screen.queryByText("dal.mp4")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Remove video" }));
    expect(screen.queryByText("chai.mp4")).toBeNull();
    expect(container.querySelector("video")).toBeNull();
    expect(screen.getByText("Drop a cooking video here")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeDisabled();
  });

  it("names unsupported and oversized files and clears the old clip", async () => {
    const user = userEvent.setup({ applyAccept: false });
    durations.mockResolvedValue(35);
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("ok.mp4"));
    await user.upload(screen.getByLabelText("Replace video"), new File(["x"], "a.avi", { type: "video/x-msvideo" }));
    let alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("This file type isn’t supported");
    expect(alert).toHaveTextContent("Choose another video to continue.");
    expect(screen.queryByText("ok.mp4")).toBeNull();
    const big = clip("big.mp4");
    Object.defineProperty(big, "size", { value: 201 * 1024 * 1024 });
    await user.upload(screen.getByLabelText("Choose a video"), big);
    alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("This video is too large");
    expect(alert).toHaveTextContent("The limit is 200 MB");
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeDisabled();
  });

  it("shows an honest indeterminate processing state with elapsed time and no estimate", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValue(35);
    installFakeXhr((x) => {
      x.upload.onprogress?.({ lengthComputable: true, loaded: 5, total: 5 } as ProgressEvent);
      x.upload.onload?.();   // uploaded; the server never answers in this test
    });
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("a.mp4"));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    const working = await screen.findByRole("progressbar", { name: "Processing" });
    expect(working).not.toHaveAttribute("aria-valuenow");
    expect(screen.getByRole("timer")).toHaveTextContent("0:00");
    expect(screen.getByText(/doesn’t report\s+progress, so there is no estimate/)).toBeInTheDocument();
    expect(screen.getByText(/detailed notes and Hindi narration can take several minutes/)).toBeInTheDocument();
    // The steaming pot is decorative; the real time figure is attributed, not promised.
    expect(screen.getByText("Your recipe is cooking")).toBeInTheDocument();
    expect(document.querySelector(".upload5__pot")).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByText(/On our test laptop a recipe has usually taken two to three minutes/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/\d+% complete|remaining|almost done|step \d of \d/i);
    expect(screen.getByRole("status")).toHaveTextContent("Processing on this computer");
    // Inputs are locked; only Cancel is offered, so a second submission can't start.
    expect(screen.queryByRole("button", { name: "Create recipe" })).toBeNull();
    expect(screen.getByLabelText("Replace video")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove video" })).toBeDisabled();
    expect(screen.getByRole("checkbox", { name: /Hindi or Hinglish/ })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(FakeXhr.last!.aborted).toBe(true);
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeEnabled();
  });

  it("explains backend unavailable and unusable speech, keeping retry", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValue(35);
    let n = 0;
    installFakeXhr((x) => {
      n += 1;
      if (n === 1) x.onerror?.();
      else x.finish(422, { error: "Unable to verify the input or result. Try another clip or image." });
    });
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("a.mp4"));
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("local server isn’t reachable");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("couldn’t make a recipe"));
    expect(screen.getByRole("alert")).toHaveTextContent(/no audio, the speech is hard to hear/);
    expect(screen.getByRole("alert")).toHaveTextContent("Unable to verify the input");
    expect(n).toBe(2);
  });
});

describe("winter upload treatment", () => {
  it("highlights the drop zone while dragging and accepts a dropped clip", async () => {
    durations.mockResolvedValue(35);
    const { container } = open();
    const zone = container.querySelector<HTMLElement>(".upload5__drop")!;
    const art = container.querySelector(".upload5__icon")!;
    expect(art).toHaveAttribute("aria-hidden", "true");
    fireEvent.dragOver(zone);
    expect(zone).toHaveClass("is-dragging");
    expect(screen.getByText("Release to add your video")).toBeInTheDocument();
    // Moving onto a child must not drop the highlight.
    // jsdom has no DragEvent, so a MouseEvent carries relatedTarget for this check.
    act(() => { zone.dispatchEvent(new MouseEvent("dragleave", { bubbles: true, relatedTarget: art })); });
    expect(zone).toHaveClass("is-dragging");
    fireEvent.drop(zone, { dataTransfer: { files: [clip("drop.mp4")] } });
    expect(zone).not.toHaveClass("is-dragging");
    expect(await screen.findByText("drop.mp4")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeEnabled();
  });

  it("gives validation and service errors the same alert treatment with a next step", async () => {
    const user = userEvent.setup({ applyAccept: false });
    durations.mockResolvedValue(35);
    installFakeXhr((x) => x.finish(503, { error: "Processing unavailable." }));
    const { container } = open();
    await user.upload(screen.getByLabelText("Choose a video"), new File(["x"], "a.txt", { type: "text/plain" }));
    const first = screen.getByRole("alert");
    expect(first.querySelector(".upload5__alert-mark")).toHaveAttribute("aria-hidden", "true");
    expect(first.querySelector(".upload5__alert-title")).toHaveTextContent("This file type isn’t supported");
    await user.upload(screen.getByLabelText("Choose a video"), clip("a.mp4"));
    expect(screen.queryByRole("alert")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    const second = await screen.findByRole("alert");
    expect(second.querySelector(".upload5__alert-title")).toHaveTextContent("Processing isn’t available right now");
    expect(second).toHaveTextContent("What to do:");
    expect(container.querySelectorAll(".upload5__alert")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Try again" })).toBeEnabled();
  });
});
