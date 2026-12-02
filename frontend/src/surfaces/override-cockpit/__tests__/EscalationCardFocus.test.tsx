import type { EscalationMessage } from "@domain/escalation";
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { EscalationCard } from "../EscalationCard";

// FE-INV-007 (I-5): below the 0.80 gate a person decides, so the card opens with
// Reject focused and a reflexive Enter cannot approve. At or above the gate,
// Approve takes the default focus. An unknown confidence never clears the gate.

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
  it("focuses Reject, not Approve, when the confidence is below the gate", () => {
    renderCard(0.79);
    expect(screen.getByRole("button", { name: /^Reject/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: /^Approve/ })).not.toHaveFocus();
  });

  it("treats an unknown confidence as below the gate", () => {
    renderCard(Number.NaN);
    expect(screen.getByRole("button", { name: /^Reject/ })).toHaveFocus();
  });

  it("focuses Approve at the gate", () => {
    renderCard(0.8);
    expect(screen.getByRole("button", { name: /^Approve/ })).toHaveFocus();
    expect(screen.getByRole("button", { name: /^Reject/ })).not.toHaveFocus();
  });
});
