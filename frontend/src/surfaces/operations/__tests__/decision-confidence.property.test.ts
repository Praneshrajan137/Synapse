import { CONFIDENCE_GATE, confidenceRole, confidenceZone } from "@lib/chromatics";
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { formatConfidence } from "../logic";

// Feature: atlas-console-elevation
// Property 13, restated by ADR-066 decision 1: a decision's confidence is two-decimal
// text, its colour is a STEP at the 0.80 autonomy gate, and an unknown confidence reads
// as unknown, never as a number.
//
// The I-5 policy is a step: at or above 0.80 the system acts alone, below it a person
// decides, below 0.70 an approval also needs a reason. The retired continuous
// red-to-teal scale told readers that 0.79 and 0.81 were nearly the same, when the
// system treats them in opposite ways.
//
// **Validates: Requirements 4.1, 4.2 (as amended by ADR-066 3.3)**

const TWO_DECIMAL = /^[01]\.\d{2}$/;
const UNKNOWN = "\u2014";

describe("Property 13: two-decimal confidence, a colour step at the gate, unknown as unknown", () => {
  it("formats every finite confidence as the two-decimal clamp of its value", () => {
    fc.assert(
      fc.property(fc.double({ min: -5, max: 5, noNaN: true, noDefaultInfinity: true }), (x) => {
        const out = formatConfidence(x);
        expect(out).toMatch(TWO_DECIMAL);
        expect(out).toBe(Math.min(1, Math.max(0, x)).toFixed(2));
      }),
    );
  });

  it("formats a confidence that is not a finite number as unknown, never as 0.00", () => {
    for (const x of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      expect(formatConfidence(x), String(x)).toBe(UNKNOWN);
      expect(confidenceRole(x), String(x)).toBe("unknown");
    }
  });

  it("takes the attention role exactly below the 0.80 gate, and neutral at or above it", () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (v) => {
        expect(confidenceRole(v)).toBe(v < CONFIDENCE_GATE.high ? "attention" : "neutral");
      }),
    );
    // The boundary itself, on both sides.
    expect(confidenceRole(0.8)).toBe("neutral");
    expect(confidenceRole(0.7999999)).toBe("attention");
  });

  it("agrees with the zones: every zone where a person decides takes the attention role", () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (v) => {
        const zone = confidenceZone(v);
        const role = confidenceRole(v);
        expect(zone === "autonomous" ? role === "neutral" : role === "attention").toBe(true);
      }),
    );
  });

  it("does not grade within a zone: the colour is constant between the gates", () => {
    fc.assert(
      fc.property(
        fc.double({ min: 0, max: 0.7999, noNaN: true }),
        fc.double({ min: 0, max: 0.7999, noNaN: true }),
        (a, b) => {
          expect(confidenceRole(a)).toBe(confidenceRole(b));
        },
      ),
    );
  });
});
