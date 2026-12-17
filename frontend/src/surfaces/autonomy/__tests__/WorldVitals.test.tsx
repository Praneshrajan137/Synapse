import type { WorldVital } from "@lib/autonomy";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WorldVitals } from "../WorldVitals";
// Bootstrap i18n so world.* copy resolves.
import "@i18n/index";

function vital(over: Partial<WorldVital> = {}): WorldVital {
  return {
    city: "bengaluru",
    kind: "live",
    synthetic: true,
    fillRate: 0.97,
    spoilageRate: 0.01,
    pendingOrders: 2,
    demandRate: 1.2,
    restocks: 4,
    simTimeMin: 120,
    skuCount: 2,
    ...over,
  };
}

describe("WorldVitals", () => {
  it("labels a live world as a simulation and shows its vitals", () => {
    render(<WorldVitals worlds={[vital()]} />);
    expect(screen.getByText(/simulated world/i)).toBeInTheDocument();
    // fill rate rendered as a percentage.
    expect(screen.getByText("97%")).toBeInTheDocument();
  });

  it("renders a stalled world as degraded, not as healthy vitals", () => {
    render(<WorldVitals worlds={[vital({ kind: "stalled", fillRate: null })]} />);
    expect(screen.getByText(/world clock stalled/i)).toBeInTheDocument();
    // No fabricated vitals for a stalled world.
    expect(screen.queryByText("97%")).not.toBeInTheDocument();
  });

  it("renders an unreachable world honestly", () => {
    render(<WorldVitals worlds={[vital({ kind: "unreachable", fillRate: null })]} />);
    expect(screen.getByText(/world unreachable/i)).toBeInTheDocument();
  });

  // ADR-066 3.7: only a value outside its limit takes a meaning colour, and a
  // world that cannot be read is degraded (reduced information), not a fault.
  it("colours only a vital outside its limit, as attention", () => {
    render(<WorldVitals worlds={[vital({ fillRate: 0.85 })]} />);
    expect(screen.getByText("85%").className).toMatch(/\btext-attention-fg\b/);
    // Spoilage at 1% is inside its 5% limit, so it carries no meaning colour.
    expect(screen.getByText("1%").className).not.toMatch(/attention|fault|degraded|verified/);
  });

  it("marks a stalled world as degraded, never as a fault", () => {
    render(<WorldVitals worlds={[vital({ kind: "stalled", fillRate: null })]} />);
    const stalled = screen.getByText(/world clock stalled/i);
    expect(stalled.className).toMatch(/\btext-degraded-fg\b/);
    expect(stalled.className).not.toMatch(/fault/);
  });
});
