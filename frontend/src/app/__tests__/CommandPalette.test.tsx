import { CommandPalette } from "@app/CommandPalette";
import { THEME_CHOICES, useThemeStore } from "@state/theme.store";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
// i18next global bootstrap (registers the "common" namespace) — palette copy
// resolves through the `en` catalog (Req 8.1).
import "@i18n/index";

function renderPalette() {
  return render(
    <MemoryRouter>
      <CommandPalette />
    </MemoryRouter>,
  );
}

describe("CommandPalette", () => {
  it("is closed until ⌘K is pressed", async () => {
    const user = userEvent.setup();
    renderPalette();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    await user.keyboard("{Meta>}k{/Meta}");
    expect(await screen.findByRole("combobox")).toBeInTheDocument();
  });

  it("opens with Ctrl+K too (non-mac)", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    expect(await screen.findByRole("combobox")).toBeInTheDocument();
  });

  it("fuzzy-filters the command list as you type", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    const input = await screen.findByRole("combobox");
    await user.type(input, "twin");
    const options = screen.getAllByRole("option");
    expect(options[0]).toHaveTextContent("Twin Lab");
  });

  it("shows an empty message when nothing matches", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    await user.type(await screen.findByRole("combobox"), "zzzzz");
    expect(screen.getByText(/No matching commands/)).toBeInTheDocument();
  });

  it("marks the first option active by default (aria-selected)", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    await screen.findByRole("combobox");
    const first = screen.getAllByRole("option")[0];
    expect(first?.getAttribute("aria-selected")).toBe("true");
  });

  it("exposes a Go-to command for every primary Surface (incl. Operations)", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    const input = await screen.findByRole("combobox");
    // Operations (Standing Watch) is a primary Surface — reachable by keyboard.
    await user.type(input, "operations");
    const options = screen.getAllByRole("option");
    expect(options[0]).toHaveTextContent("Operations");
  });

  // ADR-065 3.2: the palette offers exactly the theme choices the theme store
  // declares (THEME_CHOICES), and the retired `hc` id is gone.
  it("offers one theme command per theme choice, each under the choice's own id", async () => {
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    await screen.findByRole("combobox");

    const themeOptions = screen
      .getAllByRole("option")
      .filter((option) => option.id.startsWith("cmd-theme-"));
    expect(themeOptions.map((option) => option.id)).toEqual(
      THEME_CHOICES.map((choice) => `cmd-theme-${choice.id}`),
    );
    for (const [i, choice] of THEME_CHOICES.entries()) {
      expect(themeOptions[i]).toHaveTextContent(choice.label);
    }
    expect(document.getElementById("cmd-theme-hc")).toBeNull();
  });

  it("running a theme command persists that choice", async () => {
    const before = useThemeStore.getState().theme;
    const user = userEvent.setup();
    renderPalette();
    await user.keyboard("{Control>}k{/Control}");
    await screen.findByRole("combobox");
    try {
      const option = document.getElementById("cmd-theme-dark-hc");
      expect(option).not.toBeNull();
      await user.click(option as HTMLElement);
      expect(useThemeStore.getState().theme).toBe("dark-hc");
      // The command closes the palette once it has run.
      expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    } finally {
      useThemeStore.getState().setTheme(before);
    }
  });
});
