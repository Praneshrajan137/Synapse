import { CouncilStrip, processStateFor } from "@ds/compounds/CouncilStrip";
import { SyntheticBadge } from "@ds/compounds/SyntheticBadge";
import { ThemeToggle } from "@ds/compounds/ThemeToggle";
import { THEME_CHOICES, useThemeStore } from "@state/theme.store";
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
// i18next global bootstrap (registers the "common" namespace).
import "@i18n/index";

// ─── Process-state grammar (ADR-044 / INV-CLR-017) ─────────────────────────

describe("processStateFor — honest derivation only", () => {
  it("maps the three derivable states", () => {
    expect(processStateFor({ status: "healthy", active: true })).toBe("acting");
    expect(processStateFor({ status: "healthy", active: false })).toBe("waiting");
    expect(processStateFor({ status: "healthy" })).toBe("waiting");
    expect(processStateFor({ status: "unreachable" })).toBe("interrupted");
  });

  it("never fabricates a process state for health states outside the grammar", () => {
    // thinking/debating need per-agent phase events the backend doesn't
    // push yet — degraded/unknown health must NOT masquerade as cognition.
    expect(processStateFor({ status: "degraded" })).toBeNull();
    expect(processStateFor({ status: "unknown" })).toBeNull();
  });
});

// ─── FE-INV-040: animation is never the sole channel ───────────────────────

describe("FE-INV-040 — reduced-motion fallbacks preserve the information", () => {
  it("CouncilStrip states are distinguishable by STATUS WORD, not animation", () => {
    render(
      <CouncilStrip
        states={{
          demand_prophet: { status: "healthy", active: true },
          routing_navigator: { status: "healthy", active: false },
          inventory_sentinel: { status: "unreachable" },
          freshness_guardian: { status: "degraded" },
        }}
      />,
    );
    // With every animation frozen (prefers-reduced-motion zeroes the motion
    // vars), the text still carries each state.
    expect(screen.getByLabelText(/Demand Prophet.*active in a live decision/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Routing Navigator: live/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Inventory Sentinel: offline/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Freshness Guardian: degraded/i)).toBeInTheDocument();
  });

  it("CouncilStrip exposes the process state as a data attribute (grammar hook)", () => {
    render(
      <CouncilStrip
        states={{
          demand_prophet: { status: "healthy", active: true },
          inventory_sentinel: { status: "unreachable" },
        }}
      />,
    );
    const acting = screen.getByLabelText(/Demand Prophet/i);
    const interrupted = screen.getByLabelText(/Inventory Sentinel/i);
    expect(acting.getAttribute("data-process-state")).toBe("acting");
    expect(interrupted.getAttribute("data-process-state")).toBe("interrupted");
  });

  it("SyntheticBadge stays legible with the pulse frozen (dashed ring + label)", () => {
    render(<SyntheticBadge />);
    const badge = screen.getByRole("img");
    // The animated class is decoration; the dashed border + the text label
    // carry the state when animation-duration is zeroed.
    expect(badge.className).toMatch(/border-dashed/);
    expect(badge).toHaveTextContent(/demo/i);
  });
});

// ─── ThemeToggle ────────────────────────────────────────────────────────────

// ADR-065 3.2: the theme menu offers the five choices of THEME_CHOICES by label.
describe("ThemeToggle", () => {
  beforeEach(() => {
    useThemeStore.setState({ theme: "dark" });
    document.documentElement.removeAttribute("data-theme");
  });

  it("offers the five theme choices by their labels, with the current one selected", () => {
    render(<ThemeToggle />);
    const menu = screen.getByRole("combobox", { name: "Theme" });
    expect(screen.getAllByRole("option").map((option) => option.textContent)).toEqual(
      THEME_CHOICES.map((choice) => choice.label),
    );
    expect(menu).toHaveValue("dark");
  });

  it("choosing a theme stores the choice and sets <html data-theme> at once", () => {
    render(<ThemeToggle />);
    fireEvent.change(screen.getByRole("combobox", { name: "Theme" }), {
      target: { value: "light-hc" },
    });
    expect(useThemeStore.getState().theme).toBe("light-hc");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light-hc");
  });

  it("'Match system' stores system and applies the theme the OS preference resolves to", () => {
    render(<ThemeToggle />);
    fireEvent.change(screen.getByRole("combobox", { name: "Theme" }), {
      target: { value: "system" },
    });
    expect(useThemeStore.getState().theme).toBe("system");
    // The test environment's matchMedia states no preference, which resolves to light.
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  });

  it("no longer offers the retired hc id", () => {
    render(<ThemeToggle />);
    const values = screen.getAllByRole("option").map((option) => option.getAttribute("value"));
    expect(values).not.toContain("hc");
    expect(values).toContain("dark-hc");
  });
});
