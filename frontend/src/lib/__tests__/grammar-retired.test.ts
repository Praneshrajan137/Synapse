import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// ADR-065 stage 2 (task 2.6): no retired token, class or helper remains. Tailwind
// generates nothing for a class it does not know, so a retired class fails silently
// in the browser; this test makes it fail loudly here instead. The replacements are
// the tables of section 2.0 in .kiro/specs/perceptual-language/tasks.md.
//
// It walks src the way src/theme/__tests__/no-legacy-js.test.ts walks src/theme,
// reads every .ts, .tsx, .css and .json file plus the Tailwind config and
// index.html, comments included, and excludes only its own file.

const SELF = fileURLToPath(import.meta.url);
const SRC = join(dirname(SELF), "..", "..");
const FRONTEND = join(SRC, "..");
const TAILWIND_CONFIG = join(FRONTEND, "tailwind.config.ts");
const INDEX_HTML = join(FRONTEND, "index.html");

/** Utility prefixes that take a colour. */
const COLOUR_UTILITY =
  "(?:bg|text|border|ring|fill|stroke|from|to|via|outline|divide|shadow|decoration|caret|placeholder|accent)";

/** Retired colour families: the class table of section 2.0. */
const RETIRED_COLOUR =
  "(?:signal-|confidence-(?:ok|warn|risk)\\b|state-(?:degraded|synthetic)\\b|accent\\b|brand\\b|surface-overlay\\b)";

interface Rule {
  readonly name: string;
  readonly pattern: RegExp;
}

/** A class token: not glued to a longer name before it (variants such as `hover:` are fine). */
function classPattern(body: string): RegExp {
  return new RegExp(`(?<![\\w-])${body}`);
}

const RETIRED: ReadonlyArray<Rule> = [
  { name: "a retired CSS variable", pattern: /--syn-/ },
  { name: "a retired colour class", pattern: classPattern(`${COLOUR_UTILITY}-${RETIRED_COLOUR}`) },
  { name: "the retired 11 px size", pattern: classPattern("text-2xs\\b") },
  { name: "a retired size", pattern: classPattern("text-(?:lg|5xl)\\b") },
  { name: "the retired display size scale", pattern: classPattern("text-display-") },
  // The class only: the @font-face descriptor `font-display: swap` is not it.
  { name: "the retired display face", pattern: classPattern("font-display(?![\\w-]|\\s*:)") },
  {
    name: "a retired weight (400 and 600 only)",
    pattern: classPattern("font-(?:thin|extralight|light|medium|bold|extrabold|black)\\b"),
  },
  { name: "a retired elevation shadow", pattern: classPattern("shadow-e[0-4]\\b") },
  { name: "the retired focus shadow", pattern: classPattern("shadow-focus\\b") },
  {
    name: "an outline removal that hides the one focus style",
    pattern: classPattern("outline-none\\b"),
  },
  { name: "a retired card treatment", pattern: classPattern("syn-(?:card-raised|hero)\\b") },
  { name: "a retired radius", pattern: classPattern("rounded(?:-[trblse]{1,2})?-(?:xs|xl)\\b") },
  {
    name: "a retired duration",
    pattern: classPattern("duration-(?:instant|fast|medium|slow|arrive|urgent)\\b"),
  },
  { name: "a retired easing", pattern: classPattern("ease-(?:emphasized|entrance)\\b") },
  { name: "the retired confidence gradient", pattern: /gradient-confidence/ },
  {
    name: "a removed colour helper",
    pattern: /\b(?:confidenceColor|vsupChromaFactor|degradedStateColor|syntheticStateColor)\b/,
  },
];

function collectSources(dir: string): string[] {
  const found: string[] = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const abs = join(dir, entry.name);
    if (entry.isDirectory()) {
      found.push(...collectSources(abs));
    } else if (/\.(?:ts|tsx|css|json)$/.test(entry.name)) {
      found.push(abs);
    }
  }
  return found;
}

/** `file:line: match (rule)` for each rule that matches a line of `text`. */
function retiredIn(text: string, file: string): string[] {
  const findings: string[] = [];
  for (const [index, line] of text.split(/\r?\n/).entries()) {
    for (const rule of RETIRED) {
      const match = rule.pattern.exec(line);
      if (match) findings.push(`${file}:${index + 1}: ${match[0]} (${rule.name})`);
    }
  }
  return findings;
}

const SOURCES = collectSources(SRC).filter((file) => file !== SELF);
const FILES = [...SOURCES, TAILWIND_CONFIG, INDEX_HTML];

describe("no retired token, class or helper remains", () => {
  it("scans src, the Tailwind config and index.html", () => {
    expect(FILES).toContain(TAILWIND_CONFIG);
    expect(FILES).toContain(INDEX_HTML);
    expect(FILES).toContain(join(SRC, "styles", "global.css"));
    expect(FILES.some((file) => file.endsWith(".tsx"))).toBe(true);
    expect(FILES.some((file) => file.endsWith(".json"))).toBe(true);
  });

  it("finds none of them", () => {
    const findings: string[] = [];
    for (const file of FILES) {
      findings.push(...retiredIn(readFileSync(file, "utf8"), relative(FRONTEND, file)));
    }
    expect(findings).toEqual([]);
  });

  it("can fail: each rule catches a planted use, and the replacements pass", () => {
    const planted = [
      "background: rgb(var(--syn-canvas));",
      'className="bg-signal-danger/15 text-ink"',
      'className="hover:text-confidence-warn"',
      'className="ring-1 ring-accent/40"',
      'className="border-state-synthetic"',
      'className="bg-surface-overlay"',
      'className="text-2xs"',
      'className="text-lg font-semibold"',
      'className="text-display-md"',
      'className="font-display"',
      'className="text-sm font-medium"',
      'className="hover:font-bold"',
      'className="shadow-e2"',
      'className="focus-visible:shadow-focus"',
      'className="focus-visible:outline-none"',
      'className="syn-card-raised"',
      'className="rounded-xl"',
      'className="duration-fast"',
      'className="ease-emphasized"',
      'className="bg-gradient-confidence"',
      "const c = confidenceColor(0.5);",
    ];
    for (const line of planted) {
      expect(retiredIn(line, "planted"), line).toHaveLength(1);
    }
    const replacements = [
      'className="bg-fault-subtle text-fault-fg"',
      'className="bg-surface-raised shadow-overlay rounded-lg"',
      'className="text-xs text-xl duration-feedback ease-exit syn-card"',
      'className="font-normal font-semibold font-mono font-sans"',
      "font-display: swap;",
      "rgb(var(--color-surface-canvas))",
      'import { BrandMark } from "@ds/primitives";',
    ];
    for (const line of replacements) {
      expect(retiredIn(line, "replacement"), line).toEqual([]);
    }
  });
});
