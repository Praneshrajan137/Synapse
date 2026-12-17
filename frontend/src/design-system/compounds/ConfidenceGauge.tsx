import { CONFIDENCE_GATE, confidenceRole } from "@lib/chromatics";
import { cn } from "@lib/cn";
import { formatConfidence } from "@lib/confidence";

interface ConfidenceGaugeProps {
  readonly value: number;
  /** Width of the track in px. */
  readonly size?: number;
  /** Height of the track in px. */
  readonly thickness?: number;
  readonly label?: string;
}

type ConfidenceRole = ReturnType<typeof confidenceRole>;

/** The two I-5 gates every confidence track draws (ADR-066 3.3, INV-CLR-007's replacement). */
export const CONFIDENCE_GAUGE_TICKS = [CONFIDENCE_GATE.low, CONFIDENCE_GATE.high] as const;

const TEXT_CLASS: Record<ConfidenceRole, string> = {
  attention: "text-attention-fg",
  neutral: "text-ink",
  unknown: "text-ink-subtle",
};

const MARKER_CLASS: Record<ConfidenceRole, string> = {
  attention: "fill-attention",
  neutral: "fill-ink",
  unknown: "fill-none",
};

/** Horizontal room either side of the track, so a marker at 0 or 1 is not clipped. */
const PAD = 3;
/** How far the gate ticks and the marker reach beyond the track. */
const REACH = 4;

/**
 * Confidence as a position on a 0 to 1 track (ADR-066 3.3, 3.7). Position on a
 * common scale is the most accurately read encoding, so the value is a marker
 * on the track, the 0.70 and 0.80 gates are ticks on the same track, and the
 * two-decimal number is printed above it. The export name is kept from the
 * angle-based dial this replaces.
 *
 * Colour is a step, not a gradient: the number and the marker take the
 * attention role below the 0.80 gate and are neutral at or above it. A value
 * that is not finite has no position, so it draws no marker and reads "—".
 */
export function ConfidenceGauge({ value, size = 160, thickness = 6, label }: ConfidenceGaugeProps) {
  const name = label ?? "Confidence";
  const role = confidenceRole(value);
  const known = Number.isFinite(value);
  const clamped = Math.max(0, Math.min(1, value));
  const numeric = known ? formatConfidence(clamped) : "—";
  const below = clamped < CONFIDENCE_GATE.high;
  const ariaLabel = known
    ? `${name} ${numeric}${below ? ", below threshold" : ""}`
    : `${name} unknown`;

  const width = Math.max(size, 2 * PAD + 1);
  const trackWidth = width - 2 * PAD;
  const height = thickness + 2 * REACH;
  const xFor = (v: number): number => PAD + v * trackWidth;

  return (
    <div
      role="img"
      aria-label={ariaLabel}
      title={ariaLabel}
      data-zone={known ? zoneOf(clamped) : undefined}
      className="inline-flex flex-col gap-1"
      style={{ width }}
    >
      <span className={cn("text-sm font-semibold tabular-nums", TEXT_CLASS[role])}>{numeric}</span>
      <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
        <rect
          data-part="track"
          x={PAD}
          y={REACH}
          width={trackWidth}
          height={thickness}
          rx={thickness / 2}
          className="fill-surface-sunken stroke-border-strong"
          strokeWidth={1}
        />
        {CONFIDENCE_GAUGE_TICKS.map((gate) => (
          <line
            key={gate}
            data-gate={gate.toFixed(2)}
            x1={xFor(gate)}
            y1={0}
            x2={xFor(gate)}
            y2={height}
            className="stroke-ink-muted"
            strokeWidth={1}
          />
        ))}
        {known && (
          <rect
            data-part="marker"
            data-value={numeric}
            x={xFor(clamped) - 1.5}
            y={0}
            width={3}
            height={height}
            rx={1}
            className={MARKER_CLASS[role]}
          />
        )}
      </svg>
    </div>
  );
}

function zoneOf(value: number): "low" | "escalation" | "autonomous" {
  if (value < CONFIDENCE_GATE.low) return "low";
  if (value < CONFIDENCE_GATE.high) return "escalation";
  return "autonomous";
}
