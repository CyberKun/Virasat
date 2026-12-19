import { describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor, within } from "@testing-library/react";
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
    await user.click(screen.getByRole("button", {name: "Analyse video"}));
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
    await user.click(screen.getByRole("button", {name: "Analyse video"}));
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
    const go = screen.getByRole("button", { name: "Analyse video" });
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
    expect(screen.getByRole("button", { name: "Analyse video" })).toBeDisabled();
  });
});

describe("replacing a clip while its length is read", () => {
  it("ignores the old clip's late result and clears its error", async () => {
    const user = userEvent.setup();
    const pending = manualDurations();
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("long.mp4"));
    await user.upload(screen.getByLabelText("Choose a different video"), clip("short.mp4"));
    expect(await screen.findByText("short.mp4")).toBeInTheDocument();

    // The first clip turns out to be too long, but it has been replaced.
    await act(async () => pending[0](400));
    expect(screen.queryByRole("alert")).toBeNull();
    await act(async () => pending[1](40));
    expect(screen.getByText(/0:40/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Analyse video" })).toBeEnabled();
  });

  it("clears a too-long error when a valid clip replaces it", async () => {
    const user = userEvent.setup();
    durations.mockResolvedValueOnce(400).mockResolvedValueOnce(60);
    open();
    await user.upload(screen.getByLabelText("Choose a video"), clip("long.mp4"));
    expect(await screen.findByRole("alert")).toHaveTextContent("5 minutes or less");
    expect(screen.getByRole("button", { name: "Analyse video" })).toBeDisabled();
    await user.upload(screen.getByLabelText("Choose a different video"), clip("ok.mp4"));
    await waitFor(() => expect(screen.getByRole("button", { name: "Analyse video" })).toBeEnabled());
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
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    const second = clip("second.mp4");
    await user.upload(screen.getByLabelText("Choose a different video"), second);
    await act(async () => pending[0](30));
    expect(bodies).toEqual([]);

    await act(async () => pending[1](30));
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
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
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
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
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    expect(await screen.findByRole("progressbar", { name: "Upload progress" })).toHaveAttribute("value", "2");
    expect(screen.getByRole("radio", { name: /Cooking notes/ })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(FakeXhr.last!.aborted).toBe(true);
    expect(screen.queryByRole("progressbar")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    await screen.findByText("From your video");
    expect(calls).toBe(2);
  });
});
