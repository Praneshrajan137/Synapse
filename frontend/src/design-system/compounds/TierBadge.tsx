import { TIER_DESCRIPTION, TIER_LABEL, TIER_SLA_MS, type Tier } from "@lib/confidence";
import { fmt } from "@lib/formatters";
import { Badge } from "../primitives/Badge";

interface TierBadgeProps {
  readonly tier: Tier;
  readonly title?: string;
}

const TIER_PIP: Record<Tier, string> = {
  tier_1: "bg-tier-1",
  tier_2: "bg-tier-2",
  tier_3: "bg-tier-3",
  tier_4: "bg-tier-4",
};

/**
 * Pill indicating which decision tier (1–4) produced a result, with the SLA
 * encoded in the tooltip. Anchored to orchestrator/consensus/tier_router.py.
 */
export function TierBadge({ tier, title }: TierBadgeProps) {
  const sla = TIER_SLA_MS[tier];
  return (
    <Badge
      tone="neutral"
      className="gap-1.5"
      title={title ?? `${TIER_DESCRIPTION[tier]} • SLA ${fmt.durationMs(sla)}`}
      aria-label={`${TIER_LABEL[tier]}: ${TIER_DESCRIPTION[tier]}`}
    >
      <span aria-hidden className={`size-2 rounded-full ${TIER_PIP[tier]}`} />
      {TIER_LABEL[tier]}
    </Badge>
  );
}
