import { Pulse } from "@ds/compounds/Pulse";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

describe("Pulse holds still (ADR-065 3.5)", () => {
  it("carries no animation: nothing in the dial loops or breathes", () => {
    const { container } = render(
      <Pulse rate={60} confidence={0.88} tierMix={{ tier_1: 3, tier_4: 1 }} />,
    );
    for (const el of Array.from(container.querySelectorAll("*"))) {
      expect(el.getAttribute("class") ?? "", el.tagName).not.toMatch(/\banimate-/);
      expect((el as HTMLElement).style?.animation ?? "", el.tagName).toBe("");
    }
  });

  it("looks the same at idle and under load: the rate is text, not motion", () => {
    const idle = render(<Pulse rate={0} confidence={0.9} />).container.innerHTML;
    const busy = render(<Pulse rate={120} confidence={0.9} />).container.innerHTML;
    // Only the numeral and the label change; the dial's structure is identical.
    expect(idle.replace(/\d+/g, "N")).toBe(busy.replace(/\d+/g, "N"));
  });
});

describe("Pulse confidence colour is a step at the 0.80 gate (ADR-065 3.3)", () => {
  it("is attention below the gate, neutral at or above it, unknown with no signal", () => {
    const role = (confidence: number | null): string | null =>
      render(<Pulse rate={1} confidence={confidence} />)
        .getAllByRole("img")
        .at(-1)
        ?.getAttribute("data-confidence-role") ?? null;
    expect(role(0.5)).toBe("attention");
    expect(role(0.79)).toBe("attention");
    expect(role(0.8)).toBe("neutral");
    expect(role(1)).toBe("neutral");
    expect(role(null)).toBe("unknown");
  });
});

describe("Pulse", () => {
  it("renders the rate and confidence as text, not colour alone (INV-CLR-011)", () => {
    render(<Pulse rate={42} confidence={0.88} />);
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("88%")).toBeInTheDocument();
    expect(screen.getByText("autonomous")).toBeInTheDocument();
  });

  it("classifies the confidence zone against the I-5 gates", () => {
    const { rerender } = render(<Pulse rate={10} confidence={0.65} />);
    expect(screen.getByText("needs review")).toBeInTheDocument();
    rerender(<Pulse rate={10} confidence={0.75} />);
    expect(screen.getByText("on the gate")).toBeInTheDocument();
    rerender(<Pulse rate={10} confidence={0.95} />);
    expect(screen.getByText("autonomous")).toBeInTheDocument();
  });

  it("shows an honest 'no signal' state when confidence is null (P7)", () => {
    render(<Pulse rate={0} confidence={null} />);
    expect(screen.getByText("—")).toBeInTheDocument();
    expect(screen.getByText("no signal")).toBeInTheDocument();
    // Never invents a percentage when there is no data.
    expect(screen.queryByText(/%$/)).not.toBeInTheDocument();
  });

  it("exposes a descriptive role=img label for screen readers", () => {
    render(<Pulse rate={42} confidence={0.88} />);
    const fig = screen.getByRole("img", {
      name: /System pulse: 42 decisions per minute, aggregate confidence 88 percent — autonomous/,
    });
    expect(fig).toBeInTheDocument();
  });

  it("labels the no-signal case honestly for screen readers", () => {
    render(<Pulse rate={5} confidence={null} />);
    expect(screen.getByRole("img", { name: /no confidence signal yet/ })).toBeInTheDocument();
  });

  it("rounds and clamps a noisy rate", () => {
    render(<Pulse rate={41.7} confidence={0.9} />);
    expect(screen.getByText("42")).toBeInTheDocument();
  });

  it("accepts a className override", () => {
    const { container } = render(<Pulse rate={1} confidence={0.9} className="pulse-marker-xyz" />);
    expect(container.firstElementChild?.className).toMatch(/pulse-marker-xyz/);
  });
});
