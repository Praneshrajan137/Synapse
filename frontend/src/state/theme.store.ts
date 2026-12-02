import { useEffect, useState } from "react";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";

// The theme choice and its resolution (ADR-065 3.2; the ids and labels are
// .kiro/specs/perceptual-language/tasks.md section 2.0).
//
// A reader chooses one of five options. `system` follows the OS through
// `prefers-color-scheme` and `prefers-contrast`, and is the default. Every choice
// resolves to one of four theme ids, which `applyTheme` writes to
// `<html data-theme>`; the generated tokens declare one block per id. When the OS
// states no colour-scheme preference the theme is light.
//
// The inline script in index.html repeats `resolveTheme` and the `hc` migration so
// the first paint already carries the theme; theme.store.test.ts runs that script
// against this module.

/** The four resolved themes, as `<html data-theme>` carries them. */
export const THEME_IDS = ["light", "dark", "light-hc", "dark-hc"] as const;
export type ThemeId = (typeof THEME_IDS)[number];

/** What a reader can choose: a theme, or `system`. */
export type ThemeChoice = "system" | ThemeId;

export const DEFAULT_THEME_CHOICE: ThemeChoice = "system";

/** The theme menu, in order, with the labels the reader sees. */
export const THEME_CHOICES = [
  { id: "system", label: "Match system" },
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
  { id: "light-hc", label: "Light, high contrast" },
  { id: "dark-hc", label: "Dark, high contrast" },
] as const satisfies ReadonlyArray<{ readonly id: ThemeChoice; readonly label: string }>;

/** The persisted store: its localStorage key and the version its `migrate` upgrades to. */
export const THEME_STORE_KEY = "synapse.theme";
export const THEME_STORE_VERSION = 1;

const PREFERS_DARK = "(prefers-color-scheme: dark)";
const PREFERS_MORE_CONTRAST = "(prefers-contrast: more)";

export function isThemeChoice(value: unknown): value is ThemeChoice {
  return typeof value === "string" && THEME_CHOICES.some((choice) => choice.id === value);
}

/**
 * Reads a persisted value as a choice. The retired `hc` id (store version 0) becomes
 * `dark-hc`, the theme it named; anything unrecognised becomes the default.
 */
export function migrateThemeChoice(value: unknown): ThemeChoice {
  if (value === "hc") return "dark-hc";
  return isThemeChoice(value) ? value : DEFAULT_THEME_CHOICE;
}

function prefers(query: string): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia(query).matches
  );
}

/**
 * The theme a choice resolves to. `system` reads `prefers-color-scheme` and
 * `prefers-contrast` now; no stated colour-scheme preference means light.
 */
export function resolveTheme(choice: ThemeChoice): ThemeId {
  if (choice !== "system") return choice;
  const dark = prefers(PREFERS_DARK);
  if (prefers(PREFERS_MORE_CONTRAST)) return dark ? "dark-hc" : "light-hc";
  return dark ? "dark" : "light";
}

/** Writes the resolved theme to `<html data-theme>` and returns it. */
export function applyTheme(choice: ThemeChoice): ThemeId {
  const theme = resolveTheme(choice);
  if (typeof document !== "undefined") {
    document.documentElement.setAttribute("data-theme", theme);
  }
  return theme;
}

/** The light or dark polarity of a theme, for components that take only those two. */
export function themeScheme(theme: ThemeId): "light" | "dark" {
  return theme === "dark" || theme === "dark-hc" ? "dark" : "light";
}

/**
 * Calls `onChange` whenever the OS colour-scheme or contrast preference changes,
 * which is when a `system` choice may resolve differently. Returns the function
 * that stops listening.
 */
export function subscribeToSystemTheme(onChange: () => void): () => void {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return () => undefined;
  }
  const lists = [window.matchMedia(PREFERS_DARK), window.matchMedia(PREFERS_MORE_CONTRAST)];
  for (const list of lists) list.addEventListener("change", onChange);
  return () => {
    for (const list of lists) list.removeEventListener("change", onChange);
  };
}

interface ThemeState {
  readonly theme: ThemeChoice;
  setTheme(theme: ThemeChoice): void;
}

interface PersistedTheme {
  readonly theme: ThemeChoice;
}

function persistedChoice(persisted: unknown): ThemeChoice | null {
  if (typeof persisted !== "object" || persisted === null || !("theme" in persisted)) {
    return null;
  }
  return migrateThemeChoice(persisted.theme);
}

export const useThemeStore = create<ThemeState>()(
  persist<ThemeState, [], [], PersistedTheme>(
    (set) => ({
      theme: DEFAULT_THEME_CHOICE,
      setTheme(theme) {
        set({ theme });
      },
    }),
    {
      name: THEME_STORE_KEY,
      version: THEME_STORE_VERSION,
      storage: createJSONStorage(() => localStorage),
      partialize: (state) => ({ theme: state.theme }),
      // Version 0 stored `dark`, `light` or `hc`.
      migrate: (persisted) => ({ theme: persistedChoice(persisted) ?? DEFAULT_THEME_CHOICE }),
      // A stored value of any version is read through the same check, so a hand-edited
      // or corrupt entry falls back to the default instead of reaching `data-theme`.
      merge: (persisted, current) => ({
        ...current,
        theme: persistedChoice(persisted) ?? current.theme,
      }),
    },
  ),
);

/**
 * Keeps `<html data-theme>` on the resolved theme while mounted: whenever the choice
 * changes and, while the choice is `system`, whenever the OS colour-scheme or
 * contrast preference changes. Returns the resolved theme for the parts of the page
 * that cannot read CSS, such as the toaster. `AppProviders` mounts it once.
 */
export function useAppliedTheme(): ThemeId {
  const choice = useThemeStore((s) => s.theme);
  const [resolved, setResolved] = useState<ThemeId>(() => resolveTheme(choice));
  useEffect(() => {
    setResolved(applyTheme(choice));
    if (choice !== "system") return undefined;
    return subscribeToSystemTheme(() => setResolved(applyTheme("system")));
  }, [choice]);
  return resolved;
}
