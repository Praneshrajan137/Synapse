import type { EscalationMessage } from "@domain/escalation";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EscalationCard } from "../EscalationCard";

// FE-INV-007 (I-5): below the 0.70 gate an approval also needs a reason (ADR-065
// 3.3), so the card opens with Reject focused and a reflexive Enter cannot approve.
// At or above that gate Approve takes the default focus. An unknown confidence never
// clears the gate.

function escalationAt(confidence: number): EscalationMessage {
  return {
    type: "escalation",
    decision_id: "11111111-1111-4111-8111-111111111111",
    tier: "tier_3",
    confidence,
    proposals: [],
    recommended_action: {},
    violations: [],
    reason: "confidence",
  };
}

function renderCard(confidence: number): void {
  render(
    <EscalationCard
      message={escalationAt(confidence)}
      receivedAt={Date.now()}
      pending={false}
      onCommit={vi.fn()}
    />,
  );
}

describe("EscalationCard default focus (FE-INV-007)", () => {
  it("focuses Reject, not Approve, when the confidence is below the 0.70 gate", () => {
    renderCard(0.69);
    expect(screen.getByRole("button", { name: /^Reject/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: /^Approve/ })).not.toHaveFocus();
  });

  it("treats an unknown confidence as below the gate", () => {
    renderCard(Number.NaN);
    expect(screen.getByRole("button", { name: /^Reject/ })).toHaveFocus();
  });

  it("focuses Approve at the 0.70 gate", () => {
    renderCard(0.7);
    expect(screen.getByRole("button", { name: /^Approve/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: /^Reject/ })).not.toHaveFocus();
  });
});
