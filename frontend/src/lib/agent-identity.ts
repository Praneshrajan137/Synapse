// Canonical presentation identity for the eight SYNAPSE agents.
//
// One source of truth for an agent's human label, its two-letter monogram, and
// its colour role (INV-CLR-012: the 8 agent hues are FROZEN; changing one needs a
// version bump and an ADR supersede note). Colour reaches a component ONLY through
// these `--color-agent-*` roles, never a literal (INV-CLR-009).
//
// `ProposalConstellation` re-exports `AGENT_NAMES` / `AgentName` from here so
// there is exactly one frozen registry shared by every agent-aware surface
// (the constellation, the Council strip, the Pulse).

/** Frozen 8-agent registry — must match `agents/*` and CLAUDE.md, in order. */
export const AGENT_NAMES = [
  "demand_prophet",
  "routing_navigator",
  "inventory_sentinel",
  "freshness_guardian",
  "pricing_oracle",
  "disruption_shield",
  "supplier_trust",
  "sustainability_agent",
] as const;

export type AgentName = (typeof AGENT_NAMES)[number];

/** Human-facing label. Locale-stable; not translated (proper noun). */
export const AGENT_LABEL: Record<AgentName, string> = {
  demand_prophet: "Demand Prophet",
  routing_navigator: "Routing Navigator",
  inventory_sentinel: "Inventory Sentinel",
  freshness_guardian: "Freshness Guardian",
  pricing_oracle: "Pricing Oracle",
  disruption_shield: "Disruption Shield",
  supplier_trust: "Supplier Trust",
  sustainability_agent: "Sustainability Agent",
};

/** Two-letter monogram — icon-free, locale-stable, fits a small node. */
export const AGENT_INITIALS: Record<AgentName, string> = {
  demand_prophet: "DP",
  routing_navigator: "RN",
  inventory_sentinel: "IS",
  freshness_guardian: "FG",
  pricing_oracle: "PO",
  disruption_shield: "DS",
  supplier_trust: "ST",
  sustainability_agent: "SA",
};

/**
 * Per-agent colour, as the CSS colour of its generated role, resolved at render
 * time. The hue is frozen (INV-CLR-012); the role holds the right variant for each
 * theme under `[data-theme]`. Use the value wherever CSS takes a colour; never
 * inline a literal.
 */
export const AGENT_COLOR_VAR: Record<AgentName, string> = {
  demand_prophet: "rgb(var(--color-agent-demand-prophet))",
  routing_navigator: "rgb(var(--color-agent-routing-navigator))",
  inventory_sentinel: "rgb(var(--color-agent-inventory-sentinel))",
  freshness_guardian: "rgb(var(--color-agent-freshness-guardian))",
  pricing_oracle: "rgb(var(--color-agent-pricing-oracle))",
  disruption_shield: "rgb(var(--color-agent-disruption-shield))",
  supplier_trust: "rgb(var(--color-agent-supplier-trust))",
  sustainability_agent: "rgb(var(--color-agent-sustainability-agent))",
};

/** Convenience accessor: the agent's role colour. */
export function agentColorVar(agent: AgentName): string {
  return AGENT_COLOR_VAR[agent];
}
