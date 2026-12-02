import type { DecisionInitiator } from "@domain/primitives";
import { cn } from "@lib/cn";
import { useTranslation } from "react-i18next";
import { SyntheticBadge } from "./SyntheticBadge";

interface InitiatorBadgeProps {
  readonly initiator: DecisionInitiator;
  readonly className?: string | undefined;
}

/**
 * The three-way decision origin (ADR-053): `autonomous` (the SensorLoop
 * convened it itself), `synthetic` (demo traffic), or `operator`
 * (human-injected). This is the honest replacement for regexing an `order_id`
 * the UI never cleanly sees.
 *
 * Each origin is told apart by form and words, never by colour (ADR-065 3.9,
 * FE-INV-072):
 *   - autonomous: neutral text, a SOLID outline, ⟳ and "Self-initiated". It is
 *     not something the reader can act on, so it never takes the interactive
 *     colour, and it is never dashed, which would call it generated;
 *   - synthetic: exactly the SyntheticBadge (dashed, ◌, the demo label);
 *   - operator: no badge. A human's own order is the unmarked case, so the
 *     badge draws the eye only to what is NOT a human's doing.
 */
export function InitiatorBadge({ initiator, className }: InitiatorBadgeProps) {
  const { t } = useTranslation("common");

  if (initiator === "operator") return null;
  if (initiator === "synthetic") return <SyntheticBadge className={className} />;

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-xs font-semibold",
        "border border-solid border-border-strong text-ink-muted",
        className,
      )}
      role="img"
      aria-label={t("initiator.autonomous.aria")}
      title={t("initiator.autonomous.title")}
    >
      <span aria-hidden>⟳</span>
      {t("initiator.autonomous.label")}
    </span>
  );
}
