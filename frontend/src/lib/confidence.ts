// Confidence and tier helpers. Every confidence cut-off here comes from
// CONFIDENCE_GATE (`lib/chromatics.ts`), the I-5 gates, so no screen can band a
// confidence at a number the policy does not use (ADR-066 3.3). Tier SLAs mirror
// tier_router.py.

import { CONFIDENCE_GATE, type ConfidenceZone, confidenceZone } from "@lib/chromatics";

export type Tier = "tier_1" | "tier_2" | "tier_3" | "tier_4";

/** A confidence band is its I-5 zone: `low`, `escalation` or `autonomous`. */
export type ConfidenceBand = ConfidenceZone;

export const TIER_SLA_MS: Record<Tier, number> = {
  tier_1: 100,
  tier_2: 500,
  tier_3: 15_000,
  tier_4: 120_000,
};

export const TIER_LABEL: Record<Tier, string> = {
  tier_1: "Tier 1",
  tier_2: "Tier 2",
  tier_3: "Tier 3",
  tier_4: "Tier 4",
};

export const TIER_DESCRIPTION: Record<Tier, string> = {
  tier_1: "RL-only, single agent (<100ms)",
  tier_2: "Lightweight LLM, 2–3 agents (<500ms)",
  tier_3: "Multi-agent debate, up to 3 rounds (2–15s)",
  tier_4: "System-wide, Monte Carlo + 70B LLM (15–120s)",
};

/** The band of a confidence value: its zone against the I-5 gates (`confidenceZone`). */
export function confidenceBand(value: number): ConfidenceBand {
  return confidenceZone(value);
}

/**
 * Format a confidence value as two decimals, "0.00" to "1.00" (Req 4.1). A finite
 * value is clamped into [0, 1]. A value that is not finite is unknown and renders
 * "—", never a fabricated "0.00" (I-7).
 *
 * This is the single source of the two-decimal channel: both the design-system
 * `ConfidenceChip` and the `operations` surface consume it.
 */
export function formatConfidence(x: number): string {
  if (!Number.isFinite(x)) return "—";
  return Math.min(1, Math.max(0, x)).toFixed(2);
}

/**
 * Whether a confidence value is below `threshold`, by default the low I-5 gate. A
 * value that is not finite counts as below: an unknown confidence never clears a
 * gate.
 */
export function isBelowThreshold(value: number, threshold: number = CONFIDENCE_GATE.low): boolean {
  return !Number.isFinite(value) || value < threshold;
}
