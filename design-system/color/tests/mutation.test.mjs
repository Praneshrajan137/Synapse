// ============================================================================
// Testing layer 7 - Mutation. Proves the invariant checks have teeth: each
// test runs one of the suite's OWN checks (tests/_checks.mjs) on the committed
// palette and on a corrupted copy, and the corruption must produce a failure
// the committed palette does not have, naming the corrupted role.
// ============================================================================
import { describe, it, expect } from "vitest";
import fc from "fast-check";
import { color } from "./_load.mjs";
import {
  PALETTE,
  STEP_RUNS,
  agentFailures,
  confidenceStep,
  drainFailures,
  frozenHueFailures,
  hcTextFailures,
  mutate,
  nonTextFailures,
  roleFailures,
  suiteFailures,
  tierFailures,
} from "./_checks.mjs";
import { confidenceRole } from "../dist/tokens.ts";

/** The failures a mutant adds over the committed palette. */
function introduced(check, mutant) {
  const baseline = new Set(check(PALETTE));
  return check(mutant).filter((f) => !baseline.has(f));
}

describe("Mutation - a swapped agent hue is caught (INV-CLR-028)", () => {
  it("swapping the hues of demand-prophet and routing-navigator fails the frozen-hue check for both", () => {
    const [a, b] = ["color.agent.demand-prophet", "color.agent.routing-navigator"];
    const mutant = mutate({
      [a]: (c, theme) => ({ ...c, h: color(b, theme).h }),
      [b]: (c, theme) => ({ ...c, h: color(a, theme).h }),
    });
    const found = introduced(frozenHueFailures, mutant);
    expect(found.some((f) => f.includes(a))).toBe(true);
    expect(found.some((f) => f.includes(b))).toBe(true);
  });

  it("two agents made identical fails the agent distinctness check (INV-CLR-004)", () => {
    const [a, b] = ["color.agent.freshness-guardian", "color.agent.disruption-shield"];
    const mutant = mutate({ [a]: (_c, theme) => color(b, theme) });
    expect(introduced(agentFailures, mutant).some((f) => f.includes("freshness-guardian/disruption-shield"))).toBe(true);
  });
});

describe("Mutation - a shifted tier lightness is caught (INV-CLR-006)", () => {
  it("lifting tier 3 above tier 2 in one theme breaks the ordering", () => {
    const mutant = mutate({
      "color.tier.3": (c, theme) => (theme === "dark" ? { ...c, l: color("color.tier.2", theme).l + 0.05 } : c),
    });
    expect(introduced(tierFailures, mutant).some((f) => f.includes("color.tier.2") && f.includes("(dark)"))).toBe(true);
  });

  it("giving a tier a hue breaks its neutrality", () => {
    const mutant = mutate({ "color.tier.2": (c) => ({ ...c, c: 0.05, h: 250 }) });
    expect(introduced(tierFailures, mutant).some((f) => f.includes("color.tier.2 chroma"))).toBe(true);
  });
});

describe("Mutation - text.tertiary lowered by 0.05 L fails the colour suite (ADR-065 stage 2 acceptance)", () => {
  it("lowering text.tertiary lightness by 0.05 in every theme produces a failure naming it", () => {
    const mutant = mutate({ "color.text.tertiary": (c) => ({ ...c, l: c.l - 0.05 }) });
    const found = introduced(suiteFailures, mutant);
    expect(found.some((f) => f.includes("color.text.tertiary")), found.join("\n")).toBe(true);
  });
});

describe("Mutation - weakened contrast and distinctness are caught", () => {
  it("border.strong moved onto the canvas lightness fails the non-text check (INV-CLR-027)", () => {
    const mutant = mutate({ "color.border.strong": (c, theme) => ({ ...c, l: color("color.surface.canvas", theme).l }) });
    expect(introduced(nonTextFailures, mutant).some((f) => f.startsWith("color.border.strong"))).toBe(true);
  });

  it("light-hc tertiary text lifted to L 0.6 fails the 7:1 check (INV-CLR-026)", () => {
    const mutant = mutate({ "color.text.tertiary": (c, theme) => (theme === "light-hc" ? { ...c, l: 0.6 } : c) });
    expect(introduced(hcTextFailures, mutant).some((f) => f.includes("(light-hc)"))).toBe(true);
  });

  it("fault.base painted as attention.base fails the meaning distinctness check (INV-CLR-014)", () => {
    const mutant = mutate({ "color.fault.base": (_c, theme) => color("color.attention.base", theme) });
    expect(
      introduced((p) => roleFailures(p, ["normal"]), mutant).some((f) => f.includes("color.attention.base/color.fault.base")),
    ).toBe(true);
  });

  it("degraded.base saturated to attention's chroma fails the drain check (INV-CLR-016)", () => {
    const mutant = mutate({ "color.degraded.base": (c, theme) => ({ ...c, c: color("color.attention.base", theme).c }) });
    expect(introduced(drainFailures, mutant).length).toBeGreaterThan(0);
  });
});

describe("Mutation - a confidence role off the 0.80 step is caught (INV-CLR-029)", () => {
  it("the committed confidenceRole satisfies every side of the step", () => {
    const step = confidenceStep(confidenceRole);
    for (const side of ["below", "atOrAbove", "notFinite"]) {
      expect(fc.check(step[side], STEP_RUNS[side]).failed, side).toBe(false);
    }
  });

  it("a role gated at 0.70 instead of 0.80 fails below the gate", () => {
    const gatedLow = (v) => (!Number.isFinite(v) ? "unknown" : v < 0.7 ? "attention" : "neutral");
    expect(fc.check(confidenceStep(gatedLow).below, STEP_RUNS.below).failed).toBe(true);
  });

  it("a role that calls NaN neutral (the reassuring default) fails the not-finite side", () => {
    const reassuring = (v) => (v < 0.8 ? "attention" : "neutral");
    expect(fc.check(confidenceStep(reassuring).notFinite, STEP_RUNS.notFinite).failed).toBe(true);
  });
});

describe("Mutation - the mutation harness itself", () => {
  it("an empty mutation introduces no failure, so every finding above comes from its corruption", () => {
    expect(introduced(suiteFailures, mutate({}))).toEqual([]);
  });
});
