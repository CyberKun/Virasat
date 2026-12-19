import { describe, expect, it, vi } from "vitest";
import { ApiError, analyzeVideo, checkPhoto, getDemo, getSampleCheck, parseCheck, parseRecipe } from "../lib/api";
import { checkVideoDuration, checkVideoFile, formatTime } from "../lib/media";
import { FakeXhr, checks, demo, installFakeXhr, json, mockFetch, realRecipe } from "./helpers";

describe("response parsing", () => {
  it("keeps only measurement text and valid paired timestamps", () => {
    const reading = {ingredient: "Salt", amount: "1", unit: "tsp", at: 7, confirmedAt: 8};
    const value = {...realRecipe(), measurements: [{...reading, image: "blob:private"}]};
    expect(parseRecipe(value).measurements).toEqual([reading]);
    value.measurements[0].confirmedAt = 7;
    expect(() => parseRecipe(value)).toThrow(ApiError);
  });

  it("accepts the demo contract", () => {
    const recipe = parseRecipe(demo);
    expect(recipe.sample).toBe(true);
    expect(recipe.steps.map((s) => s.id)).toEqual(["s1", "s2", "s3"]);
    expect(recipe.steps[2].question).toMatch(/sugar/);
  });

  it("rejects a step without evidence", () => {
    const bad = structuredClone(demo);
    bad.steps[0].evidence = [];
    expect(() => parseRecipe(bad)).toThrow(ApiError);
  });

  it("rejects an unknown evidence source", () => {
    const bad = structuredClone(demo) as unknown as { steps: { evidence: { source: string }[] }[] };
    bad.steps[1].evidence[0].source = "guess";
    expect(() => parseRecipe(bad)).toThrow(ApiError);
  });

  it("accepts every check fixture and rejects unknown decisions", () => {
    for (const c of Object.values(checks)) expect(parseCheck(c).decision).toBe(c.decision);
    expect(() => parseCheck({ decision: "done", reason: "x", action: "y" })).toThrow(ApiError);
  });
});

describe("HTTP calls", () => {
  it("loads the demo and sample checks from the documented routes", async () => {
    const fetch = mockFetch({
      "/api/demo": () => json(200, demo),
      "/api/demo/blur": () => json(200, checks.blur),
    });
    expect((await getDemo()).title).toBe("Gajar ka halwa");
    expect((await getSampleCheck("blur")).decision).toBe("uncertain");
    expect(fetch.mock.calls.map((c) => String(c[0]))).toEqual(["/api/demo", "/api/demo/blur"]);
  });

  it("surfaces the server's error text", async () => {
    mockFetch({ "/api/demo": () => json(404, { error: "Unknown route" }) });
    await expect(getDemo()).rejects.toMatchObject({ message: "Unknown route", status: 404 });
  });

  it("explains when the server is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(getDemo()).rejects.toMatchObject({ status: 0 });
  });

  it("posts the full step and raw base64 to /api/check with the local header", async () => {
    const fetch = mockFetch({ "/api/check": () => json(200, checks.ready) });
    const step = realRecipe().steps[1];
    await checkPhoto(step as never, "/9j/AAAA");
    const init = fetch.mock.calls[0][1]!;
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>)["X-Virasat"]).toBe("1");
    expect((init.headers as Record<string, string>)["Content-Type"]).toBe("application/json");
    expect(JSON.parse(String(init.body))).toEqual({ step, jpeg: "/9j/AAAA" });
  });

  it("uploads the raw file to /api/analyze and returns the recipe", async () => {
    installFakeXhr((x) => x.finish(200, realRecipe()));
    const file = new File(["abc"], "clip.mp4", { type: "video/mp4" });
    const progress: number[] = [];
    const recipe = await analyzeVideo(file, { onUploadProgress: (s) => progress.push(s) });
    const xhr = FakeXhr.last!;
    expect([xhr.method, xhr.url]).toEqual(["POST", "/api/analyze"]);
    expect(xhr.headers).toMatchObject({ "Content-Type": "video/mp4", "X-Virasat": "1" });
    expect(xhr.body).toBe(file);
    expect(xhr.timeout).toBe(0);
    expect(progress).toEqual([3]);
    expect(recipe.sample).toBe(false);
  });

  it("rejects analyze errors with the server message and status", async () => {
    installFakeXhr((x) => x.finish(503, { error: "Processing unavailable. Check local setup or try the sample." }));
    const file = new File(["abc"], "clip.webm", { type: "video/webm" });
    await expect(analyzeVideo(file)).rejects.toMatchObject({ status: 503, message: /Processing unavailable/ });
  });
});

describe("local file checks", () => {
  it("validates type, size and duration before upload", () => {
    expect(checkVideoFile(new File(["x"], "a.txt", { type: "text/plain" }))).toMatch(/MP4/);
    expect(checkVideoFile(new File([], "a.mp4", { type: "video/mp4" }))).toMatch(/empty/);
    expect(checkVideoFile(new File(["x"], "a.mov", { type: "video/quicktime" }))).toBeNull();
    expect(checkVideoDuration(301)).toMatch(/5 minutes/);
    expect(checkVideoDuration(300)).toBeNull();
    expect(checkVideoDuration(Number.NaN)).toBeNull();
    expect(formatTime(78)).toBe("1:18");
  });
});
