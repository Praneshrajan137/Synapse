import fc from "fast-check";
import { describe, expect, it } from "vitest";
import { AGENT_COLOR_VAR } from "../agent-identity";
import {
  AGENT_STATE_FACTOR,
  type AgentProcessState,
  CONFIDENCE_GATE,
  confidenceRole,
  confidenceZone,
  processStateColor,
  rationedAgentColor,
} from "../chromatics";

// ADR-066 3.3: the I-5 policy is a step function, so confidence colour is a step
// at the 0.80 gate and never a gradient. Agent identity is rationed toward the
// quiet `agent-rest` role, and every colour these helpers return is a role
// reference (INV-CLR-009).

const NOT_FINITE = [Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY] as const;

const COLOUR_FUNCTION = /\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb)\(/g;

/** Every colour function in `css` that is not a role reference: channels written in place. */
function inlineColours(css: string): string[] {
  return [...css.matchAll(COLOUR_FUNCTION)]
    .filter((match) => !css.startsWith("var(--color-", (match.index ?? 0) + match[0].length))
    .map((match) => match[0]);
}

describe("CONFIDENCE_GATE and confidenceZone: the I-5 gates", () => {
  it("are the gates the backend escalation logic uses", () => {
    expect(CONFIDENCE_GATE.low).toBe(0.7);
    expect(CONFIDENCE_GATE.high).toBe(0.8);
  });

  it("classify against the 0.70 and 0.80 gates", () => {
    expect(confidenceZone(0)).toBe("low");
    expect(confidenceZone(0.699)).toBe("low");
    expect(confidenceZone(0.7)).toBe("escalation");
    expect(confidenceZone(0.799)).toBe("escalation");
    expect(confidenceZone(0.8)).toBe("autonomous");
    expect(confidenceZone(1)).toBe("autonomous");
  });

  it("put a confidence that is not finite in the low zone, never the autonomous one", () => {
    for (const value of NOT_FINITE) {
      expect(confidenceZone(value)).toBe("low");
    }
  });
});

describe("confidenceRole: attention below the 0.80 gate, neutral at or above it", () => {
  it("asks for attention for every finite confidence below the gate, where a person decides", () => {
    fc.assert(
      fc.property(
        fc.double({ min: -1, max: CONFIDENCE_GATE.high, maxExcluded: true, noNaN: true }),
        (value) => {
          expect(confidenceRole(value)).toBe("attention");
        },
      ),
    );
  });

  it("is neutral for every confidence at or above the gate, where the system acts alone", () => {
    fc.assert(
      fc.property(fc.double({ min: CONFIDENCE_GATE.high, max: 2, noNaN: true }), (value) => {
        expect(confidenceRole(value)).toBe("neutral");
      }),
    );
  });

  it("steps at the gate itself, with no band either side", () => {
    expect(confidenceRole(0.7999)).toBe("attention");
    expect(confidenceRole(CONFIDENCE_GATE.high)).toBe("neutral");
    // The low gate changes the zone, not the colour.
    expect(confidenceRole(CONFIDENCE_GATE.low - 0.01)).toBe(confidenceRole(CONFIDENCE_GATE.low));
  });

  it("is unknown when the confidence is not a finite number (I-7)", () => {
    for (const value of NOT_FINITE) {
      expect(confidenceRole(value)).toBe("unknown");
    }
  });
});

describe("AGENT_STATE_FACTOR: the process-state grammar (INV-CLR-017)", () => {
  it("is strictly monotone with cognitive activity, and escalated keeps full identity", () => {
    const seq: AgentProcessState[] = ["interrupted", "waiting", "thinking", "debating", "acting"];
    for (let i = 1; i < seq.length; i++) {
      const cur = seq[i];
      const prev = seq[i - 1];
      if (cur === undefined || prev === undefined) continue;
      expect(AGENT_STATE_FACTOR[cur]).toBeGreaterThan(AGENT_STATE_FACTOR[prev]);
    }
    expect(AGENT_STATE_FACTOR.interrupted).toBe(0.25);
    expect(AGENT_STATE_FACTOR.acting).toBe(1);
    expect(AGENT_STATE_FACTOR.escalated).toBe(1);
  });
});

describe("processStateColor: identity rationed by process state", () => {
  const agent = AGENT_COLOR_VAR.demand_prophet;

  it("keeps the agent's role colour as the hue term, at the state's share", () => {
    expect(processStateColor(agent, "interrupted")).toContain(`${agent} 25%`);
    expect(processStateColor(agent, "thinking")).toContain(`${agent} 55%`);
    expect(processStateColor(agent, "acting")).toContain(`${agent} 100%`);
  });

  it("drains toward the agent-rest role", () => {
    expect(processStateColor(agent, "waiting")).toBe(
      `color-mix(in oklab, ${agent} 35%, rgb(var(--color-agent-rest)))`,
    );
  });

  it("gives escalated the same colour as acting: urgency is a mark, not a hue", () => {
    expect(processStateColor(agent, "escalated")).toBe(processStateColor(agent, "acting"));
  });

  it("returns role references only, never channels written in place (INV-CLR-009)", () => {
    for (const state of Object.keys(AGENT_STATE_FACTOR) as AgentProcessState[]) {
      expect(inlineColours(processStateColor(agent, state))).toEqual([]);
    }
  });
});

describe("rationedAgentColor: quiet by default", () => {
  const agent = AGENT_COLOR_VAR.pricing_oracle;

  it("is 18% identity at rest and 100% at full activity, mixed toward agent-rest", () => {
    expect(rationedAgentColor(agent, 0)).toBe(
      `color-mix(in oklab, ${agent} 18%, rgb(var(--color-agent-rest)))`,
    );
    expect(rationedAgentColor(agent, 1)).toContain(`${agent} 100%`);
  });

  it("clamps activity into [0, 1], and an activity that is not finite is rest", () => {
    expect(rationedAgentColor(agent, -1)).toBe(rationedAgentColor(agent, 0));
    expect(rationedAgentColor(agent, 5)).toBe(rationedAgentColor(agent, 1));
    expect(rationedAgentColor(agent, Number.NaN)).toBe(rationedAgentColor(agent, 0));
  });

  it("returns role references only, for every activity (INV-CLR-009)", () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (activity) => {
        expect(inlineColours(rationedAgentColor(agent, activity))).toEqual([]);
      }),
    );
  });
});
