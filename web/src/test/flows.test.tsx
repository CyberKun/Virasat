import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { installFakeXhr, json, mockFetch, realRecipe } from "./helpers";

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

describe("shared navigation", () => {
  it("opens the upload form from home and moves keyboard focus into the page", async () => {
    const user = userEvent.setup();
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/Turn cooking videos/);
    const nav = within(screen.getByRole("navigation", { name: "Main" }));
    expect(nav.getByRole("link", { name: "Home" })).toHaveAttribute("aria-current", "page");
    expect(nav.getByRole("link", { name: "My cookbook" })).toHaveAttribute("href", "/vault");
    expect(document.querySelector('a[href="/demo"],a[href="/winter"],a[href="/recording"],video')).toBeNull();
    await user.click(nav.getByRole("link", { name: "Create recipe" }));
    expect(location.pathname).toBe("/upload");
    expect(screen.getByRole("main")).toHaveFocus();
    expect(screen.getByLabelText("Choose a video")).toBeInTheDocument();
  });

  it.each(["/winter", "/demo/", "/recording", "/?view=winter"])("recovers %s without loading media", path => {
    at(path);
    const fetch = mockFetch({});
    render(<App />);
    const main = within(screen.getByRole("main"));
    expect(main.getByRole("heading")).toHaveTextContent(/retired/);
    expect(main.getByRole("link", { name: "My cookbook" })).toHaveAttribute("href", "/vault");
    expect(document.querySelector("video,iframe")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("distinguishes an unknown path from an old bookmark", () => {
    at("/unknown");
    render(<App />);
    expect(screen.getByRole("heading")).toHaveTextContent(/find this page/);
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
    await user.click(await screen.findByRole("button", { name: "Create recipe" }));
    expect(await screen.findByText(/couldn’t verify the full result/)).toBeInTheDocument();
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
    expect(screen.getByRole("button", { name: "Create recipe" })).toBeDisabled();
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
    await user.click(screen.getByRole("button", { name: "Create recipe" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Processing isn’t available");
    expect(screen.getByRole("alert")).toHaveTextContent("isn’t set up on this computer");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Another video is still processing"));
  });

  it("opens the recipe with the local video and checks a real photo", async () => {
    const user = userEvent.setup();
    installFakeXhr((x) => x.finish(200, realRecipe()));
    const fetch = mockFetch({ "/api/check": () => json(200, { decision: "correct", reason: "Milk has split.", action: "Lower the heat." }) });
    at("/upload");
    render(<App />);
    await user.upload(screen.getByLabelText("Choose a video"), video());
    await user.click(screen.getByRole("button", { name: "Create recipe" }));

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

  it("keeps text and evidence across a reload without saving upload media", async () => {
    const user = userEvent.setup();
    const recipe = realRecipe();
    installFakeXhr(x => x.finish(200, recipe));
    at("/upload");
    const page = render(<App />);
    try {
      await user.upload(screen.getByLabelText("Choose a video"), video());
      await user.click(screen.getByRole("button", { name: "Create recipe" }));
      await user.click(await screen.findByRole("button", { name: "Save a family copy" }));
      const title = screen.getByRole("textbox", { name: /Recipe title/i });
      await user.clear(title);
      await user.type(title, "घर की रसोई");
      await user.click(screen.getByRole("button", { name: "Save corrections" }));
      expect(location.pathname).toMatch(/^\/vault\/[^/]+$/);
      expect(document.title).not.toContain("घर की रसोई");
      const key = "virasat:family:v1:" + location.pathname.split("/").pop();
      const raw = localStorage.getItem(key)!;
      expect(raw).not.toMatch(/blob:|nani\.mp4|fake-bytes/);
      expect(JSON.parse(raw).original.steps[0].evidence).toEqual(recipe.steps[0].evidence);
      page.unmount();
      sessionStorage.clear();
      render(<App />);
      expect(screen.getByRole("heading", { name: "घर की रसोई" })).toHaveFocus();
      expect(document.querySelector("video")).toBeNull();
    } finally {
      localStorage.clear();
    }
  });

  it("explains an empty recipe page", () => {
    at("/recipe");
    render(<App />);
    expect(screen.getByRole("heading", { name: "No recipe in this tab yet" })).toBeInTheDocument();
  });
});
