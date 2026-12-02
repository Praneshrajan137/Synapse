import { CONFIDENCE_GATE, confidenceRole, confidenceZone } from "@lib/chromatics";
import { cn } from "@lib/cn";
import { formatConfidence } from "@lib/confidence";

interface ConfidenceChipProps {
  readonly value: number;
  readonly band?: { readonly lower: number; readonly upper: number };
  readonly className?: string;
  readonly ariaLabel?: string;
}

type ConfidenceRole = ReturnType<typeof confidenceRole>;

// Confidence colour is a STEP at the autonomy gate, never a gradient (ADR-065
// 3.3): below CONFIDENCE_GATE.high a person decides, so the chip takes the
// attention role; at or above it the chip is neutral. Nothing is green, because
// no scored outcome has calibrated the number.
const ROLE_CLASS: Record<ConfidenceRole, string> = {
  attention: "bg-attention-subtle text-attention-fg",
  neutral: "bg-surface-sunken text-ink-muted",
  unknown: "bg-surface-sunken text-ink-subtle",
};

const GATE_PCT = Math.round(CONFIDENCE_GATE.high * 100);

function chipTitle(known: boolean, pct: number, band: ConfidenceChipProps["band"]): string {
  if (!known) return "Confidence unknown";
  if (band) {
    const lower = Math.round(band.lower * 100);
    const upper = Math.round(band.upper * 100);
    return `Confidence ${pct}% (90% interval ${lower}–${upper}%)`;
  }
  return `Confidence ${pct}% (threshold ${GATE_PCT}%)`;
}

/**
 * One confidence value, read against the I-5 gates.
 *
 * Channels, none of them colour alone (INV-CLR-011):
 *   - the two-decimal number (`formatConfidence`, Req 4.1), always;
 *   - `data-zone`: `low` (below 0.70), `escalation` (0.70 to 0.80) or
 *     `autonomous` (0.80 and above), from `confidenceZone`;
 *   - the role colour from `confidenceRole`: attention below 0.80, neutral
 *     otherwise.
 *
 * A value that is not a finite number is unknown, never a fabricated "0.00":
 * the chip shows "—", carries the accessible name "Confidence unknown", and
 * claims no zone (I-7).
 */
export function ConfidenceChip({ value, band, className, ariaLabel }: ConfidenceChipProps) {
  const role = confidenceRole(value);
  const known = Number.isFinite(value);
  const clamped = Math.max(0, Math.min(1, value));
  const pct = Math.round(clamped * 100);
  const below = clamped < CONFIDENCE_GATE.high;
  const knownName = ariaLabel ?? `Confidence ${pct} percent${below ? ", below threshold" : ""}`;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm px-1.5 py-0.5",
        "text-xs font-semibold tabular-nums",
        ROLE_CLASS[role],
        className,
      )}
      data-zone={known ? confidenceZone(clamped) : undefined}
      role="img"
      aria-label={known ? knownName : "Confidence unknown"}
      title={chipTitle(known, pct, band)}
    >
      {known && <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />}
      {known ? formatConfidence(clamped) : "—"}
    </span>
  );
}
