import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { checks, installFakeXhr, json, mockFetch, realRecipe } from "./helpers";

vi.mock("../lib/media", async (importOriginal) => {
  const real = await importOriginal<typeof import("../lib/media")>();
  return {
    ...real,
    // jsdom cannot decode media; return fixed values for the browser-only parts.
    readVideoDuration: vi.fn(async () => 35),
    photoToJpegBase64: vi.fn(async () => "/9j/TESTJPEG"),
  };
});

const at = (path: string) => window.history.replaceState(null, "", path);

describe("landing page", () => {
  it("shows the headline, the sugar question and working calls to action", async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(
      screen.getByRole("heading", { level: 1, name: "Every family has a recipe that was never written down." }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /When do I add the sugar/ })).toBeInTheDocument();
    expect(screen.getAllByText("Jab aisa ho jaaye tab cheeni daalna.", { exact: false }).length).toBeGreaterThan(0);
    expect(screen.getByText("Illustration")).toBeInTheDocument();

    await user.click(screen.getByRole("radio", { name: "Ready" }));
    expect(screen.getByText("Now add the sugar.")).toBeInTheDocument();

    // The real recording leads, with the spoken line and the AI observation marked apart.
    expect(screen.getByRole("button", { name: /Play the moment/ })).toBeInTheDocument();
    expect(screen.getByText("“Combine them.”")).toBeInTheDocument();
    expect(screen.getByText(/AI observation · frame at 1:08/)).toBeInTheDocument();
    expect(screen.getByText(/Real recording · homemade pasta/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Upload$/ })).toHaveAttribute("href", "/upload");

    await user.click(screen.getByRole("link", { name: "Try the halwa sample" }));
    expect(window.location.pathname).toBe("/demo");
    expect(await screen.findByRole("heading", { name: /Wait before adding sugar/ })).toBeInTheDocument();
  });
});

describe("sample recipe", () => {
  it("opens at step s2 with labelled example checks", async () => {
    const user = userEvent.setup();
    const fetch = mockFetch({});
    at("/demo");
    render(<App />);
    expect(await screen.findByText("Step 2 of 3")).toBeInTheDocument();
    expect(screen.getByText(/Illustrative sample/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Check your pan" })).toBeInTheDocument();

    // Evidence drawer is open on the deep-linked step and separates said from seen.
    expect(screen.getByRole("button", { name: /See the evidence/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Sample line, hand-written")).toBeInTheDocument();
    expect(screen.getByText("Sample note, hand-written")).toBeInTheDocument();
    expect(screen.getByText("At 0:22")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Example: too wet/ }));
    const wet = await screen.findByText("Not yet. Keep going.");
    const card = wet.closest(".result") as HTMLElement;
    expect(within(card).getByText("Example answer")).toBeInTheDocument();
    expect(within(card).getByText(checks.wet.reason)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Example: too dry/ }));
    expect(await screen.findByText("Something needs fixing")).toBeInTheDocument();
    expect(screen.getByText(checks.dry.action)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Example: steamy photo/ }));
    expect(await screen.findByText("Can’t tell from this photo")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Example: ready/ }));
    await user.click(await screen.findByRole("button", { name: "Go to next step" }));
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    expect(fetch).not.toHaveBeenCalled();

    // The missing quantity question keeps a session-only note.
    const field = screen.getByLabelText("How much sugar did you use for this batch?");
    await user.type(field, "Half a katori");
    expect(sessionStorage.getItem("virasat:demo:halwa:s3")).toBe("Half a katori");

    await user.click(screen.getByRole("button", { name: /Back/ }));
    await user.click(screen.getByRole("button", { name: /Back/ }));
    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Back/ })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Go to step 2" }));
    expect(screen.getByText("Step 2 of 3")).toBeInTheDocument();
  });

  it("retries if the bundled walkthrough fails to load", async () => {
    const user = userEvent.setup();
    const illustration = await import("../lib/illustration");
    vi.spyOn(illustration, "illustratedRecipe").mockRejectedValueOnce(new Error("Unavailable"));
    at("/demo");
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("The sample didn’t load");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Step 2 of 3")).toBeInTheDocument();
  });

  it("toggles cook along mode", async () => {
    const user = userEvent.setup();
    at("/demo");
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Cook along" }));
    expect(screen.getByRole("status")).toHaveTextContent("Cook along");
    await user.keyboard("{ArrowRight}");
    expect(screen.getByText("Step 3 of 3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Leave cook along" }));
  });
});

