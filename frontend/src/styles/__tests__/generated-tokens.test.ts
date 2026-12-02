import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { AGENT_STATE_FACTOR } from "@lib/chromatics";
import { COLOR_ROLES } from "@lib/css-tokens";
import { THEME_IDS } from "@state/theme.store";
import { describe, expect, it } from "vitest";

// The console binds to the generated token file and to nothing else (ADR-065 3.2).
// The colour build writes `tokens.generated.css` and CI fails on a hand edit of it;
// this test pins the other side of the seam: every role the code reads, every
// variable the Tailwind config and global.css use, and every factor the colour
// helpers copy is declared there, in each of the four theme blocks where it varies.

const STYLES = join(dirname(fileURLToPath(import.meta.url)), "..");
const GENERATED = join(STYLES, "tokens.generated.css");
const GLOBAL_CSS = join(STYLES, "global.css");
const TAILWIND_CONFIG = join(STYLES, "..", "..", "tailwind.config.ts");

const CHANNELS = /^\d{1,3}(?:\.\d+)?\s+\d{1,3}(?:\.\d+)?\s+\d{1,3}(?:\.\d+)?$/;

interface Declaration {
  readonly selector: string;
  readonly name: string;
  readonly value: string;
}

function generatedCss(): string {
  if (!existsSync(GENERATED)) {
    throw new Error(
      `${GENERATED} is absent: the colour build writes it (ADR-065 task 2.2), and the console binds to it`,
    );
  }
  return readFileSync(GENERATED, "utf8");
}

/** Every custom-property declaration, with the selector of the rule that holds it. */
function declarations(css: string): Declaration[] {
  const found: Declaration[] = [];
  const code = css.replace(/\/\*[\s\S]*?\*\//g, "");
  for (const rule of code.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const selector = (rule[1] ?? "").trim();
    for (const part of (rule[2] ?? "").split(";")) {
      const colon = part.indexOf(":");
      const name = part.slice(0, colon).trim();
      if (colon < 0 || !name.startsWith("--")) continue;
      found.push({ selector, name, value: part.slice(colon + 1).trim() });
    }
  }
  return found;
}

function themeSelector(theme: string): RegExp {
  return new RegExp(`\\[data-theme=["']?${theme}["']?\\]`);
}

describe("the generated token file", () => {
  it("declares every colour role in each theme block, as sRGB channels", () => {
    const declared = declarations(generatedCss());
    const missing: string[] = [];
    for (const theme of THEME_IDS) {
      const inTheme = themeSelector(theme);
      for (const role of COLOR_ROLES) {
        const variable = `--color-${role}`;
        const inBlock = declared.filter((d) => d.name === variable && inTheme.test(d.selector));
        if (!inBlock.some((d) => CHANNELS.test(d.value))) missing.push(`${theme} ${variable}`);
      }
    }
    expect(missing).toEqual([]);
  });

  it("declares every variable the Tailwind config and global.css use", () => {
    const declared = new Set(declarations(generatedCss()).map((d) => d.name));
    const used = new Set<string>();
    for (const file of [TAILWIND_CONFIG, GLOBAL_CSS]) {
      for (const match of readFileSync(file, "utf8").matchAll(/var\((--[a-z0-9-]+)/g)) {
        if (match[1]) used.add(match[1]);
      }
    }
    expect(used.size).toBeGreaterThan(0);
    expect([...used].filter((name) => !declared.has(name)).sort()).toEqual([]);
  });

  it("declares the agent-state factors the colour helpers mix with", () => {
    const declared = declarations(generatedCss());
    for (const [state, factor] of Object.entries(AGENT_STATE_FACTOR)) {
      const values = declared
        .filter((d) => d.name === `--factor-agentstate-${state}`)
        .map((d) => Number(d.value));
      expect(values.length, state).toBeGreaterThan(0);
      for (const value of values) expect(value, state).toBe(factor);
    }
  });

  it("styles the four theme ids and no other", () => {
    const known = new Set<string>(THEME_IDS);
    const pattern = /\[data-theme=["']?([\w-]+)["']?\]/g;
    const ids = [...generatedCss().matchAll(pattern)].map((match) => match[1] ?? "");
    expect(ids.length).toBeGreaterThan(0);
    expect(ids.filter((id) => !known.has(id))).toEqual([]);
  });
});
