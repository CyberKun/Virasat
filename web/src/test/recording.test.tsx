import { describe, expect, it, vi } from "vitest";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { App } from "../App";
import { RecipeView } from "../components/RecipeView";
import type { Recipe } from "../lib/api";
import { installFakeXhr, realRecipe } from "./helpers";
import pasta from "../../../contracts/pasta.json";

vi.mock("../lib/media", async (importOriginal) => {
  const real = await importOriginal<typeof import("../lib/media")>();
  return { ...real, readVideoDuration: vi.fn(async () => 35) };
});

const at = (path: string) => window.history.replaceState(null, "", path);
const player = (c: HTMLElement) => c.querySelector<HTMLVideoElement>(".recipe__media video")!;

it("opens the real excerpt at its matched step without an inference request", () => {
  window.history.replaceState(null, "", "/recording");
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const {container} = render(<App />);
  expect(screen.getByText(/processed in advance/)).toBeInTheDocument();
  expect(screen.getByText("Step 4 of 4")).toBeInTheDocument();
  expect(screen.getByText("How AWS Strands checked this action")).toBeInTheDocument();
  expect(screen.getByText(/Whisper transcribed/)).toHaveTextContent("68.50s");
  expect(screen.getAllByText("stirring").length).toBeGreaterThan(0);
  const video = container.querySelector("video")!;
  expect(video.getAttribute("src")).toBe("/laura-pasta-75.webm");
  fireEvent.loadedMetadata(video);
  expect(video.currentTime).toBeCloseTo(68.43);
  expect(screen.getByRole("link",{name:"CC BY 3.0"})).toBeInTheDocument();
  expect(fetch).not.toHaveBeenCalled();
});

describe("recorded example: steps and player stay in sync", () => {
  it("seeks the paused player to each step's evidence on back, next and step buttons", async () => {
    const user = userEvent.setup();
    const play = vi.spyOn(HTMLMediaElement.prototype, "play");
    at("/recording");
    const { container } = render(<App />);
    const video = player(container);
    fireEvent.loadedMetadata(video);
    expect(video.currentTime).toBeCloseTo(68.43);

    await user.click(screen.getByRole("button", { name: /Back/ }));
    expect(screen.getByText("Step 3 of 4")).toBeInTheDocument();
    expect(video.currentTime).toBeCloseTo(38.02);
    expect(screen.getByRole("heading", { level: 2, name: pasta.steps[2].instruction })).toHaveFocus();

    await user.click(screen.getByRole("button", { name: `Step 1: ${pasta.steps[0].instruction}` }));
    expect(video.currentTime).toBeCloseTo(20.58);
    expect(screen.getByText(/Video moved to 0:20 for step 1/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Next/ }));
    expect(screen.getByText("Step 2 of 4")).toBeInTheDocument();
    expect(video.currentTime).toBeCloseTo(30.88);

    // Navigation moves the paused player but never starts playback by itself.
    expect(play).not.toHaveBeenCalled();
  });

  it("opens the right step from the clip timeline, including a second quote", async () => {
    const user = userEvent.setup();
    at("/recording");
    const { container } = render(<App />);
    const timeline = screen.getByRole("region", { name: "Moments in this clip" });
    const rows = within(timeline).getAllByRole("button");
    expect(rows).toHaveLength(6);
    expect(rows.map((r) => r.querySelector("time")!.textContent)).toEqual(["0:20", "0:30", "0:38", "0:45", "1:08", "1:08"]);

    await user.click(within(timeline).getByRole("button", { name: /each\./ }));
    expect(screen.getByText("Step 3 of 4")).toBeInTheDocument();
    expect(player(container).currentTime).toBeCloseTo(45.56);
  });

  it("plays from a cited moment and marks spoken words apart from AI observations", async () => {
    const user = userEvent.setup();
    const play = vi.spyOn(HTMLMediaElement.prototype, "play");
    at("/recording");
    const { container } = render(<App />);
    expect(screen.getByText("AI observation of a frame")).toBeInTheDocument();
    expect(screen.getAllByText("The cook’s words, transcribed").length).toBeGreaterThan(0);
    const step = screen.getByRole("article");
    await user.click(within(step).getAllByRole("button", { name: /Play from 1:08/ })[0]);
    expect(play).toHaveBeenCalledTimes(1);
    expect(player(container).currentTime).toBeCloseTo(68.43);
  });

  it("steps by keyboard and touch swipe in cook along", async () => {
    const user = userEvent.setup();
    at("/recording");
    const { container } = render(<App />);
    await user.click(screen.getByRole("button", { name: "Cook along" }));
    await user.keyboard("{ArrowLeft}");
    expect(screen.getByText("Step 3 of 4")).toBeInTheDocument();

    const main = container.querySelector(".recipe__main")!;
    // Swipe right goes back; jsdom lacks PointerEvent so the fields are set on a plain event.
    const swipe = (fromX: number, toX: number) => {
      const down = new MouseEvent("pointerdown", { bubbles: true, clientX: fromX, clientY: 200 });
      Object.defineProperty(down, "pointerType", { value: "touch" });
      const up = new MouseEvent("pointerup", { bubbles: true, clientX: toX, clientY: 205 });
      Object.defineProperty(up, "pointerType", { value: "touch" });
      act(() => {
        screen.getByRole("article").dispatchEvent(down);
        main.dispatchEvent(up);
      });
    };
    swipe(300, 120);
    expect(screen.getByText("Step 4 of 4")).toBeInTheDocument();
    swipe(100, 300);
    expect(screen.getByText("Step 3 of 4")).toBeInTheDocument();
    expect(player(container).currentTime).toBeCloseTo(38.02);
    // Short drags are ignored.
    swipe(100, 130);
    expect(screen.getByText("Step 3 of 4")).toBeInTheDocument();
  });
});

