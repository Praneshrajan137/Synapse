import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// ADR-066 3.5 and 3.11 (task 2.6): motion says what changed or what needs a person,
// and then stops. Nothing loops. This walks src the way
// src/theme/__tests__/no-legacy-js.test.ts walks src/theme, and reads every .ts,
// .tsx and .css file and the Tailwind config, comments included. It skips only
// itself, because its own patterns name what they refuse.

const SELF = fileURLToPath(import.meta.url);
const SRC = join(dirname(SELF), "..", "..");
const FRONTEND = join(SRC, "..");
const TAILWIND_CONFIG = join(FRONTEND, "tailwind.config.ts");

/** The looping and decorative animation utilities ADR-066 retired. */
const RETIRED_ANIMATIONS = [
  "pulse",
  "spin",
  "ping",
  "bounce",
  "breathe",
  "demo-pulse",
  "urgent-pulse",
  "shimmer",
  "pulse-confidence",
  "fade-in",
  "arrive",
];

interface Rule {
  readonly name: string;
  readonly pattern: RegExp;
}

/** Each way a loop gets written. */
const LOOPS: ReadonlyArray<Rule> = [
  {
    // Also inside a Tailwind arbitrary value, where `_` stands for a space.
    name: "CSS or Tailwind iteration count without end",
    pattern: /(?<![a-z])infinite(?![a-z])/i,
  },
  {
    name: "framer-motion repeat or Web Animations iterations without end",
    pattern: /\b(?:repeat|iterations)\s*:\s*(?:Infinity|Number\.POSITIVE_INFINITY)\b/,
  },
  {
    name: "SVG animation repeating without end",
    pattern: /\brepeatCount\s*=\s*["']?indefinite/,
  },
  {
    name: "retired looping or decorative animation utility",
    pattern: new RegExp(`\\banimate-(?:${RETIRED_ANIMATIONS.join("|")})\\b`),
  },
];

function collectSources(dir: string): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const abs = join(dir, entry.name);
    if (entry.isDirectory()) {
      found.push(...collectSources(abs));
    } else if (/\.(?:ts|tsx|css)$/.test(entry.name)) {
      found.push(abs);
    }
  }
  return found;
}

/** `file:line: match (rule)` for each rule that matches a line of `text`. */
function loopsIn(text: string, file: string): string[] {
  const findings: string[] = [];
  for (const [index, line] of text.split(/\r?\n/).entries()) {
    for (const rule of LOOPS) {
      const match = rule.pattern.exec(line);
      if (match) findings.push(`${file}:${index + 1}: ${match[0]} (${rule.name})`);
    }
  }
  return findings;
}

const FILES = [...collectSources(SRC).filter((file) => file !== SELF), TAILWIND_CONFIG];

describe("motion grammar: nothing loops", () => {
  it("scans src and the Tailwind config", () => {
    expect(FILES).toContain(TAILWIND_CONFIG);
    expect(FILES).toContain(join(SRC, "styles", "global.css"));
    expect(FILES.some((file) => file.endsWith(".tsx"))).toBe(true);
    expect(FILES.some((file) => file.endsWith(".ts") && file !== TAILWIND_CONFIG)).toBe(true);
  });

  it("finds no endless animation, endless repeat or retired looping utility", () => {
    const findings: string[] = [];
    for (const file of FILES) {
      findings.push(...loopsIn(readFileSync(file, "utf8"), relative(FRONTEND, file)));
    }
    expect(findings).toEqual([]);
  });

  it("can fail: each rule catches a planted loop, and the two allowed animations pass", () => {
    const planted = [
      "animation: spin 1s linear infinite;",
      'className="animate-[spin_1s_linear_infinite]"',
      "transition={{ duration: 2, repeat: Infinity }}",
      "transition={{ repeat: Number.POSITIVE_INFINITY }}",
      "el.animate(frames, { iterations: Infinity })",
      '<animate attributeName="r" repeatCount="indefinite" />',
      'className="h-2 w-2 animate-pulse"',
      'className="motion-safe:animate-breathe"',
    ];
    for (const line of planted) {
      expect(loopsIn(line, "planted"), line).toHaveLength(1);
    }
    expect(loopsIn('className="animate-enter animate-attention"', "planted")).toEqual([]);
  });
});
