// Feature: atlas-console-elevation, Property 27: Motion is never the sole information channel
//
// Property 27 (Validates: Requirements 6.2, 6.3), under ADR-065's motion grammar (3.5):
// motion says what changed or what needs a person, and then stops. Nothing loops.
//
// The four states Req 6.3 names, and what carries each:
//   - an agent acting in a live decision -> CouncilStrip: no motion at all. The status
//     word and `data-process-state` say it.
//   - demo traffic -> SyntheticBadge: no motion at all. The dashed outline and the text
//     say it.
//   - a pending review -> EscalationQueue: the bounded attention pulse (three beats).
//     The pending sort order and the queue count say it.
//   - a decision arriving -> DecisionFirehoseTail: one entrance. The persistent row says
//     it.
//
// The property samples the four states with varied backing data and asserts that a
// static channel carries each one. It also asserts that the only animation utilities
// present are the two the grammar keeps, so a looping pulse cannot come back unseen.

import { DecisionEnvelopeSchema, type LiveDecision } from "@domain/decision-envelope";
import type { EscalationMessage } from "@domain/escalation";
import { CouncilStrip } from "@ds/compounds/CouncilStrip";
import { SyntheticBadge } from "@ds/compounds/SyntheticBadge";
import { AGENT_LABEL, AGENT_NAMES, type AgentName } from "@lib/agent-identity";
import type { EscalationEntry } from "@state/escalation.store";
import { useFirehoseStore } from "@state/firehose.store";
import { cleanup, render, screen, within } from "@testing-library/react";
import fc from "fast-check";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, describe, expect, it } from "vitest";
import { DecisionFirehoseTail } from "../../../surfaces/mission-control/DecisionFirehoseTail";
import { EscalationQueue } from "../../../surfaces/override-cockpit/EscalationQueue";
// i18next global bootstrap (registers the "common" namespace used by badges).
import "@i18n/index";

type AnimatedState = "acting-pulse" | "synthetic-pulse" | "escalation-beacon" | "decision-arrival";

/** The motion each state may carry; `null` means none at all (ADR-065 3.5). */
const ANIMATION_CLASS: Record<AnimatedState, string | null> = {
  "acting-pulse": null,
  "synthetic-pulse": null,
  "escalation-beacon": "animate-attention",
  "decision-arrival": "animate-enter",
};

/** Every animation utility left in the grammar; anything else is a retired loop. */
const ALLOWED_ANIMATIONS = new Set(["animate-enter", "animate-attention"]);

function animationClassesIn(root: Element): string[] {
  const found: string[] = [];
  for (const el of [root, ...Array.from(root.querySelectorAll("*"))]) {
    for (const cls of (el.getAttribute("class") ?? "").split(/\s+/)) {
      if (cls.startsWith("animate-")) found.push(cls);
    }
  }
  return found;
}

function expectOnlyBoundedMotion(root: Element, expected: string | null): void {
  const classes = animationClassesIn(root);
  for (const cls of classes) expect(ALLOWED_ANIMATIONS.has(cls), cls).toBe(true);
  if (expected === null) expect(classes).toEqual([]);
  else expect(classes).toContain(expected);
}

const DECISION_ID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";

function makeEscalationMessage(confidence: number): EscalationMessage {
  return {
    type: "escalation",
    decision_id: DECISION_ID,
    tier: "tier_3",
    confidence,
    proposals: [],
    recommended_action: {},
    violations: [],
    reason: "escalated",
  };
}

function makeLiveDecision(confidence: number): LiveDecision {
  const parsed = DecisionEnvelopeSchema.parse({
    decision_id: DECISION_ID,
    tier: "tier_2",
    confidence,
  });
  return { ...parsed, timestamp: new Date(0).toISOString() };
}