describe("notes never leak between clips", () => {
  it("scopes question notes to each clip", async () => {
    const user = userEvent.setup();
    const recipe = { ...realRecipe(), steps: [{ ...realRecipe().steps[2], id: "s1" }] } as Recipe;
    const { rerender } = render(<RecipeView recipe={recipe} videoUrl="blob:a" notesKey="upload:a" />);
    await user.type(screen.getByLabelText(recipe.steps[0].question!), "One katori");
    rerender(<RecipeView recipe={recipe} videoUrl="blob:b" notesKey="upload:b" />);
    expect(screen.getByLabelText(recipe.steps[0].question!)).toHaveValue("");
    rerender(<RecipeView recipe={recipe} videoUrl="blob:a" notesKey="upload:a" />);
    expect(screen.getByLabelText(recipe.steps[0].question!)).toHaveValue("One katori");
  });

  it("clears the previous upload's notes when a new clip is processed", async () => {
    const user = userEvent.setup();
    installFakeXhr((x) => x.finish(200, realRecipe()));
    at("/upload");
    render(<App />);
    const upload = async () => {
      await user.upload(screen.getByLabelText(/Choose (a|a different) video/), new File(["v"], "a.mp4", { type: "video/mp4" }));
      await user.click(screen.getByRole("button", { name: "Analyse video" }));
      await screen.findByText("From your video");
    };
    await upload();
    await user.click(screen.getByRole("button", { name: `Step 3: ${realRecipe().steps[2].instruction}` }));
    await user.type(screen.getByLabelText(realRecipe().steps[2].question!), "Two spoons");
    expect(Object.values({ ...sessionStorage })).toContain("Two spoons");

    await user.click(screen.getAllByRole("link", { name: "Upload" })[0]);
    await upload();
    expect(screen.getByText("Step 1 of 3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: `Step 3: ${realRecipe().steps[2].instruction}` }));
    expect(screen.getByLabelText(realRecipe().steps[2].question!)).toHaveValue("");
    expect(Object.values({ ...sessionStorage })).not.toContain("Two spoons");
  });
});

describe("upload modes", () => {
  it("explains notes versus a recipe and sends the chosen mode", async () => {
    const user = userEvent.setup();
    let mode = "";
    installFakeXhr((x) => {
      mode = x.headers["X-Virasat-Mode"];
      x.finish(200, { ...realRecipe(), draft: "speech" });
    });
    at("/upload");
    render(<App />);
    const group = screen.getByRole("group", { name: "What should Virasat make?" });
    expect(within(group).getAllByRole("radio")).toHaveLength(3);
    expect(within(group).getByRole("radio", { name: /Notes \+ one action check/ })).toBeChecked();
    await user.click(within(group).getByRole("radio", { name: /Spoken notes only/ }));
    await user.upload(screen.getByLabelText("Choose a video"), new File(["v"], "a.webm", { type: "video/webm" }));
    await user.click(screen.getByRole("button", { name: "Analyse video" }));
    expect(await screen.findByText(/Cooking notes, not a complete recipe/)).toBeInTheDocument();
    expect(mode).toBe("speech");
  });
});
