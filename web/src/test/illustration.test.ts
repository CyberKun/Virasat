import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, isAbort, messageOf } from "../lib/api";
import type { SampleCheck } from "../lib/api";
import {
  SAMPLE_CHECKS,
  illustratedCheck,
  illustratedRecipe,
  parseIllustratedCheck,
  parseIllustratedRecipe,
} from "../lib/illustration";
import { checks, demo } from "./helpers";

let fetchSpy: ReturnType<typeof vi.fn>;
let xhrSpy: ReturnType<typeof vi.fn>;

beforeEach(() => {
  fetchSpy = vi.fn(() => Promise.reject(new Error("network used")));
  xhrSpy = vi.fn(() => {
    throw new Error("network used");
  });
  vi.stubGlobal("fetch", fetchSpy);
  vi.stubGlobal("XMLHttpRequest", xhrSpy);
});

afterEach(() => {
  expect(fetchSpy).not.toHaveBeenCalled();
  expect(xhrSpy).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
});

describe("illustratedRecipe", () => {
  it("returns the bundled halwa walkthrough, labelled as a sample", async () => {
    const recipe = await illustratedRecipe();
    expect(recipe.sample).toBe(true);
    expect(recipe.title).toBe(demo.title);
    expect(recipe.steps.map((s) => s.id)).toEqual(["s1", "s2", "s3"]);
    expect(recipe.steps[1].evidence).toEqual(demo.steps[1].evidence);
    expect(recipe.steps[2].question).toBe(demo.steps[2].question);
  });

  it("returns a fresh copy each time", async () => {
    const first = await illustratedRecipe();
    first.title = "changed";
    first.steps[1].evidence[0].text = "changed";
    first.steps.pop();
    const second = await illustratedRecipe();
    expect(second.title).toBe(demo.title);
    expect(second.steps).toHaveLength(3);
    expect(second.steps[1].evidence[0].text).toBe(demo.steps[1].evidence[0].text);
    expect(second).not.toBe(first);
  });
});

describe("illustratedCheck", () => {
  it("returns each of the four example answers", async () => {
    expect([...SAMPLE_CHECKS].sort()).toEqual(Object.keys(checks).sort());
    for (const kind of SAMPLE_CHECKS) {
      expect(await illustratedCheck(kind)).toEqual(checks[kind]);
    }
    expect((await illustratedCheck("wet")).decision).toBe("continue");
    expect((await illustratedCheck("ready")).decision).toBe("proceed");
    expect((await illustratedCheck("dry")).decision).toBe("correct");
    expect((await illustratedCheck("blur")).decision).toBe("uncertain");
  });

  it("returns fresh copies", async () => {
    const first = await illustratedCheck("wet");
    first.reason = "changed";
    expect((await illustratedCheck("wet")).reason).toBe(checks.wet.reason);
  });

  it("rejects kinds that are not example checks, including prototype names", async () => {
    for (const kind of ["steam", "toString", "__proto__", "constructor", ""]) {
      const err = await illustratedCheck(kind as SampleCheck).catch((e: unknown) => e);
      expect(err).toBeInstanceOf(ApiError);
      expect(messageOf(err)).toMatch(/no such example/);
    }
  });
});

describe("strict parsing", () => {
  const recipe = () => structuredClone(demo) as unknown as Record<string, any>;

  it("accepts the bundled data", () => {
    expect(parseIllustratedRecipe(recipe()).sample).toBe(true);
    expect(parseIllustratedCheck(structuredClone(checks.ready)).decision).toBe("proceed");
  });

  it("rejects unknown keys at every level", () => {
    const top = recipe();
    top.source = "model";
    const step = recipe();
    step.steps[0].confidence = 0.9;
    const ev = recipe();
    ev.steps[1].evidence[1].frame = "frame-22.jpg";
    for (const bad of [top, step, ev]) expect(() => parseIllustratedRecipe(bad)).toThrow(ApiError);
    expect(() => parseIllustratedCheck({ ...checks.wet, confidence: 1 })).toThrow(ApiError);
  });

  it("rejects inherited, symbol and hidden properties", () => {
    const inherited = Object.assign(Object.create({ extra: "inherited" }), recipe());
    expect(() => parseIllustratedRecipe(inherited)).toThrow(ApiError);
    const checkWithProto = Object.assign(Object.create({ decision: "proceed" }), {
      reason: "r",
      action: "a",
    });
    expect(() => parseIllustratedCheck(checkWithProto)).toThrow(ApiError);
    const symbol = { ...checks.wet, [Symbol("x")]: 1 };
    expect(() => parseIllustratedCheck(symbol)).toThrow(ApiError);
    const hidden = recipe();
    Object.defineProperty(hidden.steps[0], "secret", { value: 1, enumerable: false });
    expect(() => parseIllustratedRecipe(hidden)).toThrow(ApiError);
    const arrayExtra = recipe();
    arrayExtra.steps.note = "x";
    expect(() => parseIllustratedRecipe(arrayExtra)).toThrow(ApiError);
  });

  it("rejects a polluted Object.prototype instead of reading it", async () => {
    const proto = Object.prototype as Record<string, unknown>;
    proto.polluted = "yes";
    try {
      await expect(illustratedRecipe()).rejects.toBeInstanceOf(ApiError);
      await expect(illustratedCheck("wet")).rejects.toBeInstanceOf(ApiError);
    } finally {
      delete proto.polluted;
    }
    expect((await illustratedRecipe()).sample).toBe(true);
  });

  it("requires sample: true and keeps the existing validators", () => {
    const notSample = recipe();
    notSample.sample = false;
    expect(() => parseIllustratedRecipe(notSample)).toThrow(/sample/);
    const noEvidence = recipe();
    noEvidence.steps[0].evidence = [];
    expect(() => parseIllustratedRecipe(noEvidence)).toThrow(ApiError);
    const badSource = recipe();
    badSource.steps[1].evidence[0].source = "guess";
    expect(() => parseIllustratedRecipe(badSource)).toThrow(ApiError);
    expect(() => parseIllustratedCheck({ decision: "done", reason: "x", action: "y" })).toThrow(ApiError);
    for (const bad of [null, [], "x", 3]) {
      expect(() => parseIllustratedRecipe(bad)).toThrow(ApiError);
      expect(() => parseIllustratedCheck(bad)).toThrow(ApiError);
    }
  });
});

describe("abort", () => {
  it("rejects when already aborted", async () => {
    const controller = new AbortController();
    controller.abort();
    const recipe = await illustratedRecipe(controller.signal).catch((e: unknown) => e);
    const check = await illustratedCheck("wet", controller.signal).catch((e: unknown) => e);
    expect(isAbort(recipe)).toBe(true);
    expect(isAbort(check)).toBe(true);
  });

  it("rejects when aborted before the result is delivered", async () => {
    const controller = new AbortController();
    const recipe = illustratedRecipe(controller.signal);
    const check = illustratedCheck("blur", controller.signal);
    controller.abort();
    expect(isAbort(await recipe.catch((e: unknown) => e))).toBe(true);
    expect(isAbort(await check.catch((e: unknown) => e))).toBe(true);
  });

  it("resolves normally with a signal that is never aborted", async () => {
    const controller = new AbortController();
    expect((await illustratedRecipe(controller.signal)).sample).toBe(true);
    expect((await illustratedCheck("ready", controller.signal)).decision).toBe("proceed");
  });
});