// Force the reduced-motion posture jsdom cannot express with CSS: the static channel
// must carry every state with motion removed.
beforeAll(() => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    value: (query: string) => ({
      matches: query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: () => {},
      removeEventListener: () => {},
      addListener: () => {},
      removeListener: () => {},
      dispatchEvent: () => false,
    }),
  });
});

afterEach(() => {
  cleanup();
  useFirehoseStore.getState().flushAll();
});

function renderAnimatedState(state: AnimatedState, agent: AgentName, confidence: number): void {
  switch (state) {
    case "acting-pulse": {
      // An agent contributing to a live decision: the status word and the
      // `data-process-state` attribute carry "acting", and nothing moves.
      const { container } = render(
        <CouncilStrip states={{ [agent]: { status: "healthy", active: true } }} />,
      );
      const cell = screen.getByLabelText(new RegExp(AGENT_LABEL[agent], "i"));
      expectOnlyBoundedMotion(container, ANIMATION_CLASS[state]);
      expect(cell.getAttribute("data-process-state")).toBe("acting");
      expect(cell.getAttribute("aria-label")).toMatch(/active in a live decision/i);
      expect(cell).toHaveTextContent(/live/i);
      return;
    }
    case "synthetic-pulse": {
      const { container } = render(<SyntheticBadge />);
      const badge = screen.getByRole("img");
      expectOnlyBoundedMotion(container, ANIMATION_CLASS[state]);
      // Static channels: the dashed outline and the text label carry "demo traffic".
      expect(badge.className).toMatch(/border-dashed/);
      expect(badge.textContent?.trim().length ?? 0).toBeGreaterThan(0);
      return;
    }
    case "escalation-beacon": {
      const entry: EscalationEntry = {
        id: DECISION_ID,
        received_at: 0,
        message: makeEscalationMessage(confidence),
        status: "pending",
      };
      render(<EscalationQueue entries={[entry]} activeId={null} onSelect={() => {}} />);
      const queue = screen.getByLabelText("Escalation queue");
      // Motion channel: the bounded attention pulse on the pending case...
      expectOnlyBoundedMotion(queue, ANIMATION_CLASS[state]);
      // ...which is aria-hidden, so the state must survive in the header count and the
      // pending sort order, both static.
      const header = within(queue).getByText(/pending/i);
      expect(header).toHaveTextContent(/1 pending/i);
      return;
    }
    case "decision-arrival": {
      // Seed the firehose ring buffer so the tail renders one arriving row.
      useFirehoseStore.setState({
        decisions: { cap: 200, items: [makeLiveDecision(confidence)] },
      });
      render(
        <MemoryRouter>
          <DecisionFirehoseTail />
        </MemoryRouter>,
      );
      const row = screen.getByRole("listitem");
      // Motion channel: one entrance on the row...
      expectOnlyBoundedMotion(row, ANIMATION_CLASS[state]);
      // ...and the row persists, with its id, tier and confidence, once it settles.
      const link = within(row).getByRole("link");
      expect(link.getAttribute("aria-label")).toMatch(/decision/i);
      expect(link.textContent?.trim().length ?? 0).toBeGreaterThan(0);
      return;
    }
  }
}

describe("Motion System - Property 27: motion is never the sole information channel", () => {
  const stateArb: fc.Arbitrary<AnimatedState> = fc.constantFrom(
    "acting-pulse",
    "synthetic-pulse",
    "escalation-beacon",
    "decision-arrival",
  );
  const agentArb: fc.Arbitrary<AgentName> = fc.constantFrom(...AGENT_NAMES);
  const confidenceArb: fc.Arbitrary<number> = fc.integer({ min: 0, max: 100 }).map((n) => n / 100);

  it("every state keeps a static representation, and only bounded motion remains", () => {
    fc.assert(
      fc.property(stateArb, agentArb, confidenceArb, (state, agent, confidence) => {
        renderAnimatedState(state, agent, confidence);
        cleanup();
        useFirehoseStore.getState().flushAll();
      }),
      { numRuns: 200 },
    );
  });
});
