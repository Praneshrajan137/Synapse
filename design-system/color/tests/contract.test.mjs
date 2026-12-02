// ============================================================================
// Testing layer 3 - Contract. The token source, dist/tokens.json and the
// generated tokens.ts hold the shape ADR-065 and task 2.0 publish, so the
// build and its consumers (the console, the public site) co-evolve safely.
// ============================================================================
import { describe, it, expect } from "vitest";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { AGENTS, MEANINGS, ROOT, SPEC_PALETTES, SPEC_VERSION, THEMES, THRESHOLDS, TOKENS, colorPaths, dist } from "./_load.mjs";
import { ROLE_NAMES } from "./_checks.mjs";
import * as tokensApi from "../dist/tokens.ts";

const DTCG = JSON.parse(readFileSync(join(ROOT, "schema", "dtcg-tokens.schema.json"), "utf8"));
const THEME_KEYS = Object.keys(DTCG.definitions.themeValue.properties);
const REQUIRED_THEME_KEYS = DTCG.definitions.themeValue.required;

const isLeaf = (v) =>
  typeof v === "string" || typeof v === "number" || (Array.isArray(v) && v.every((x) => typeof x === "number"));

function validateNode(node, path, errors) {
  if (node === null || typeof node !== "object" || Array.isArray(node)) {
    errors.push(`${path}: not an object`);
    return;
  }
  if (Object.prototype.hasOwnProperty.call(node, "$value")) {
    const v = node.$value;
    if (isLeaf(v)) return;
    if (v && typeof v === "object" && !Array.isArray(v)) {
      const keys = Object.keys(v);
      const stray = keys.filter((k) => !THEME_KEYS.includes(k));
      const missing = REQUIRED_THEME_KEYS.filter((k) => !keys.includes(k));
      if (stray.length) errors.push(`${path}: unknown theme key(s) ${stray.join(", ")}`);
      if (missing.length) errors.push(`${path}: theme value lacks ${missing.join(", ")}`);
      for (const k of keys) if (!isLeaf(v[k])) errors.push(`${path}.${k}: not a string, number or number array`);
      return;
    }
    errors.push(`${path}: invalid $value shape`);
    return;
  }
  for (const [k, child] of Object.entries(node)) {
    if (k.startsWith("$")) continue;
    validateNode(child, `${path}.${k}`, errors);
  }
}

describe("Contract - DTCG token source", () => {
  it("the DTCG schema names the four governed themes, light and dark required", () => {
    expect([...THEME_KEYS].sort()).toEqual([...THEMES].sort());
    expect([...REQUIRED_THEME_KEYS].sort()).toEqual(["dark", "light"]);
  });

  const files = readdirSync(join(ROOT, "tokens")).filter((f) => f.endsWith(".tokens.json")).sort();

  it("the token source is at least one DTCG file", () => {
    expect(files.length).toBeGreaterThan(0);
  });

  for (const file of files) {
    it(`${file} is structurally valid four-theme DTCG`, () => {
      const tree = JSON.parse(readFileSync(join(ROOT, "tokens", file), "utf8"));
      const errors = [];
      for (const [k, child] of Object.entries(tree)) {
        if (k.startsWith("$")) continue;
        validateNode(child, k, errors);
      }
      expect(errors).toEqual([]);
    });
  }
});

