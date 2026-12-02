import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import {
  DEFAULT_THEME_CHOICE,
  THEME_CHOICES,
  THEME_IDS,
  THEME_STORE_KEY,
  THEME_STORE_VERSION,
  type ThemeChoice,
  applyTheme,
  isThemeChoice,
  migrateThemeChoice,
  resolveTheme,
  subscribeToSystemTheme,
  themeScheme,
  useAppliedTheme,
  useThemeStore,
} from "../theme.store";

// ADR-065 3.2 and section 2.0 of the perceptual-language tasks: five choices,
// four themes, `system` by default, and a stored `hc` from store version 0 read
// as `dark-hc`. jsdom has no matchMedia of its own, so each test installs one.

const INDEX_HTML = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "..", "index.html");

interface SystemPrefs {
  readonly dark: boolean;
  readonly moreContrast: boolean;
}

const NO_PREFERENCE: SystemPrefs = { dark: false, moreContrast: false };

const EVERY_PREFS: ReadonlyArray<SystemPrefs> = [
  NO_PREFERENCE,
  { dark: true, moreContrast: false },
  { dark: false, moreContrast: true },
  { dark: true, moreContrast: true },
];

function matchesQuery(query: string, prefs: SystemPrefs): boolean {
  if (query.includes("prefers-color-scheme: dark")) return prefs.dark;
  if (query.includes("prefers-contrast: more")) return prefs.moreContrast;
  return false;
}

class FakeMediaQueryList extends EventTarget {
  matches: boolean;
  readonly media: string;
  onchange: MediaQueryList["onchange"] = null;

  constructor(media: string, matches: boolean) {
    super();
    this.media = media;
    this.matches = matches;
  }

  addListener(_callback: MediaQueryList["onchange"]): void {}

  removeListener(_callback: MediaQueryList["onchange"]): void {}
}

const originalMatchMedia = window.matchMedia;
let mediaLists = new Map<string, FakeMediaQueryList>();

/** Replaces window.matchMedia with lists that answer as `prefs` says. */
function installSystemPrefs(prefs: SystemPrefs): void {
  mediaLists = new Map();
  const matchMedia = (query: string): FakeMediaQueryList => {
    const known = mediaLists.get(query);
    if (known) return known;
    const list = new FakeMediaQueryList(query, matchesQuery(query, prefs));
    mediaLists.set(query, list);
    return list;
  };
  window.matchMedia = matchMedia as typeof window.matchMedia;
}

/** Changes the OS preference: every list whose answer changes fires "change". */
function changeSystemPrefs(prefs: SystemPrefs): void {
  for (const list of mediaLists.values()) {
    const matches = matchesQuery(list.media, prefs);
    if (matches === list.matches) continue;
    list.matches = matches;
    list.dispatchEvent(new Event("change"));
  }
}

/** Puts `raw` in the store's localStorage slot (or empties it) and rehydrates the store. */
async function rehydrateFrom(raw: string | null): Promise<ThemeChoice> {
  useThemeStore.setState({ theme: DEFAULT_THEME_CHOICE });
  if (raw === null) localStorage.removeItem(THEME_STORE_KEY);
  else localStorage.setItem(THEME_STORE_KEY, raw);
  await useThemeStore.persist.rehydrate();
  return useThemeStore.getState().theme;
}

function envelope(theme: unknown, version: number): string {
  return JSON.stringify({ state: { theme }, version });
}

afterEach(() => {
  window.matchMedia = originalMatchMedia;
  document.documentElement.removeAttribute("data-theme");
  useThemeStore.setState({ theme: DEFAULT_THEME_CHOICE });
  localStorage.removeItem(THEME_STORE_KEY);
});

describe("theme choices", () => {
  it("are system and then the four themes, with the labels the contract names", () => {
    expect(THEME_CHOICES.map((choice) => [choice.id, choice.label])).toEqual([
      ["system", "Match system"],
      ["light", "Light"],
      ["dark", "Dark"],
      ["light-hc", "Light, high contrast"],
      ["dark-hc", "Dark, high contrast"],
    ]);
  });

  it("offer every theme id, and nothing else besides system", () => {
    const themes = THEME_CHOICES.map((choice) => choice.id).filter((id) => id !== "system");
    expect(themes).toEqual([...THEME_IDS]);
  });

  it("default to system", () => {
    expect(DEFAULT_THEME_CHOICE).toBe("system");
  });

  it("recognise the five ids only: the retired hc is not a choice", () => {
    for (const choice of THEME_CHOICES) expect(isThemeChoice(choice.id)).toBe(true);
    for (const other of ["hc", "", "Dark", "high-contrast", 3, null, undefined]) {
      expect(isThemeChoice(other), String(other)).toBe(false);
    }
  });
});

describe("resolveTheme", () => {
  it("resolves a chosen theme to itself, whatever the system prefers", () => {
    for (const prefs of EVERY_PREFS) {
      installSystemPrefs(prefs);
      for (const theme of THEME_IDS) expect(resolveTheme(theme)).toBe(theme);
    }
  });

  it("resolves system from prefers-color-scheme and prefers-contrast", () => {
    const resolved = EVERY_PREFS.map((prefs) => {
      installSystemPrefs(prefs);
      return resolveTheme("system");
    });
    expect(resolved).toEqual(["light", "dark", "light-hc", "dark-hc"]);
  });

  it("resolves system to light when the OS states no colour-scheme preference", () => {
    installSystemPrefs(NO_PREFERENCE);
    expect(resolveTheme("system")).toBe("light");
  });
});

