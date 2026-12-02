import { InitiatorBadge } from "@ds/compounds";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
// Bootstrap i18n with the same resources the app uses so t() resolves copy.
import "@i18n/index";

// ADR-053 — the three-way decision origin. The load-bearing guarantee is that
// an autonomous decision is visually + textually distinct from a demo pulse:
// conflating "the system decided on its own" with "staged traffic" is the exact
// lie the typed initiator replaces. Each variant carries a non-colour signal
// (label + glyph + border) so it survives CVD / grayscale (INV-CLR-011).

describe("InitiatorBadge", () => {
  it("labels an autonomous decision distinctly from a synthetic one", () => {
    const { unmount } = render(<InitiatorBadge initiator="autonomous" />);
    expect(screen.getByText("Autonomous")).toBeInTheDocument();
    unmount();
    render(<InitiatorBadge initiator="synthetic" />);
    expect(screen.getByText("Demo")).toBeInTheDocument();
    // Autonomous label must NOT appear for a synthetic pulse.
    expect(screen.queryByText("Autonomous")).not.toBeInTheDocument();
  });

  it("renders no badge for an operator decision: a human's own order is the unmarked case", () => {
    const { container } = render(<InitiatorBadge initiator="operator" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("carries an aria-label describing the origin (non-colour signal)", () => {
    render(<InitiatorBadge initiator="autonomous" />);
    const badge = screen.getByRole("img");
    expect(badge.getAttribute("aria-label") ?? "").toMatch(/autonomous|no human/i);
  });

  it("draws autonomous as a solid neutral outline: never dashed (generated) and never interactive", () => {
    render(<InitiatorBadge initiator="autonomous" />);
    const badge = screen.getByRole("img");
    expect(badge.className).toMatch(/\bborder-solid\b/);
    expect(badge.className).toMatch(/\bborder-border-strong\b/);
    expect(badge.className).not.toMatch(/border-dashed/);
    expect(badge.className).not.toMatch(/interactive/);
    expect(badge.getAttribute("style") ?? "").toBe("");
  });

  it("draws demo traffic dashed, so the two origins differ in form, not only in colour", () => {
    render(<InitiatorBadge initiator="synthetic" />);
    expect(screen.getByRole("img").className).toMatch(/border-dashed/);
  });
});
