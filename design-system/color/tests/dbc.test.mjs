// ============================================================================
// Testing layer 5 - Design by Contract. Pre/postconditions on the resolver's
// critical functions (parseOklch, gamutMap, resolveAll reference resolution),
// over the four governed themes.
// ============================================================================
import { describe, it, expect } from "vitest";
import { parseOklch, gamutMap, resolveAll, isInGamut, toRgb, num } from "../build/resolve.mjs";
import { THEMES } from "./_load.mjs";

const fourThemes = (ls) => Object.fromEntries(THEMES.map((t, i) => [t, `oklch(${ls[i]} 0 0)`]));

describe("DbC - parseOklch precondition", () => {
  it("parses a well-formed OKLCH literal", () => {
    expect(parseOklch("oklch(0.7 0.15 250)")).toMatchObject({ l: 0.7, c: 0.15, h: 250 });
  });
  it("throws on an unparseable value", () => {
    expect(() => parseOklch("not-a-color")).toThrow(/parseOklch/);
  });
});

describe("DbC - gamutMap postcondition", () => {
  it("result is in-gamut and preserves L and H for every sampled input", () => {
    for (let l = 0.1; l <= 0.95; l += 0.1) {
      for (let h = 0; h < 360; h += 45) {
        const out = gamutMap({ mode: "oklch", l, c: 0.4, h });
        expect(isInGamut(toRgb(out)), `L${l} H${h}`).toBe(true);
        expect(out.l).toBe(num(l, 4));
        expect(out.h).toBe(num(h, 2));
      }
    }
  });
});

describe("DbC - reference resolution preconditions (PRE-CLR-002)", () => {
  it("throws on a dangling reference", () => {
    const flat = new Map([["a.x", { type: "color", value: "{a.missing}" }]]);
    expect(() => resolveAll(flat)).toThrow(/PRE-CLR-002|dangling/);
  });

  it("throws on a circular reference", () => {
    const flat = new Map([
      ["a", { type: "color", value: "{b}" }],
      ["b", { type: "color", value: "{a}" }],
    ]);
    expect(() => resolveAll(flat)).toThrow(/circular/);
  });

  it("throws when a themed value lacks light or dark", () => {
    for (const missing of ["light", "dark"]) {
      const value = fourThemes([0.9, 0.2, 1, 0]);
      delete value[missing];
      const flat = new Map([["a", { type: "color", value }]]);
      expect(() => resolveAll(flat), `without ${missing}`).toThrow();
    }
  });

  it("resolves a reference chain separately in each of the four themes", () => {
    const flat = new Map([
      ["base", { type: "color", value: fourThemes([0.9, 0.2, 1, 0]) }],
      ["alias", { type: "color", value: "{base}" }],
    ]);
    const out = resolveAll(flat);
    expect(THEMES.map((t) => out[t].get("alias").oklch.l)).toEqual([0.9, 0.2, 1, 0]);
  });
});
