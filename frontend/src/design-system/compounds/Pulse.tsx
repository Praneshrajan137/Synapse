import { confidenceRole, confidenceZone } from "@lib/chromatics";
import { cn } from "@lib/cn";
import type { Tier } from "@lib/confidence";
import { useMemo } from "react";

/**
 * Pulse - the decision rate, the agents' aggregate confidence and the tier mix, as one
 * dial.
 *
 * ADR-066 3.5: motion says what changed or what needs a person, and then stops. This
 * dial used to breathe forever, even at "no signal", so a still system looked busy. It
 * is static now: the numerals and the zone word carry the state, and the ring shows the
 * tier mix.
 *
 * ADR-066 3.3: confidence colour is a step, not a gradient. Below the 0.80 gate the
 * ring takes the attention colour, because a person decides there. At or above the gate
 * it is neutral, because an agent's own estimate is not assurance. With no signal it is
 * the unknown border. Nothing is green.
 *
 * Accessibility: one `role="img"` with a full-sentence label. The rate, the percentage
 * and the zone word are also rendered as text (INV-CLR-011).
 */

const TIER_ORDER: readonly Tier[] = ["tier_1", "tier_2", "tier_3", "tier_4"];
const TIER_STROKE: Record<Tier, string> = {
  tier_1: "stroke-tier-1",
  tier_2: "stroke-tier-2",
  tier_3: "stroke-tier-3",
  tier_4: "stroke-tier-4",
};

const ZONE_WORD = {
  low: "needs review",
  escalation: "on the gate",
  autonomous: "autonomous",
} as const;

/** The ring's colour by confidence role (ADR-066 3.3). */
const ROLE_STROKE = {
  attention: "rgb(var(--color-attention-base))",
  neutral: "rgb(var(--color-text-secondary))",
  unknown: "rgb(var(--color-border-strong))",
} as const;

const RING_RADIUS = 44;
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS;

function clamp01(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return value < 0 ? 0 : value > 1 ? 1 : value;
}

export interface PulseProps {
  /** Live decision rate, decisions per minute. */
  readonly rate: number;
  /** Rolling aggregate confidence in [0,1], or null when no decisions yet. */
  readonly confidence: number | null;
  /** Count of recent decisions per tier: drives the ring segments. */
  readonly tierMix?: Partial<Record<Tier, number>> | undefined;
  readonly className?: string | undefined;
}

export function Pulse({ rate, confidence, tierMix, className }: PulseProps) {
  const hasSignal = confidence !== null && Number.isFinite(confidence);
  const conf = hasSignal ? clamp01(confidence as number) : 0;
  const zone = hasSignal ? confidenceZone(conf) : null;
  const stroke = ROLE_STROKE[hasSignal ? confidenceRole(conf) : "unknown"];

  const arcs = useMemo(() => {
    const counts = TIER_ORDER.map((t) => Math.max(0, tierMix?.[t] ?? 0));
    const total = counts.reduce((a, b) => a + b, 0);
    if (total === 0) return null;
    let offset = 0;
    const out: { tier: Tier; len: number; offset: number }[] = [];
    TIER_ORDER.forEach((tier, i) => {
      const len = ((counts[i] ?? 0) / total) * RING_CIRCUMFERENCE;
      if (len > 0) out.push({ tier, len, offset });
      offset += len;
    });
    return out;
  }, [tierMix]);

  const ratePretty = Math.round(Number.isFinite(rate) ? Math.max(0, rate) : 0);
  const pct = hasSignal ? Math.round(conf * 100) : null;
  const zoneWord = zone ? ZONE_WORD[zone] : null;
  const ariaLabel =
    hasSignal && zoneWord
      ? `System pulse: ${ratePretty} decisions per minute, aggregate confidence ${pct} percent \u2014 ${zoneWord}.`
      : `System pulse: ${ratePretty} decisions per minute, no confidence signal yet.`;

  return (
    <figure
      className={cn("relative flex aspect-square w-full max-w-[260px] flex-col", className)}
      role="img"
      aria-label={ariaLabel}
      data-confidence-role={hasSignal ? confidenceRole(conf) : "unknown"}
    >
      <svg
        className="size-full"
        viewBox="0 0 100 100"
        preserveAspectRatio="xMidYMid meet"
        aria-hidden="true"
      >
        {/* The base ring is always present, so the dial reads even with no decisions. */}
        <circle
          cx={50}
          cy={50}
          r={RING_RADIUS}
          fill="none"
          className="stroke-border"
          strokeWidth={2}
        />
        {/* Tier-mix segments. None means no decisions in the window. */}
        {arcs?.map((a) => (
          <circle
            key={a.tier}
            cx={50}
            cy={50}
            r={RING_RADIUS}
            fill="none"
            className={TIER_STROKE[a.tier]}
            strokeWidth={3}
            strokeDasharray={`${a.len} ${RING_CIRCUMFERENCE - a.len}`}
            strokeDashoffset={-a.offset}
            strokeLinecap="butt"
            transform="rotate(-90 50 50)"
          />
        ))}
        {/* The confidence ring: attention below the gate, neutral at or above it. */}
        <circle
          cx={50}
          cy={50}
          r={30}
          className="fill-surface-sunken"
          stroke={stroke}
          strokeWidth={hasSignal ? 2 : 1.5}
        />
      </svg>

      {/* The readout: colour is never the only channel (INV-CLR-011). */}
      <figcaption className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="text-3xl font-semibold tabular-nums leading-none text-ink">
          {ratePretty}
        </span>
        <span className="mt-0.5 text-xs text-ink-subtle">dec / min</span>
        <span className="mt-2 inline-flex items-center gap-1.5 text-xs">
          <span className="tabular-nums text-ink">{pct !== null ? `${pct}%` : "\u2014"}</span>
          <span className="text-ink-muted">{zone ? ZONE_WORD[zone] : "no signal"}</span>
        </span>
      </figcaption>
    </figure>
  );
}