describe("Contract - dist/tokens.json", () => {
  it("carries the spec's version and the four themes", () => {
    expect(SPEC_VERSION).toMatch(/^3\.\d+\.\d+$/);
    expect(dist.version).toBe(SPEC_VERSION);
    expect(dist.themes).toEqual([...THEMES]);
  });

  it("emits exactly the colour roles the spec's palettes name, and no retired role", () => {
    const fromSpec = Object.entries(SPEC_PALETTES)
      .filter(([, p]) => !["step", "chroma-factor"].includes(p.encoding))
      .flatMap(([name, p]) => p.members.map((m) => `color.${name}.${m}`))
      .sort();
    const retired = colorPaths().filter((p) =>
      /^color\.(?:brand|state|confidence|hitl)\.|^color\.surface\.overlay$/.test(p),
    );
    expect(retired, "retired roles in dist").toEqual([]);
    expect(colorPaths().sort()).toEqual(fromSpec);
  });

  it("the roles are ADR-065's: four surfaces, four text roles, two borders, four tiers, interactive, focus, four meanings, 8 agents and rest", () => {
    const expected = [
      ...["canvas", "panel", "raised", "sunken"].map((s) => `color.surface.${s}`),
      ...["primary", "secondary", "tertiary", "inverse"].map((t) => `color.text.${t}`),
      "color.border.subtle",
      "color.border.strong",
      ...[1, 2, 3, 4].map((n) => `color.tier.${n}`),
      "color.interactive.base",
      "color.interactive.subtle",
      "color.focus.ring",
      ...MEANINGS.flatMap((m) => ["fg", "base", "subtle"].map((k) => `color.${m}.${k}`)),
      ...AGENTS.map((a) => `color.agent.${a}`),
      "color.agent.rest",
    ].sort();
    expect(colorPaths().sort()).toEqual(expected);
  });

  it("the process-state palette names factors dist emits", () => {
    const missing = SPEC_PALETTES.processstate.members.filter((m) => !TOKENS[`factor.agentstate.${m}`]);
    expect(missing).toEqual([]);
  });

  it("emits the motion, ease and radius scalars, and the per-theme interaction, focus and elevation scalars", () => {
    const single = [
      ...["feedback", "enter", "exit", "change", "attention", "attention-iterations"].map((m) => `motion.${m}`),
      ...["standard", "enter", "exit", "attention"].map((e) => `ease.${e}`),
      ...["sm", "md", "lg"].map((r) => `radius.${r}`),
    ];
    const perTheme = ["interaction.hover-alpha", "focus.ring-width", "elevation.overlay"];
    const failures = [];
    for (const p of single) if (!TOKENS[p] || !("value" in TOKENS[p])) failures.push(`${p}: not emitted with one value`);
    for (const p of perTheme) {
      if (!TOKENS[p]) failures.push(`${p}: not emitted`);
      else for (const theme of THEMES) if (!(theme in TOKENS[p])) failures.push(`${p}: no ${theme} value`);
    }
    expect(failures).toEqual([]);
  });
});

describe("Contract - generated tokens.ts API surface", () => {
  it("exports the gated confidence API and agent helpers", () => {
    expect(typeof tokensApi.confidenceZone).toBe("function");
    expect(typeof tokensApi.confidenceRole).toBe("function");
    expect(typeof tokensApi.agentVar).toBe("function");
    expect([...tokensApi.AGENTS]).toEqual([...AGENTS]);
  });

  it("CONFIDENCE_GATE is the spec's I-5 gates", () => {
    expect(tokensApi.CONFIDENCE_GATE).toEqual({ low: 0.7, high: 0.8 });
    expect(tokensApi.CONFIDENCE_GATE).toEqual({
      low: THRESHOLDS.confidence_gate_low,
      high: THRESHOLDS.confidence_gate_high,
    });
  });

  it("no longer exports confidenceColor: confidence has no gradient (ADR-065 decision 1)", () => {
    expect("confidenceColor" in tokensApi).toBe(false);
  });

  it("confidenceRole's names are the spec's confidence palette", () => {
    expect(SPEC_PALETTES.confidence.encoding).toBe("step");
    expect([...SPEC_PALETTES.confidence.members].sort()).toEqual([...ROLE_NAMES].sort());
  });

  it("agentVar returns the channel-format reference for every agent", () => {
    for (const a of tokensApi.AGENTS) expect(tokensApi.agentVar(a)).toBe(`rgb(var(--color-agent-${a}))`);
  });
});
