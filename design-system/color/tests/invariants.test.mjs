// ============================================================================
// Testing layer 1 - SDD. One describe per INV-CLR invariant in
// color-system.spec.yml (Chromatic v3.0.0, ADR-065); every colour law runs over
// the four governed themes. scripts/check-spec-coverage.mjs fails CI unless
// every id names a runnable it() here or in another tests/*.test.mjs file.
// The palette laws live in _checks.mjs, which the mutation layer reuses.
// ============================================================================
import { describe, it, expect } from "vitest";
import fc from "fast-check";
import { execFileSync, spawn } from "node:child_process";
import { cpSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { converter, inGamut } from "culori";
import {
  AGENTS,
  CONSOLE_CSS,
  CONTRAST_PAIRS,
  DISTINCT_ROLES,
  DIST_CSS,
  FROZEN_AGENT_HUES,
  HC_THEMES,
  INVARIANT_IDS,
  MR_IDS,
  NON_TEXT_PAIRS,
  ROOT,
  SPEC_TEXT,
  SURFACES,
  THEMES,
  THRESHOLDS,
  TOKENS,
  color,
  colorPaths,
  cssVarName,
  dist,
  mediaBlocks,
  parseCss,
  readGenerated,
  rendered,
  themeDeclarations,
} from "./_load.mjs";
import {
  APCA_TARGET,
  PALETTE,
  STEP_RUNS,
  VISIONS,
  ZONE_NAMES,
  agentCvdFailures,
  agentFailures,
  apcaFailures,
  confidenceStep,
  drainFailures,
  frozenHueFailures,
  hcTextFailures,
  nonTextFailures,
  pairThemes,
  roleFailures,
  tierFailures,
  wcagFailures,
} from "./_checks.mjs";
import { wcag, apca } from "../build/contrast.mjs";
import { deltaEOK, simulateCvd, CVD_TYPES } from "../build/cvd.mjs";
import { findHexLiterals, isScannedFile, scanDir } from "../scripts/lint-hex.mjs";
import { packageTestSources, uncoveredIds } from "../scripts/check-spec-coverage.mjs";
import { AGENTS as TS_AGENTS, agentVar, confidenceRole, confidenceZone } from "../dist/tokens.ts";

const pairsOf = (n) => {
  const out = [];
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) out.push([i, j]);
  return out;
};

