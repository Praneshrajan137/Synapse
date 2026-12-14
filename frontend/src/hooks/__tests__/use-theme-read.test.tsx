import { readThemeAttribute, useThemeRead } from "@hooks/use-theme-read";
import { render, screen, waitFor } from "@testing-library/react";
import { Component, type ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";

// Canvas renderers hold colours they read from the roles, so after a theme change
// they must read again or keep drawing the old theme. jsdom implements
// MutationObserver, which is how the hook hears `<html data-theme>` change.

const root = document.documentElement;

afterEach(() => {
  root.removeAttribute("data-theme");
});

function Probe({ read }: { readonly read: () => string }) {
  return <output>{useThemeRead(read)}</output>;
}

interface BoundaryState {
  readonly error: Error | null;
}

class Boundary extends Component<{ readonly children: ReactNode }, BoundaryState> {
  override state: BoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { error };
  }

  override render(): ReactNode {
    return this.state.error ? <p>failed: {this.state.error.message}</p> : this.props.children;
  }
}

describe("useThemeRead", () => {
  it("reads when mounted, and reads again after the theme changes", async () => {
    root.setAttribute("data-theme", "light");
    const read = (): string => `colours of ${readThemeAttribute() ?? "no theme"}`;
    render(<Probe read={read} />);
    expect(screen.getByRole("status")).toHaveTextContent("colours of light");

    root.setAttribute("data-theme", "dark-hc");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("colours of dark-hc"));
  });

  it("sends a read that fails after a theme change to the error boundary, never keeping the old colours", async () => {
    root.setAttribute("data-theme", "light");
    const read = (): string => {
      if (readThemeAttribute() === "dark") throw new Error("the dark roles are not loaded");
      return "light colours";
    };
    render(
      <Boundary>
        <Probe read={read} />
      </Boundary>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("light colours");

    root.setAttribute("data-theme", "dark");
    await waitFor(() =>
      expect(screen.getByText("failed: the dark roles are not loaded")).toBeInTheDocument(),
    );
    expect(screen.queryByText("light colours")).not.toBeInTheDocument();
  });
});

describe("readThemeAttribute", () => {
  it("names the theme on <html>, and null before one is applied", () => {
    expect(readThemeAttribute()).toBeNull();
    root.setAttribute("data-theme", "light-hc");
    expect(readThemeAttribute()).toBe("light-hc");
  });
});
