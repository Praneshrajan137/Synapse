import { TierBadge } from "@ds/compounds/TierBadge";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

describe("TierBadge", () => {
  it("renders the tier label", () => {
    render(<TierBadge tier="tier_3" />);
    expect(screen.getByText("Tier 3")).toBeInTheDocument();
  });

  it("exposes the SLA in the accessible label", () => {
    render(<TierBadge tier="tier_2" />);
    const badge = screen.getByLabelText(/Tier 2/i);
    expect(badge).toBeInTheDocument();
  });

  it("carries the tier on the neutral lightness ramp: a neutral badge with a tier pip, no meaning colour", () => {
    for (const [tier, n] of [
      ["tier_1", 1],
      ["tier_2", 2],
      ["tier_3", 3],
      ["tier_4", 4],
    ] as const) {
      const { unmount } = render(<TierBadge tier={tier} />);
      const badge = screen.getByLabelText(new RegExp(`Tier ${n}`));
      expect(badge.className, tier).toMatch(/\bbg-surface-sunken\b/);
      expect(badge.querySelector(`.bg-tier-${n}`), tier).not.toBeNull();
      expect(badge.className, tier).not.toMatch(
        /\b(?:bg|text)-(?:attention|fault|verified|degraded|interactive)/,
      );
      unmount();
    }
  });
});
