// Confidence and agent identity, as colour roles (ADR-066 3.2 and 3.3).
//
// Confidence colour is a STEP at the I-5 autonomy gate, never a gradient. The
// system treats the values either side of the gate in opposite ways, so a
// continuous scale would tell the reader they are nearly the same. Below
// CONFIDENCE_GATE.high a person decides and the value takes the attention role;
// at or above it the value is neutral. Nothing is green, because no scored
// outcome has calibrated the number.
//
// Agent identity is rationed: an agent's frozen hue (INV-CLR-012) mixes toward the
// quiet `agent-rest` role and reaches full strength only on activity. Every string
// returned here is built from role variables, never from a colour literal
// (INV-CLR-009).

/**
 * The I-5 confidence gates. At or above `high` the system acts alone; below it a
 * person decides; below `low` an approval also needs a reason. Every confidence
 * cut-off in `src` comes from here.
 */
export const CONFIDENCE_GATE = { low: 0.7, high: 0.8 } as const;

export type ConfidenceZone = "low" | "escalation" | "autonomous";

/**
 * The zone a confidence value falls in against the I-5 gates: below `low` is
 * "low", from `low` up to `high` is "escalation", and `high` or more is
 * "autonomous". A value that is not finite is "low", so a missing confidence
 * never reads as one the system would act on alone.
 */
export function confidenceZone(value: number): ConfidenceZone {
  if (!Number.isFinite(value) || value < CONFIDENCE_GATE.low) return "low";
  if (value < CONFIDENCE_GATE.high) return "escalation";
  return "autonomous";
}

/** The colour role a confidence value takes. */
export type ConfidenceRole = "attention" | "neutral" | "unknown";

/**
 * The colour role of a confidence value: "attention" below `CONFIDENCE_GATE.high`,
 * where a person decides; "neutral" at or above it; "unknown" when the value is
 * not a finite number, because an absent confidence has no position against the
 * gate (I-7).
 */
export function confidenceRole(value: number): ConfidenceRole {
  if (!Number.isFinite(value)) return "unknown";
  return value < CONFIDENCE_GATE.high ? "attention" : "neutral";
}

function clamp01(value: number): number {
  if (!Number.isFinite(value)) return 0;
  if (value < 0) return 0;
  if (value > 1) return 1;
  return value;
}

/** The quiet base every agent hue drains toward. */
const AGENT_REST = "rgb(var(--color-agent-rest))";

/**
 * A colour mix that drains an agent's identity colour toward `agent-rest` as a
 * function of activity in [0, 1]: 18% identity at rest, 100% at full activity.
 * `agentVar` is the agent's role colour from `AGENT_COLOR_VAR`, such as
 * rgb(var(--color-agent-pricing-oracle)). Colour is rationed so it carries signal
 * when it appears (PR-CLR-002).
 */
export function rationedAgentColor(agentVar: string, activity: number): string {
  const pct = Math.round(18 + clamp01(activity) * 82);
  return `color-mix(in oklab, ${agentVar} ${pct}%, ${AGENT_REST})`;
}

/**
 * What an agent is DOING, as a chromatic state. Identity hue is frozen
 * (INV-CLR-012); process state is a factor on the identity share of the mix,
 * strictly monotone with cognitive activity (INV-CLR-017). `recovered` is absent:
 * recovery is a motion event, not a colour.
 */
export type AgentProcessState =
  | "interrupted"
  | "waiting"
  | "thinking"
  | "debating"
  | "acting"
  | "escalated";

/**
 * The identity share of each process state, the `factor.agentstate.*` tokens that
 * the generated token file also declares as `--factor-agentstate-*`. `escalated`
 * holds full identity: urgency is carried by the attention mark, never by a change
 * of hue (MR-CLR-004).
 */
export const AGENT_STATE_FACTOR: Record<AgentProcessState, number> = {
  interrupted: 0.25,
  waiting: 0.35,
  thinking: 0.55,
  debating: 0.8,
  acting: 1,
  escalated: 1,
};

/**
 * The identity colour of an agent in a process state: the state's factor is the
 * identity share of a colour mix toward `agent-rest`. An interrupted agent is
 * nearly achromatic but never invisible (the floor is 0.25, INV-CLR-017).
 * `agentVar` is the agent's role colour from `AGENT_COLOR_VAR`.
 */
export function processStateColor(agentVar: string, state: AgentProcessState): string {
  const pct = Math.round(AGENT_STATE_FACTOR[state] * 100);
  return `color-mix(in oklab, ${agentVar} ${pct}%, ${AGENT_REST})`;
}