describe("INV-CLR-001 - every token resolves in all four themes", () => {
  it("INV-CLR-001 dist declares exactly the four governed themes", () => {
    expect(dist.themes).toEqual([...THEMES]);
  });

  it("INV-CLR-001 every colour token carries oklch, css, hex and rgb255 in each of the four themes", () => {
    const failures = [];
    for (const p of colorPaths()) {
      for (const theme of THEMES) {
        const v = TOKENS[p][theme];
        if (!v) {
          failures.push(`${p}: no ${theme} value`);
          continue;
        }
        const { l, c, h } = v.oklch ?? {};
        if (![l, c, h].every(Number.isFinite)) failures.push(`${p} (${theme}): oklch is not three numbers`);
        if (typeof v.css !== "string" || v.css.trim() === "") failures.push(`${p} (${theme}): no css value`);
        if (!/^#[0-9a-f]{6}$/.test(v.hex ?? "")) failures.push(`${p} (${theme}): hex "${v.hex}" is not #rrggbb`);
        const ok = Array.isArray(v.rgb255) && v.rgb255.length === 3;
        if (!ok || !v.rgb255.every((x) => Number.isInteger(x) && x >= 0 && x <= 255)) {
          failures.push(`${p} (${theme}): rgb255 is not three integers in 0..255`);
        }
      }
    }
    expect(colorPaths().length, "colour tokens in dist").toBeGreaterThan(0);
    expect(failures).toEqual([]);
  });

  it("INV-CLR-001 every other token has one value or a value for each of the four themes", () => {
    const failures = [];
    for (const [p, t] of Object.entries(TOKENS)) {
      if (t.type === "color") continue;
      const themed = THEMES.filter((th) => th in t);
      const single = "value" in t;
      if (single && themed.length > 0) failures.push(`${p}: has both a value and theme values`);
      else if (!single && themed.length !== THEMES.length) {
        failures.push(`${p}: has ${themed.length} of ${THEMES.length} theme values`);
      }
      const values = single ? [t.value] : themed.map((th) => t[th]);
      if (values.some((v) => v === undefined || v === null || v === "")) failures.push(`${p}: an empty value`);
    }
    expect(failures).toEqual([]);
  });
});

describe("INV-CLR-002 - WCAG 2.2 AA for every contrast pair, in each theme it is drawn in", () => {
  it("INV-CLR-002 the contrast set is the 33 pairs ADR-065 names, drawn 124 times across the themes", () => {
    // 12 text-on-surface + 15 foregrounds on surfaces + 2 on fills + 4 on subtle fills.
    expect(CONTRAST_PAIRS).toHaveLength(33);
    expect(pairThemes(CONTRAST_PAIRS)).toHaveLength(124);
  });

  it("INV-CLR-002 every contrast pair clears 4.5:1 as the console paints it", () => {
    expect(wcagFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-003 - APCA Lc by emphasis tier", () => {
  it("INV-CLR-003 every contrast pair clears the APCA target of its tier in each of its themes", () => {
    expect(apcaFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-004 - agent identities are distinct under normal vision", () => {
  it("INV-CLR-004 all 28 agent pairs are hue- and deltaEOK-separated in every theme", () => {
    expect(agentFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-005 - agent identities are distinct under colour-vision deficiency", () => {
  it("INV-CLR-005 agent pairs stay separated under deuteranopia, protanopia and tritanopia in every theme", () => {
    expect(agentCvdFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-006 - decision tiers are a neutral lightness ramp", () => {
  it("INV-CLR-006 tier lightness strictly decreases 1 to 4 and no tier carries a hue, in every theme", () => {
    expect(tierFailures(PALETTE)).toEqual([]);
  });
});

// INV-CLR-007 retired: ADR-065 decision 1 (confidence colour is a step at 0.80, INV-CLR-029).

describe("INV-CLR-008 - sRGB gamut, and the painted value agrees with the coordinates", () => {
  const toRgb = converter("rgb");
  const inSrgb = inGamut("rgb");
  const to8 = (v) => Math.round(Math.min(1, Math.max(0, v)) * 255);

  it("INV-CLR-008 every emitted colour is in gamut and its rgb255 and hex are its OKLCH value in 8 bits", () => {
    const failures = [];
    for (const p of colorPaths()) {
      for (const theme of THEMES) {
        const c = color(p, theme);
        if (!inSrgb(c)) failures.push(`${p} (${theme}): out of sRGB gamut`);
        const rgb = toRgb(c);
        const expected = [rgb.r, rgb.g, rgb.b].map(to8);
        const { rgb255, hex } = TOKENS[p][theme];
        if (rgb255.some((x, i) => Math.abs(x - expected[i]) > 1)) {
          failures.push(`${p} (${theme}): rgb255 ${rgb255} is not oklch ${c.l} ${c.c} ${c.h} (${expected})`);
        }
        const decoded = [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
        if (decoded.some((x, i) => Math.abs(x - rgb255[i]) > 1)) failures.push(`${p} (${theme}): hex ${hex} is not rgb255 ${rgb255}`);
      }
    }
    expect(failures).toEqual([]);
  });
});

describe("INV-CLR-009 - no colour literal in frontend source", () => {
  const count = (src, opts) => findHexLiterals(src, opts).length;

  it("INV-CLR-009 hex and unwrapped colour functions are flagged; token-wrapped functions pass", () => {
    for (const src of [
      'const a = "#ff0000";',
      "color: #abc;",
      "background: #fff8;",
      "background: #ffffff80;",
      "background: rgb(1,2,3)",
      "background: rgba(1,2,3,0.4)",
      "background: hsl(120 50% 50%)",
    ]) {
      expect(count(src), src).toBe(1);
    }
    for (const src of [
      'color: "var(--color-text-primary)"',
      "color: rgb(var(--color-text-primary));",
      "background: rgb(var(--color-fault-base) / 0.4);",
      'color: "hsl(var(--color-interactive-base))"',
      "// brand #ff0000 chromatic-allow",
    ]) {
      expect(count(src), src).toBe(0);
    }
  });

  it("INV-CLR-009 literal oklch(), oklab(), lab(), lch(), hwb() and color() are flagged", () => {
    for (const src of [
      "color: oklch(0.5 0.1 250);",
      "color: oklab(0.5 0.1 -0.1);",
      "color: lab(50% 40 59);",
      "color: lch(52% 72 56);",
      "color: hwb(0 0% 0%);",
      "color: color(display-p3 1 0 0);",
      "const c = `oklch(${l} ${c} ${h})`;",
    ]) {
      expect(count(src), src).toBe(1);
    }
    expect(count("color: oklch(var(--color-fault-base));")).toBe(0);
    expect(count("background: color-mix(in oklab, var(--a) 50%, transparent);"), "color-mix is not color()").toBe(0);
  });

  it("INV-CLR-009 color-mix() with a literal argument is flagged, over one line or several", () => {
    for (const src of [
      "background: color-mix(in oklab, white 10%, transparent);",
      "background: color-mix(in srgb, rgb(var(--color-fault-base)) 40%, black);",
      "background: color-mix(in oklab, Gray, var(--color-x));",
      ".x {\n  background: color-mix(\n    in oklab,\n    rebeccapurple 12%,\n    transparent\n  );\n}",
    ]) {
      expect(
        findHexLiterals(src, { css: src.startsWith(".") }).filter((f) => f.rule === "color-mix"),
        src,
      ).toHaveLength(1);
    }
    // A hex or function argument is flagged by its own rule and by color-mix.
    expect(
      findHexLiterals("background: color-mix(in oklab, #fff 10%, transparent);")
        .map((f) => f.rule)
        .sort(),
    ).toEqual(["color-mix", "hex"]);
  });

  it("INV-CLR-009 color-mix() of tokens, transparent, currentColor and interpolations passes", () => {
    for (const src of [
      "background: color-mix(in oklab, rgb(var(--color-text-primary)) 6%, rgb(var(--color-surface-panel)));",
      'background: "color-mix(in oklab, var(--color-x) 12%, transparent)"',
      "outline-color: color-mix(in srgb, currentColor 50%, transparent);",
      "const c = `color-mix(in oklab, ${hue} ${pct}%, rgb(var(--color-agent-rest)))`;",
      "background: color-mix(in oklab, color-mix(in oklab, var(--a) 50%, transparent) 50%, var(--b));",
      'expect(css).toContain("color-mix(in oklab");',
      "// paints color-mix(in oklab, <hue> <pct>%, the neutral) in prose",
    ]) {
      expect(count(src), src).toBe(0);
    }
  });

  it("INV-CLR-009 quoted and declared named colours are flagged", () => {
    for (const src of [
      'style={{ color: "white" }}',
      '<path fill="black" />',
      "const tone = 'Orange';",
      "stroke={`purple`}",
      "color: white;",
      "border: 1px solid gray;",
      "border-color: grey;",
      "box-shadow: 0 0 0 1px var(--x), 0 0 2px yellow;",
      "background: linear-gradient(red, transparent);",
      "--my-accent: blue;",
      "backgroundColor: green,",
    ]) {
      expect(findHexLiterals(src).filter((f) => f.rule === "named"), src).toHaveLength(1);
    }
    expect(findHexLiterals(".x { color: white; }", { css: true }).map((f) => f.match)).toEqual(["white"]);
    expect(findHexLiterals('color: isDark ? "white" : "black",').map((f) => f.match)).toEqual(["white", "black"]);
  });

  it("INV-CLR-009 names that are not colours, system colours and prose pass", () => {
    for (const src of [
      "white-space: nowrap;",
      "outline: 2px solid Highlight;",
      "border: 1px solid CanvasText;",
      'className="text-red-500"',
      "color: rgb(var(--color-text-inverse));",
      "fill: currentColor;",
      "@media (prefers-color-scheme: dark) {",
      "const label = theme.colors.red;",
      "// identity is never chroma-drained to gray, against pure black",
      "/* background: white in the old theme */",
      "color: white; /* chromatic-allow: print stylesheet */",
    ]) {
      expect(count(src, { css: src.startsWith("@") || src.startsWith("/*") }), src).toBe(0);
    }
  });

  it("INV-CLR-009 .css files are scanned and generated files, node_modules, dist and coverage are not", () => {
    expect(isScannedFile("global.css")).toBe(true);
    expect(isScannedFile("Card.tsx")).toBe(true);
    expect(isScannedFile("tokens.generated.css")).toBe(false);
    expect(isScannedFile("openapi.generated.ts")).toBe(false);
    expect(isScannedFile("README.md")).toBe(false);

    const root = mkdtempSync(join(tmpdir(), "lint-hex-"));
    try {
      const put = (rel, text) => {
        mkdirSync(join(root, rel, ".."), { recursive: true });
        writeFileSync(join(root, rel), text, "utf8");
      };
      put("styles/global.css", ".card { color: #abcdef; }\n");
      put("styles/tokens.generated.css", ":root { --c: #000000; }\n");
      put("node_modules/pkg/a.css", ".a { color: red; }\n");
      put("dist/b.css", ".b { color: #111111; }\n");
      put("coverage/c.css", ".c { color: #222222; }\n");
      put("components/Chip.tsx", 'export const s = { color: "white" };\n');
      put("components/Clean.tsx", 'export const s = { color: "rgb(var(--color-text-primary))" };\n');
      const hits = scanDir(root).map((v) => `${v.file.slice(root.length + 1).replace(/\\/g, "/")}:${v.rule}`);
      expect(hits.sort()).toEqual(["components/Chip.tsx:named", "styles/global.css:hex"]);
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
});

describe("INV-CLR-010 - deterministic build, and the console file is the build's own output", () => {
  // The build runs in a sandbox copy of the package, so no test rewrites the
  // files other test files are reading (finding 106: a truncated tokens.json
  // read mid-rewrite failed `npm run verify`). Node resolves culori from the
  // package's node_modules because the sandbox sits inside the package.
  let fresh = null;
  const freshBuild = () => {
    if (fresh) return fresh;
    const base = mkdtempSync(join(ROOT, "tests", ".build-sandbox-"));
    try {
      const pkg = join(base, "design-system", "color");
      mkdirSync(pkg, { recursive: true });
      for (const entry of readdirSync(ROOT)) {
        if (["node_modules", "dist", "coverage", "tests"].includes(entry)) continue;
        cpSync(join(ROOT, entry), join(pkg, entry), { recursive: true });
      }
      mkdirSync(join(pkg, "dist"), { recursive: true });
      mkdirSync(join(base, "frontend", "src", "styles"), { recursive: true });
      execFileSync(process.execPath, [join(pkg, "build", "build.mjs")], { cwd: pkg, stdio: "pipe" });
      const files = {};
      for (const name of readdirSync(join(pkg, "dist"))) files[name] = readFileSync(join(pkg, "dist", name), "utf8");
      const consoleFile = readFileSync(join(base, "frontend", "src", "styles", "tokens.generated.css"), "utf8");
      fresh = { files, consoleFile };
      return fresh;
    } finally {
      rmSync(base, { recursive: true, force: true });
    }
  };
  const committedDist = () => readdirSync(join(ROOT, "dist")).filter((n) => n !== "contrast-report.html").sort();

  it("INV-CLR-010 a fresh build reproduces every committed dist artifact byte for byte", () => {
    const { files } = freshBuild();
    expect(Object.keys(files).sort(), "artifacts a fresh build writes").toEqual(committedDist());
    for (const name of committedDist()) {
      expect(files[name], `dist/${name}`).toBe(readFileSync(join(ROOT, "dist", name), "utf8"));
    }
  }, 60_000);

  it("INV-CLR-010 the console token file is byte-identical to dist/tokens.css and to a fresh build's", () => {
    const consoleBytes = readFileSync(CONSOLE_CSS);
    expect(consoleBytes.equals(readFileSync(DIST_CSS)), "tokens.generated.css == dist/tokens.css").toBe(true);
    expect(readGenerated(CONSOLE_CSS)).toBe(freshBuild().consoleFile);
  }, 60_000);

  // From main (truth session 7, fix 5a64f97): the build builds when run, never when imported, and
  // writes each artifact whole, so no reader of dist/ sees an empty or cut file.
  const NAMES = ["tokens.css", "tokens.ts", "tailwind-preset.cjs", "tokens.json"];
  const BUILD = join(ROOT, "build", "build.mjs");
  // A checkout may hold the committed files with CRLF (core.autocrlf on Windows); the build writes LF.
  const committed = (n) => readFileSync(join(ROOT, "dist", n), "utf8").replace(/\r\n/g, "\n");
  const scratch = () => mkdtempSync(join(tmpdir(), "chromatic-build-"));

  it("INV-CLR-010 importing the build writes nothing; running it builds", () => {
    // The suite's files run in parallel and read dist/ as they load (tests/_load.mjs): a module
    // that rebuilt dist/ on import raced them (SYNAPSE CI run 47050230364).
    const watched = [...NAMES.map((n) => join(ROOT, "dist", n)), CONSOLE_CSS];
    const before = watched.map((f) => statSync(f).mtimeMs);
    const url = JSON.stringify(pathToFileURL(BUILD).href);
    execFileSync(process.execPath, ["--input-type=module", "-e", `await import(${url});`]);
    expect(watched.map((f) => statSync(f).mtimeMs)).toEqual(before);
    const out = scratch();
    try {
      const said = execFileSync(process.execPath, [BUILD, "--out", out], { encoding: "utf8" });
      expect(said).toContain("chromatic build OK");
      NAMES.forEach((n) => expect(readFileSync(join(out, n), "utf8"), n).toBe(committed(n)));
      // A build into another directory leaves the console's stylesheet alone.
      expect(statSync(CONSOLE_CSS).mtimeMs).toBe(before[before.length - 1]);
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  }, 60_000);

  it("INV-CLR-010 a reader never sees part of an artifact while it is rebuilt", async () => {
    // A child process rebuilds into a scratch directory for two seconds while this one parses
    // tokens.json there, as tests/_load.mjs parses dist/. Measured with the old in-place writes:
    // 421 of 11298 parses failed in 15 s (394 empty files, 27 cut at a write chunk).
    const out = scratch();
    try {
      const url = JSON.stringify(pathToFileURL(BUILD).href);
      execFileSync(process.execPath, [BUILD, "--out", out], { encoding: "utf8" });
      const child = spawn(process.execPath, [
        "--input-type=module",
        "-e",
        `const m = await import(${url}); const end = Date.now() + 2000;` +
          ` while (Date.now() < end) m.build(${JSON.stringify(out)});`,
      ]);
      const exited = new Promise((done) => child.on("exit", done));
      // A reader pauses about a millisecond between reads, as a real one does; the old in-place
      // writes still left tokens.json empty or cut often enough to be seen (a plant shows it).
      const pause = new Int32Array(new SharedArrayBuffer(4));
      let reads = 0;
      let failures = 0;
      const end = Date.now() + 2200;
      while (Date.now() < end) {
        reads++;
        try {
          JSON.parse(readFileSync(join(out, "tokens.json"), "utf8"));
        } catch {
          failures++;
        }
        Atomics.wait(pause, 0, 0, 1);
      }
      expect(await exited).toBe(0);
      expect(reads).toBeGreaterThan(100);
      expect(failures).toBe(0);
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  }, 20000);
});

describe("INV-CLR-011 - colour is never the sole channel", () => {
  it("INV-CLR-011 confidence carries a zone word and a role name at the I-5 gates, and agents carry text keys", () => {
    expect([0, 0.5, 0.69].map(confidenceZone)).toEqual(["low", "low", "low"]);
    expect([0.7, 0.75, 0.79].map(confidenceZone)).toEqual(["escalation", "escalation", "escalation"]);
    expect([0.8, 0.9, 1].map(confidenceZone)).toEqual(["autonomous", "autonomous", "autonomous"]);
    expect([0.62, 0.74].map(confidenceRole)).toEqual(["attention", "attention"]);
    expect([0.8, 0.86].map(confidenceRole)).toEqual(["neutral", "neutral"]);
    expect(confidenceRole(Number.NaN)).toBe("unknown");
    expect([...TS_AGENTS]).toEqual([...AGENTS]);
  });
});

describe("INV-CLR-012 - the agent registry is frozen", () => {
  it("INV-CLR-012 exactly the 8 SYNAPSE agents have identity colours, and rest is not an identity", () => {
    const keys = colorPaths()
      .filter((p) => p.startsWith("color.agent."))
      .map((p) => p.slice("color.agent.".length));
    expect(keys).toContain("rest");
    expect(keys.filter((k) => k !== "rest").sort()).toEqual([...AGENTS].sort());
  });
});

describe("INV-CLR-013 - preference and forced-colours fallbacks, in dist and in the console file", () => {
  const FEATURES = ["prefers-color-scheme", "prefers-contrast: more", "prefers-reduced-motion: reduce", "forced-colors: active"];

  for (const [label, path] of [
    ["dist/tokens.css", DIST_CSS],
    ["frontend/src/styles/tokens.generated.css", CONSOLE_CSS],
  ]) {
    it(`INV-CLR-013 ${label} has a non-empty @media block for each preference, and the colour preferences set colours`, () => {
      const blocks = mediaBlocks(parseCss(readGenerated(path)));
      for (const feature of FEATURES) {
        const matching = blocks.filter((b) => b.prelude.includes(feature));
        expect(matching.length, `${label}: @media (${feature})`).toBeGreaterThan(0);
        expect(
          matching.some((b) => b.declarations.size > 0),
          `${label}: @media (${feature}) declares something`,
        ).toBe(true);
        if (feature.startsWith("prefers-color-scheme") || feature.startsWith("prefers-contrast")) {
          expect(
            matching.some((b) => [...b.declarations.keys()].some((k) => k.startsWith("--color-"))),
            `${label}: @media (${feature}) sets --color-* roles`,
          ).toBe(true);
        }
      }
    });
  }
});

describe("INV-CLR-014 - meaning roles are distinct under normal vision", () => {
  it("INV-CLR-014 interactive, attention, fault, verified, degraded and neutral are pairwise distinct in every theme", () => {
    expect(DISTINCT_ROLES).toHaveLength(6);
    expect(roleFailures(PALETTE, ["normal"])).toEqual([]);
  });
});

describe("INV-CLR-015 - meaning roles are distinct under colour-vision deficiency", () => {
  it("INV-CLR-015 the six roles stay distinct under deuteranopia, protanopia and tritanopia in every theme", () => {
    expect(roleFailures(PALETTE, CVD_TYPES)).toEqual([]);
  });
});

describe("INV-CLR-016 - degraded stays drained", () => {
  it("INV-CLR-016 degraded.base is under the chroma ceiling and below every other meaning base by the gap, in every theme", () => {
    expect(drainFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-017 - process-state factors are strictly monotone with activity", () => {
  const factor = (name) => {
    const t = TOKENS[`factor.agentstate.${name}`];
    expect(t, `factor.agentstate.${name} emitted`).toBeDefined();
    return t.value;
  };

  it("INV-CLR-017 interrupted < waiting < thinking < debating < acting == 1.0", () => {
    const seq = ["interrupted", "waiting", "thinking", "debating", "acting"].map(factor);
    for (let i = 1; i < seq.length; i++) {
      expect(seq[i], `monotone at index ${i}`).toBeGreaterThan(seq[i - 1]);
    }
    expect(seq[seq.length - 1]).toBe(1);
  });

  it("INV-CLR-017 every factor is in (0, 1], so identity never fully vanishes", () => {
    for (const name of ["interrupted", "waiting", "thinking", "debating", "acting", "escalated"]) {
      const f = factor(name);
      expect(f, `${name} > 0`).toBeGreaterThan(0);
      expect(f, `${name} <= 1`).toBeLessThanOrEqual(1);
    }
  });

  it("INV-CLR-017 escalated holds full chroma: escalation composes with form and text, not a drain", () => {
    expect(factor("escalated")).toBe(1);
  });
});

describe("INV-CLR-018 - text over hover and selected backgrounds", () => {
  const lab = converter("oklab");
  const mixOklab = (surface, overlay, a) => {
    const s = lab(surface);
    const o = lab(overlay);
    const lerp = (x, y) => x + (y - x) * a;
    return { mode: "oklab", l: lerp(s.l, o.l), a: lerp(s.a, o.a), b: lerp(s.b, o.b) };
  };
  // An rgb(text / a) layer over the surface, composited as browsers do (sRGB).
  const overSrgb = (surface, overlay, a) => ({
    mode: "rgb",
    r: surface.r * (1 - a) + overlay.r * a,
    g: surface.g * (1 - a) + overlay.g * a,
    b: surface.b * (1 - a) + overlay.b * a,
  });
  const passes = (failures, label, text, bg) => {
    const ratio = wcag(text, bg);
    const lc = Math.abs(apca(text, bg));
    if (!(ratio >= THRESHOLDS.wcag_text_normal)) failures.push(`${label}: WCAG ${ratio.toFixed(2)}:1`);
    if (!(lc >= APCA_TARGET.primary)) failures.push(`${label}: APCA Lc ${lc.toFixed(1)}`);
  };

  it("INV-CLR-018 the theme's hover alpha is a fraction in every theme", () => {
    const t = TOKENS["interaction.hover-alpha"];
    expect(t, "interaction.hover-alpha emitted").toBeDefined();
    for (const theme of THEMES) {
      const a = Number(t[theme]);
      expect(a, `hover alpha (${theme})`).toBeGreaterThan(0);
      expect(a, `hover alpha (${theme})`).toBeLessThan(1);
    }
  });

  it("INV-CLR-018 text.primary on every hover-tinted surface clears WCAG AA and APCA primary, under both mixing models", () => {
    const failures = [];
    for (const theme of THEMES) {
      const a = Number(TOKENS["interaction.hover-alpha"][theme]);
      const text = rendered("color.text.primary", theme);
      for (const s of SURFACES) {
        const surface = rendered(`color.surface.${s}`, theme);
        passes(failures, `hover ${s} (${theme}, oklab)`, text, mixOklab(surface, text, a));
        passes(failures, `hover ${s} (${theme}, srgb)`, text, overSrgb(surface, text, a));
      }
    }
    expect(failures).toEqual([]);
  });

  it("INV-CLR-018 text.primary on the selected background (interactive.subtle) clears WCAG AA and APCA primary", () => {
    const failures = [];
    for (const theme of THEMES) {
      passes(failures, `selected (${theme})`, rendered("color.text.primary", theme), rendered("color.interactive.subtle", theme));
    }
    expect(failures).toEqual([]);
  });
});

describe("INV-CLR-019 - the console file resolves every colour role in every theme", () => {
  const expected = new Set(colorPaths().map(cssVarName));

  it("INV-CLR-019 tokens.generated.css has a block for each of the four themes", () => {
    const items = parseCss(readGenerated(CONSOLE_CSS));
    for (const theme of THEMES) {
      expect(themeDeclarations(items, theme).rules, `[data-theme="${theme}"] blocks`).toBeGreaterThan(0);
    }
  });

  it("INV-CLR-019 each --color-* role is declared, non-empty, as the R G B channels dist records, in each theme block", () => {
    const items = parseCss(readGenerated(CONSOLE_CSS));
    const failures = [];
    for (const theme of THEMES) {
      const decls = themeDeclarations(items, theme).declarations;
      for (const p of colorPaths()) {
        const name = cssVarName(p);
        const want = TOKENS[p][theme].rgb255.join(" ");
        const got = decls.get(name);
        if (got === undefined) failures.push(`${name}: not declared in [data-theme="${theme}"]`);
        else if (got.trim() === "") failures.push(`${name}: empty in [data-theme="${theme}"]`);
        else if (got.replace(/\s+/g, " ").trim() !== want) failures.push(`${name} (${theme}): "${got}", dist says "${want}"`);
      }
      for (const name of decls.keys()) {
        if (name.startsWith("--color-") && !expected.has(name)) failures.push(`${name} (${theme}): not a dist colour role`);
      }
    }
    expect(expected.size, "colour roles in dist").toBeGreaterThan(0);
    expect(failures).toEqual([]);
  });
});

// INV-CLR-020's confidence-hue half retired: ADR-065 decision 1. The tier half stands.
describe("INV-CLR-020 - tier ordering and neutrality, as a property", () => {
  const ALL = THEMES.flatMap((t) => [0, 1, 2].map((i) => [t, i]));
  it("INV-CLR-020 for every theme and adjacent tier pair, the lower tier is lighter and both are neutral", () => {
    fc.assert(
      fc.property(fc.constantFrom(...THEMES), fc.integer({ min: 0, max: 2 }), (theme, i) => {
        const hi = color(`color.tier.${i + 1}`, theme);
        const lo = color(`color.tier.${i + 2}`, theme);
        expect(hi.l, `L(tier${i + 1}) > L(tier${i + 2}) (${theme})`).toBeGreaterThan(lo.l);
        expect(hi.c, `C(tier${i + 1}) (${theme})`).toBeLessThanOrEqual(THRESHOLDS.tier_max_chroma);
        expect(lo.c, `C(tier${i + 2}) (${theme})`).toBeLessThanOrEqual(THRESHOLDS.tier_max_chroma);
      }),
      { numRuns: 200, examples: ALL },
    );
  });
});

describe("INV-CLR-021 - WCAG AA as a property over every (pair, theme)", () => {
  const ALL = pairThemes(CONTRAST_PAIRS).map((p) => [p]);
  it("INV-CLR-021 every drawn (pair, theme) clears 4.5:1", () => {
    fc.assert(
      fc.property(fc.constantFrom(...ALL.map(([p]) => p)), ({ text, surface, theme }) => {
        const ratio = wcag(rendered(text, theme), rendered(surface, theme));
        expect(ratio, `${text} on ${surface} (${theme})`).toBeGreaterThanOrEqual(THRESHOLDS.wcag_text_normal);
      }),
      { numRuns: Math.max(100, ALL.length), examples: ALL },
    );
  });
});

describe("INV-CLR-022 - APCA as a property over every (pair, theme)", () => {
  const ALL = pairThemes(CONTRAST_PAIRS).map((p) => [p]);
  it("INV-CLR-022 every drawn (pair, theme) clears the APCA target of its tier", () => {
    fc.assert(
      fc.property(fc.constantFrom(...ALL.map(([p]) => p)), ({ text, surface, tier, theme }) => {
        const lc = Math.abs(apca(rendered(text, theme), rendered(surface, theme)));
        expect(lc, `${text} on ${surface} (${theme}, ${tier})`).toBeGreaterThanOrEqual(APCA_TARGET[tier]);
      }),
      { numRuns: Math.max(100, ALL.length), examples: ALL },
    );
  });
});

describe("INV-CLR-023 - agent CVD distinctness as a property", () => {
  const PAIRS = pairsOf(AGENTS.length);
  const ALL = PAIRS.flatMap((pair) => THEMES.flatMap((t) => CVD_TYPES.map((c) => [pair, t, c])));
  it("INV-CLR-023 all 28 agent pairs differ by the CVD floor under each deficiency in every theme", () => {
    fc.assert(
      fc.property(fc.constantFrom(...PAIRS), fc.constantFrom(...THEMES), fc.constantFrom(...CVD_TYPES), ([i, j], theme, cvd) => {
        const a = simulateCvd(rendered(`color.agent.${AGENTS[i]}`, theme), cvd);
        const b = simulateCvd(rendered(`color.agent.${AGENTS[j]}`, theme), cvd);
        expect(deltaEOK(a, b), `${AGENTS[i]}/${AGENTS[j]} (${theme}, ${cvd})`).toBeGreaterThanOrEqual(
          THRESHOLDS.agent_pair_min_deltaeok_cvd,
        );
      }),
      { numRuns: Math.max(100, ALL.length), examples: ALL },
    );
  });
});

describe("INV-CLR-024 - meaning-role distinctness as a property", () => {
  const PAIRS = pairsOf(DISTINCT_ROLES.length);
  const ALL = PAIRS.flatMap((pair) => THEMES.flatMap((t) => VISIONS.map((v) => [pair, t, v])));
  it("INV-CLR-024 every role pair is distinct in every theme, for normal vision and each deficiency", () => {
    fc.assert(
      fc.property(fc.constantFrom(...PAIRS), fc.constantFrom(...THEMES), fc.constantFrom(...VISIONS), ([i, j], theme, vision) => {
        const see = (p) => (vision === "normal" ? rendered(p, theme) : simulateCvd(rendered(p, theme), vision));
        const floor = vision === "normal" ? THRESHOLDS.semantic_min_deltaeok : THRESHOLDS.semantic_min_deltaeok_cvd;
        expect(
          deltaEOK(see(DISTINCT_ROLES[i]), see(DISTINCT_ROLES[j])),
          `${DISTINCT_ROLES[i]}/${DISTINCT_ROLES[j]} (${theme}, ${vision})`,
        ).toBeGreaterThanOrEqual(floor);
      }),
      { numRuns: Math.max(100, ALL.length), examples: ALL },
    );
  });
});

describe("INV-CLR-025 - every confidence value and every agent has a non-colour signal", () => {
  it("INV-CLR-025 every confidence in [0,1] has a zone and a role, and they agree: autonomous exactly when neutral", () => {
    fc.assert(
      fc.property(fc.double({ min: 0, max: 1, noNaN: true }), (v) => {
        const zone = confidenceZone(v);
        const role = confidenceRole(v);
        expect(ZONE_NAMES, `zone of ${v}`).toContain(zone);
        expect(["attention", "neutral"], `role of ${v}`).toContain(role);
        expect(zone === "autonomous", `zone ${zone} vs role ${role} at ${v}`).toBe(role === "neutral");
      }),
      { numRuns: 300, examples: [[0], [THRESHOLDS.confidence_gate_low], [THRESHOLDS.confidence_gate_high], [1]] },
    );
  });

  it("INV-CLR-025 agentVar routes every agent through rgb(var(--color-agent-*)), a role the console file declares", () => {
    fc.assert(
      fc.property(fc.constantFrom(...TS_AGENTS), (agent) => {
        expect(agentVar(agent)).toBe(`rgb(var(--color-agent-${agent}))`);
        expect(TOKENS[`color.agent.${agent}`], `color.agent.${agent} in dist`).toBeDefined();
      }),
      { numRuns: Math.max(100, TS_AGENTS.length), examples: TS_AGENTS.map((a) => [a]) },
    );
  });
});

describe("INV-CLR-026 - high-contrast text is at least 7:1", () => {
  it("INV-CLR-026 every text role is at least 7:1 on every surface in light-hc and dark-hc", () => {
    expect(HC_THEMES).toEqual(["light-hc", "dark-hc"]);
    expect(hcTextFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-027 - non-text marks are at least 3:1 (WCAG 1.4.11)", () => {
  it("INV-CLR-027 border.strong, focus.ring, every meaning base and every agent clear 3:1 on canvas and panel in every theme", () => {
    // 15 marks (border, focus, 5 bases, 8 agents) x 2 surfaces.
    expect(NON_TEXT_PAIRS).toHaveLength(30);
    expect(NON_TEXT_PAIRS.some((p) => p.mark === "color.agent.rest"), "agent.rest is not an identity mark").toBe(false);
    expect(nonTextFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-028 - agent hues are frozen", () => {
  it("INV-CLR-028 the spec freezes a hue for exactly the 8 agents", () => {
    expect(Object.keys(FROZEN_AGENT_HUES).sort()).toEqual([...AGENTS].sort());
  });

  it("INV-CLR-028 every agent's hue is within 2 degrees of its frozen hue in every theme", () => {
    expect(THRESHOLDS.agent_max_hue_drift_deg).toBe(2);
    expect(frozenHueFailures(PALETTE)).toEqual([]);
  });
});

describe("INV-CLR-029 - confidence colour is a step at the 0.80 gate", () => {
  const step = confidenceStep(confidenceRole);

  it("INV-CLR-029 every confidence below 0.80 takes the attention role", () => {
    expect(THRESHOLDS.confidence_gate_high).toBe(0.8);
    fc.assert(step.below, STEP_RUNS.below);
  });

  it("INV-CLR-029 every confidence from 0.80 to 1 is neutral: the role a reader sees is never green", () => {
    fc.assert(step.atOrAbove, STEP_RUNS.atOrAbove);
  });

  it("INV-CLR-029 NaN and +/-Infinity are unknown, never neutral", () => {
    fc.assert(step.notFinite, STEP_RUNS.notFinite);
  });
});

describe("SDD coverage self-check", () => {
  it("every INV-CLR and MR-CLR id in the spec names a runnable test", () => {
    expect(INVARIANT_IDS.length).toBeGreaterThan(0);
    expect(MR_IDS.length).toBeGreaterThan(0);
    expect(uncoveredIds(SPEC_TEXT, packageTestSources())).toEqual([]);
  });

  it("a comment, a describe title, a todo or a skipped test is not coverage", () => {
    const spec = '- id: "INV-CLR-901"\n- id: "MR-CLR-902"';
    for (const source of [
      "// INV-CLR-901 and MR-CLR-902 are tested elsewhere",
      'describe("INV-CLR-901 MR-CLR-902", () => {});',
      'it.todo("INV-CLR-901 MR-CLR-902 holds");',
      'it.skip("INV-CLR-901 MR-CLR-902 holds", () => {});',
      '/* it("INV-CLR-901 MR-CLR-902 holds", () => {}); */',
    ]) {
      expect(uncoveredIds(spec, [source]), source).toEqual(["INV-CLR-901", "MR-CLR-902"]);
    }
    expect(uncoveredIds(spec, ['it("INV-CLR-901 holds", () => {}); test(`MR-CLR-902 holds`, () => {});'])).toEqual([]);
    expect(uncoveredIds('- id: "INV-CLR-901"', ['it("INV-CLR-9011 holds", () => {});']), "id prefix").toEqual(["INV-CLR-901"]);
  });
});
