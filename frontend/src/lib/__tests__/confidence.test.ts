import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { CONFIDENCE_GATE, confidenceZone } from "../chromatics";
import { TIER_SLA_MS, confidenceBand, formatConfidence, isBelowThreshold } from "../confidence";

const CONFIDENCE_SOURCE = join(dirname(fileURLToPath(import.meta.url)), "..", "confidence.ts");

// FE-INV-005: tier SLAs encoded centrally so the UX motion preset can read them.
describe("tier SLAs", () => {
  it("are anchored to tier_router.py", () => {
    expect(TIER_SLA_MS.tier_1).toBe(100);
    expect(TIER_SLA_MS.tier_2).toBe(500);
    expect(TIER_SLA_MS.tier_3).toBe(15_000);
    expect(TIER_SLA_MS.tier_4).toBe(120_000);
  });
});

// ADR-066 3.3: a confidence is read against the I-5 gates and nothing else.
describe("confidence bands are the I-5 zones", () => {
  it("bands every confidence exactly as its zone against the gates", () => {
    fc.assert(
      fc.property(fc.double({ min: -1, max: 2, noNaN: true }), (value) => {
        expect(confidenceBand(value)).toBe(confidenceZone(value));
      }),
    );
  });

  it("changes band at the gates and nowhere else", () => {
    expect(confidenceBand(CONFIDENCE_GATE.low - 0.001)).toBe("low");
    expect(confidenceBand(CONFIDENCE_GATE.low)).toBe("escalation");
    expect(confidenceBand(CONFIDENCE_GATE.high - 0.001)).toBe("escalation");
    expect(confidenceBand(CONFIDENCE_GATE.high)).toBe("autonomous");
    // The retired 0.9 cut-off is gone: 0.85 and 0.95 sit in one band.
    expect(confidenceBand(0.85)).toBe(confidenceBand(0.95));
  });

  it("states no cut-off of its own: confidence.ts carries no decimal literal outside comments", () => {
    const code = readFileSync(CONFIDENCE_SOURCE, "utf8")
      .replace(/\/\*[\s\S]*?\*\//g, "")
      .replace(/\/\/.*$/gm, "");
    expect(code.match(/\b\d*\.\d+\b/g) ?? []).toEqual([]);
  });
});

describe("formatConfidence: the two-decimal channel (Req 4.1)", () => {
  it("shows every finite confidence as two decimals within 0.005 of its value in [0, 1]", () => {
    fc.assert(
      fc.property(fc.double({ min: -5, max: 5, noNaN: true }), (value) => {
        const shown = formatConfidence(value);
        expect(shown).toMatch(/^[01]\.\d{2}$/);
        const clamped = Math.min(1, Math.max(0, value));
        expect(Math.abs(Number(shown) - clamped)).toBeLessThanOrEqual(0.005);
      }),
    );
    expect(formatConfidence(0.809)).toBe("0.81");
    expect(formatConfidence(-0.5)).toBe("0.00");
    expect(formatConfidence(1.5)).toBe("1.00");
  });

  it("renders a confidence that is not finite as '—', never a fabricated 0.00 (I-7)", () => {
    expect(formatConfidence(Number.NaN)).toBe("—");
    expect(formatConfidence(Number.POSITIVE_INFINITY)).toBe("—");
    expect(formatConfidence(Number.NEGATIVE_INFINITY)).toBe("—");
  });
});

describe("isBelowThreshold", () => {
  it("defaults to the low I-5 gate", () => {
    expect(isBelowThreshold(CONFIDENCE_GATE.low)).toBe(false);
    expect(isBelowThreshold(CONFIDENCE_GATE.low - 0.01)).toBe(true);
  });

  it("respects an explicit gate", () => {
    expect(isBelowThreshold(0.75, CONFIDENCE_GATE.high)).toBe(true);
    expect(isBelowThreshold(CONFIDENCE_GATE.high, CONFIDENCE_GATE.high)).toBe(false);
  });

  it("never lets an unknown confidence clear a gate", () => {
    expect(isBelowThreshold(Number.NaN)).toBe(true);
    expect(isBelowThreshold(Number.POSITIVE_INFINITY, CONFIDENCE_GATE.high)).toBe(true);
  });
});
