import { cn } from "@lib/cn";
import { useTranslation } from "react-i18next";

/**
 * Which scope of synthetic provenance this badge marks.
 *
 *   "decision"  - ONE traffic-generator decision (`is_synthetic`, ADR-044 D5).
 *   "aggregate" - a rolled-up value every input of which came from a state
 *                 whose `is_synthetic` is true (R4.3). Distinct copy on
 *                 purpose: the per-row label describes one row, and would
 *                 understate an aggregate whose ENTIRE basis is a seeded
 *                 simulation.
 */
export type SyntheticBadgeVariant = "decision" | "aggregate";

interface SyntheticBadgeProps {
  readonly variant?: SyntheticBadgeVariant;
  readonly className?: string | undefined;
}

const COPY: Record<SyntheticBadgeVariant, { label: string; aria: string; title: string }> = {
  decision: {
    label: "synthetic.label",
    aria: "synthetic.aria",
    title: "synthetic.title",
  },
  aggregate: {
    label: "synthetic.aggregate_label",
    aria: "synthetic.aggregate_aria",
    title: "synthetic.aggregate_title",
  },
};

/**
 * Marks synthetic provenance so simulated data is never mistaken for real
 * commerce (FE-INV-036, R4.3). Form says how a thing is known (ADR-065 3.1,
 * rule 3): demo traffic is generated rather than observed, so the mark is a
 * DASHED outline with the glyph ◌ and the words, in neutral text. No colour
 * carries it, so it reads the same under colour-vision deficiency, greyscale
 * and print.
 *
 * It never moves. A settled audit row is not an arriving event, and a demo
 * mark that pulsed would claim activity it does not have (ADR-065 1.2, claim 11).
 */
export function SyntheticBadge({ variant = "decision", className }: SyntheticBadgeProps) {
  const { t } = useTranslation("common");
  const copy = COPY[variant];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-xs font-semibold",
        "border border-dashed border-border-strong text-ink-muted",
        className,
      )}
      role="img"
      aria-label={t(copy.aria)}
      title={t(copy.title)}
    >
      <span aria-hidden>◌</span>
      {t(copy.label)}
    </span>
  );
}