describe("upload", () => {
  const video = () => new File(["fake-bytes"], "nani.mp4", { type: "video/mp4" });

  it("preserves the transcript when vision fails and offers replay instead of a pan check", async () => {
    const user = userEvent.setup();
    installFakeXhr((x) => {
      expect(x.headers["X-Virasat-Mode"]).toBe("quick");
      x.finish(200, { ...realRecipe(), draft: "vision-unavailable" });
    });
    at("/upload");
    render(<App />);
    await user.upload(screen.getByLabelText("Choose a video"), video());
    await user.click(await screen.findByRole("button", { name: "Analyse video" }));
    expect(await screen.findByText(/Visual analysis failed/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Replay this instruction" })).toBeInTheDocument();
    expect(screen.queryByTestId("gallery-input")).toBeNull();
  });

  it("rejects unsupported files before sending", async () => {
    const user = userEvent.setup({ applyAccept: false });
    installFakeXhr(() => {
      throw new Error("should not upload");
    });
    at("/upload");
    render(<App />);
    await user.upload(screen.getByLabelText("Choose a video"), new File(["x"], "notes.txt", { type: "text/plain" }));
    expect(screen.getByRole("alert")).toHaveTextContent("MP4, WebM or MOV");
    expect(screen.getByRole("button", { name: "Analyse video" })).toBeDisabled();
  });

  it("shows the server error, a hint and retries", async () => {
    const user = userEvent.setup();
    let n = 0;
    installFakeXhr((x) =>
      ++n === 1
        ? x.finish(503, { error: "Processing unavailable. Check local setup or try the sample." })
        : x.finish(409, { error: "One recording is already processing" }),
    );
    at("/upload");
    render(<App />);
    await user.upload(screen.getByLabelText("Choose a video"), video());
    expect(await screen.findByText("nani.mp4")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Processing unavailable");
    expect(screen.getByRole("alert")).toHaveTextContent("isn’t set up on this computer");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("one recording at a time"));
  });

  it("opens the recipe with the local video and checks a real photo", async () => {
    const user = userEvent.setup();
    installFakeXhr((x) => x.finish(200, realRecipe()));
    const fetch = mockFetch({ "/api/check": () => json(200, { decision: "correct", reason: "Milk has split.", action: "Lower the heat." }) });
    at("/upload");
    render(<App />);
    await user.upload(screen.getByLabelText("Choose a video"), video());
    await user.click(screen.getByRole("button", { name: "Analyse video" }));

    expect(await screen.findByText("From your video")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/recipe");
    expect(document.querySelector("video")).not.toBeNull();
    expect(screen.queryByText(/Example:/)).toBeNull();

    // Evidence is open by default for clips and seeks the local recording.
    expect(screen.getByRole("button", { name: /See the evidence/ })).toHaveAttribute("aria-expanded", "true");
    const seek = screen.getByRole("button", { name: /Play from 0:03/ });
    await user.click(seek);
    expect(document.querySelector("video")!.currentTime).toBe(3);

    await user.upload(screen.getByTestId("gallery-input"), new File(["img"], "pan.jpg", { type: "image/jpeg" }));
    expect(await screen.findByText("Something needs fixing")).toBeInTheDocument();
    expect(screen.getByText("Cooking rescue")).toBeInTheDocument();
    expect(screen.getByText("Lower the heat.")).toBeInTheDocument();
    const body = JSON.parse(String(fetch.mock.calls[0][1]!.body));
    expect(body.jpeg).toBe("/9j/TESTJPEG");
    expect(body.step.id).toBe("s1");
    expect(screen.getByRole("button", { name: "Watch how the cook did it" })).toBeInTheDocument();
  });

  it("explains an empty recipe page", () => {
    at("/recipe");
    render(<App />);
    expect(screen.getByRole("heading", { name: "No recipe in this tab yet" })).toBeInTheDocument();
  });
});