describe("applyTheme", () => {
  it("writes the resolved theme to <html data-theme> and returns it", () => {
    installSystemPrefs({ dark: true, moreContrast: false });
    expect(applyTheme("system")).toBe("dark");
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    expect(applyTheme("light-hc")).toBe("light-hc");
    expect(document.documentElement.getAttribute("data-theme")).toBe("light-hc");
  });
});

describe("themeScheme", () => {
  it("gives each theme its light or dark polarity", () => {
    expect(THEME_IDS.map(themeScheme)).toEqual(["light", "dark", "light", "dark"]);
  });
});

describe("subscribeToSystemTheme", () => {
  it("lets a system choice follow the OS until it stops listening", () => {
    installSystemPrefs(NO_PREFERENCE);
    applyTheme("system");
    const stop = subscribeToSystemTheme(() => applyTheme("system"));

    changeSystemPrefs({ dark: true, moreContrast: false });
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    changeSystemPrefs({ dark: true, moreContrast: true });
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark-hc");

    stop();
    changeSystemPrefs(NO_PREFERENCE);
    expect(document.documentElement.getAttribute("data-theme")).toBe("dark-hc");
  });
});

// AppProviders mounts this hook once; it is what keeps the page on the choice.
describe("useAppliedTheme", () => {
  it("applies the choice, follows the OS only while the choice is system, and returns the theme", () => {
    installSystemPrefs(NO_PREFERENCE);
    const { result, unmount } = renderHook(() => useAppliedTheme());
    const applied = (): string | null => document.documentElement.getAttribute("data-theme");
    expect(result.current).toBe("light");
    expect(applied()).toBe("light");

    act(() => changeSystemPrefs({ dark: true, moreContrast: false }));
    expect(result.current).toBe("dark");
    expect(applied()).toBe("dark");

    act(() => useThemeStore.getState().setTheme("light-hc"));
    expect(result.current).toBe("light-hc");
    expect(applied()).toBe("light-hc");

    // A chosen theme no longer follows the OS.
    act(() => changeSystemPrefs({ dark: false, moreContrast: false }));
    expect(result.current).toBe("light-hc");
    expect(applied()).toBe("light-hc");
    unmount();
  });
});

describe("the persisted choice", () => {
  it("is written at the current store version, which is past the unversioned store", () => {
    useThemeStore.getState().setTheme("light-hc");
    const stored = JSON.parse(localStorage.getItem(THEME_STORE_KEY) ?? "null");
    expect(stored).toEqual({ state: { theme: "light-hc" }, version: THEME_STORE_VERSION });
    expect(THEME_STORE_VERSION).toBeGreaterThan(0);
  });

  it("migrates a version-0 value: hc becomes dark-hc, and light and dark are kept", async () => {
    expect(await rehydrateFrom(envelope("hc", 0))).toBe("dark-hc");
    expect(await rehydrateFrom(envelope("dark", 0))).toBe("dark");
    expect(await rehydrateFrom(envelope("light", 0))).toBe("light");
  });

  it("keeps every current-version choice", async () => {
    for (const choice of THEME_CHOICES) {
      expect(await rehydrateFrom(envelope(choice.id, THEME_STORE_VERSION))).toBe(choice.id);
    }
  });

  it("falls back to system for a value it does not recognise, at any version", async () => {
    for (const version of [0, THEME_STORE_VERSION]) {
      for (const theme of ["sepia", 7, null]) {
        expect(await rehydrateFrom(envelope(theme, version)), String(theme)).toBe("system");
      }
    }
  });

  it("is read through migrateThemeChoice", () => {
    expect(migrateThemeChoice("hc")).toBe("dark-hc");
    expect(migrateThemeChoice("light-hc")).toBe("light-hc");
    expect(migrateThemeChoice("sepia")).toBe(DEFAULT_THEME_CHOICE);
    expect(migrateThemeChoice(undefined)).toBe(DEFAULT_THEME_CHOICE);
  });
});

// index.html repeats the resolution in an inline script so the first paint carries
// the theme. This runs that script, with stand-ins for localStorage, matchMedia and
// <html>, against the real store, so the two cannot drift.
describe("the no-flash script in index.html", () => {
  function inlineScript(): string {
    const match = /<script>([\s\S]*?)<\/script>/.exec(readFileSync(INDEX_HTML, "utf8"));
    return match?.[1] ?? "";
  }

  function runScript(source: string, raw: string | null, prefs: SystemPrefs): string | undefined {
    const attributes = new Map<string, string>();
    const storage = { getItem: (key: string) => (key === THEME_STORE_KEY ? raw : null) };
    const page = { matchMedia: (query: string) => ({ matches: matchesQuery(query, prefs) }) };
    const html = {
      documentElement: {
        setAttribute: (name: string, value: string) => attributes.set(name, value),
      },
    };
    new Function("localStorage", "window", "document", source)(storage, page, html);
    return attributes.get("data-theme");
  }

  it("is present in index.html and sets data-theme", () => {
    expect(inlineScript()).toContain("data-theme");
  });

  it("sets the theme the store resolves, for every stored value and system preference", async () => {
    const source = inlineScript();
    const stored: ReadonlyArray<string | null> = [
      null,
      envelope("hc", 0),
      envelope("dark", 0),
      envelope("light", 0),
      ...THEME_CHOICES.map((choice) => envelope(choice.id, THEME_STORE_VERSION)),
      envelope("sepia", THEME_STORE_VERSION),
      JSON.stringify({ state: {}, version: THEME_STORE_VERSION }),
      "{",
    ];
    for (const prefs of EVERY_PREFS) {
      installSystemPrefs(prefs);
      for (const raw of stored) {
        const expected = resolveTheme(await rehydrateFrom(raw));
        expect(runScript(source, raw, prefs), `${raw} ${JSON.stringify(prefs)}`).toBe(expected);
      }
    }
  });
});
