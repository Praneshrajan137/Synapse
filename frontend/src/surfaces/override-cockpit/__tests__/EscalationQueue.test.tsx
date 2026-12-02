import type { EscalationMessage } from "@domain/escalation";
import type { EscalationEntry } from "@state/escalation.store";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
// i18next global bootstrap (registers the "common" namespace the badges use).
import "@i18n/index";
import { EscalationQueue } from "../EscalationQueue";

// ADR-065 3.1 and 3.5: a pending escalation means a person is needed. Its mark
// is attention (never fault), it pulses a bounded three times on arrival
// (`animate-attention`), and nothing in the queue loops. A case already acted
// on needs no one, so it carries no mark at all.

const PENDING_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
const ACTED_ID = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

/** The looping utilities the stage-2 contract retired. */
const LOOPING = /animate-(urgent-pulse|pulse|breathe|demo-pulse|shimmer)\b/;

function entry(id: string, status: EscalationEntry["status"]): EscalationEntry {
  const message = {
    type: "escalation",
    decision_id: id,
    tier: "tier_3",
    confidence: 0.62,
    proposals: [],
    violations: [],
  } as unknown as EscalationMessage;
  return { id, received_at: 0, message, status };
}

function rowFor(id: string): HTMLElement {
  const queue = screen.getByLabelText("Escalation queue");
  const row = within(queue)
    .getAllByRole("button")
    .find((button) => button.textContent?.includes(id.slice(0, 8)));
  if (row === undefined) throw new Error(`no queue row for ${id}`);
  return row;
}

describe("EscalationQueue — a pending case asks for a person, briefly", () => {
  it("marks a pending case with a bounded attention pulse, never fault", () => {
    render(
      <EscalationQueue
        entries={[entry(PENDING_ID, "pending")]}
        activeId={null}
        onSelect={() => {}}
      />,
    );
    const dot = rowFor(PENDING_ID).querySelector(".animate-attention");
    expect(dot).not.toBeNull();
    expect(dot?.className).toMatch(/\bbg-attention\b/);
    expect(dot?.className).not.toMatch(/fault|danger/);
  });

  it("gives an acted case no pending mark", () => {
    render(
      <EscalationQueue entries={[entry(ACTED_ID, "acted")]} activeId={null} onSelect={() => {}} />,
    );
    expect(rowFor(ACTED_ID).querySelector(".animate-attention")).toBeNull();
  });

  it("runs no looping animation anywhere in the queue", () => {
    render(
      <EscalationQueue
        entries={[entry(PENDING_ID, "pending"), entry(ACTED_ID, "acted")]}
        activeId={PENDING_ID}
        onSelect={() => {}}
      />,
    );
    expect(screen.getByLabelText("Escalation queue").outerHTML).not.toMatch(LOOPING);
  });

  it("marks the selected case as a selection, on the interactive role", () => {
    render(
      <EscalationQueue
        entries={[entry(PENDING_ID, "pending")]}
        activeId={PENDING_ID}
        onSelect={() => {}}
      />,
    );
    const row = rowFor(PENDING_ID);
    expect(row.getAttribute("aria-current")).toBe("true");
    expect(row.className).toMatch(/\bbg-interactive-subtle\b/);
  });
});
