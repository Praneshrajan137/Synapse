import { cn } from "@lib/cn";
import { type VariantProps, cva } from "class-variance-authority";
import { type HTMLAttributes, forwardRef } from "react";

const BASE = "inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-xs font-semibold";

// A tone is a meaning, never decoration (ADR-066 3.1, rule 2). Four meanings earn
// colour, `interactive` marks what can be acted on, and everything else is
// `neutral`. `verified` is only for state checked against evidence: a chain
// verified, an outcome confirmed, an audit row recorded. "Live", "up" and
// "healthy" are neutral. The `-subtle` role tints the ground; `-fg` carries text.
const badge = cva(BASE, {
  variants: {
    tone: {
      neutral: "bg-surface-sunken text-ink-muted",
      attention: "bg-attention-subtle text-attention-fg",
      fault: "bg-fault-subtle text-fault-fg",
      verified: "bg-verified-subtle text-verified-fg",
      degraded: "bg-degraded-subtle text-degraded-fg",
      interactive: "bg-interactive-subtle text-interactive",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badge> {}

/** The six tones (tasks.md 2.0): neutral, attention, fault, verified, degraded, interactive. */
export type BadgeTone = NonNullable<BadgeProps["tone"]>;

export const Badge = forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, tone, ...props }, ref) => (
    <span ref={ref} className={cn(badge({ tone }), className)} {...props} />
  ),
);
Badge.displayName = "Badge";
