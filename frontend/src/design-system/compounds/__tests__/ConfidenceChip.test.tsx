import { ConfidenceChip } from "@ds/compounds/ConfidenceChip";
import { CONFIDENCE_GATE } from "@lib/chromatics";
import { cleanup, render, screen } from "@testing-library/react";
import fc from "fast-check";
import { afterEach, describe, expect, it } from "vitest";

// The chip is the I-5 policy made visible (ADR-065 3.3). Below the 0.80 gate a
// person decides, so the chip asks for attention; at or above it the system
// acts alone and the chip is neutral, because no scored outcome has calibrated
// the number. The number itself is always shown, and an unknown value is never
// dressed up as one.

afterEach(() => cleanup());

const GATE = CONFIDENCE_GATE.high;
const belowGate = fc.double({ min: 0, max: GATE, maxExcluded: true, noNaN: true });
const atOrAboveGate = fc.double({ min: GATE, max: 1, noNaN: true });

/** The colour role the chip claims, read off its classes. */
function roleOf(el: HTMLElement): "attention" | "neutral" | "other" {
  if (el.className.includes("text-attention-fg")) return "attention";
  if (el.className.includes("text-ink-muted")) return "neutral";
  return "other";
}

/** Render one chip, hand it to `check`, and always unmount it, so shrinking stays clean. */
function withChip(value: number, check: (el: HTMLElement) => void): void {
  render(<ConfidenceChip value={value} />);
  try {
    check(screen.getByRole("img"));
  } finally {
    cleanup();
  }
}

describe("ConfidenceChip", () => {
  it("a confidence below 0.80 has data-zone low or escalation and the attention role", () => {
    fc.assert(
      fc.property(belowGate, (value) => {
        withChip(value, (el) => {
          expect(["low", "escalation"]).toContain(el.getAttribute("data-zone"));
          expect(roleOf(el)).toBe("attention");
          // The words agree with the colour (INV-CLR-011).
          expect(el.getAttribute("aria-label")).toMatch(/below threshold/);
        });
      }),
    );
  });

  it("a confidence at or above 0.80 is autonomous and neutral, never green", () => {
    fc.assert(
      fc.property(atOrAboveGate, (value) => {
        withChip(value, (el) => {
          expect(el.getAttribute("data-zone")).toBe("autonomous");
          expect(roleOf(el)).toBe("neutral");
          expect(el.className).not.toMatch(/verified/);
          expect(el.getAttribute("aria-label")).not.toMatch(/below threshold/);
        });
      }),
    );
  });

  it("steps exactly at the I-5 gates: 0.70 opens the escalation band and 0.80 closes it", () => {
    const cases = [
      { value: 0.69, zone: "low", role: "attention" },
      { value: 0.7, zone: "escalation", role: "attention" },
      { value: 0.79, zone: "escalation", role: "attention" },
      { value: 0.8, zone: "autonomous", role: "neutral" },
    ] as const;
    for (const c of cases) {
      withChip(c.value, (el) => {
        expect(el.getAttribute("data-zone")).toBe(c.zone);
        expect(roleOf(el)).toBe(c.role);
      });
    }
  });

  it("always shows the value as a two-decimal number (Req 4.1)", () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (value) => {
        withChip(value, (el) => {
          expect(el.textContent).toMatch(/^[01]\.\d{2}$/);
        });
      }),
    );
    withChip(0.74, (el) => {
      expect(el).toHaveTextContent("0.74");
    });
  });

  it("renders a non-finite value as '—' named 'Confidence unknown', with no zone", () => {
    for (const value of [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      withChip(value, (el) => {
        expect(el).toHaveAccessibleName("Confidence unknown");
        expect(el).toHaveTextContent(/^—$/);
        // Unknown is not a fabricated "0.00", and it claims no gate band.
        expect(el.hasAttribute("data-zone")).toBe(false);
        expect(roleOf(el)).toBe("other");
      });
    }
  });

  it("keeps a caller's accessible name for a finite value", () => {
    render(<ConfidenceChip value={0.9} ariaLabel="Quality score 90 percent" />);
    expect(screen.getByRole("img", { name: "Quality score 90 percent" })).toBeInTheDocument();
  });
});
