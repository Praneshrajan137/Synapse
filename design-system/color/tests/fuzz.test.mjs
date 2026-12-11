// ============================================================================
// Testing layer 2 - Fuzz. Random OKLCH inputs must never escape the gamut, and
// the confidence labels must be total: every double, NaN and the infinities
// included, gets a label and never a throw.
// Seeded RNG (mulberry32) for the gamut sweep so CI is deterministic (E-S5-12).
// ============================================================================
import { describe, it, expect } from "vitest";
import fc from "fast-check";
import { gamutMap, isInGamut, toRgb, num } from "../build/resolve.mjs";
import { ROLE_NAMES, ZONE_NAMES } from "./_checks.mjs";
import { confidenceRole, confidenceZone } from "../dist/tokens.ts";

function mulberry32(seed) {
  return function () {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

describe("Fuzz - gamut mapping is total and gamut-correct", () => {
  it("500 random OKLCH inputs all map in-gamut, preserving L and H", () => {
    const rng = mulberry32(424242);
    for (let i = 0; i < 500; i++) {
      const input = { mode: "oklch", l: rng(), c: rng() * 0.45, h: rng() * 360 };
      const out = gamutMap(input);
      expect(isInGamut(toRgb(out)), `iter ${i} in-gamut`).toBe(true);
      expect(out.l, `iter ${i} L preserved`).toBe(num(input.l, 4));
      expect(out.h, `iter ${i} H preserved`).toBe(num(input.h, 2));
      expect(out.c, `iter ${i} chroma not increased`).toBeLessThanOrEqual(num(input.c, 4) + 1e-9);
    }
  });
});

describe("Fuzz - the confidence labels are total", () => {
  it("confidenceRole labels every double, NaN and the infinities included, without throwing", () => {
    fc.assert(
      fc.property(fc.double(), (v) => {
        const role = confidenceRole(v);
        expect(ROLE_NAMES, `role of ${v}`).toContain(role);
        expect(role === "unknown", `unknown iff not finite (${v})`).toBe(!Number.isFinite(v));
      }),
      { numRuns: 500, examples: [[Number.NaN], [Number.POSITIVE_INFINITY], [Number.NEGATIVE_INFINITY], [-0], [-1], [2]] },
    );
  });

  it("confidenceZone labels every finite double without throwing", () => {
    fc.assert(
      fc.property(fc.double({ noNaN: true, noDefaultInfinity: true }), (v) => {
        expect(ZONE_NAMES, `zone of ${v}`).toContain(confidenceZone(v));
      }),
      { numRuns: 500 },
    );
  });
});
