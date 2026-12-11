// ============================================================================
// Shared fixtures for the SYNAPSE Chromatic suite (Chromatic v3.0.0, ADR-066).
// Every testing layer imports from here, so the themes, the role sets and the
// contrast pairs are defined once.
//
// A colour token is read two ways, for two kinds of question:
//   color(path, theme)     the OKLCH coordinates dist records. Laws about
//                          coordinates read these: tier lightness, chroma
//                          bounds, frozen hue.
//   rendered(path, theme)  the 8-bit sRGB the console paints (rgb255, which
//                          the generated CSS carries as R G B channels). Laws
//                          about perception read these: contrast and distance,
//                          so a pass is a pass for the colour on screen.
// ============================================================================
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

export const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
export const REPO_ROOT = join(ROOT, "..", "..");
export const DIST_CSS = join(ROOT, "dist", "tokens.css");
/** The console's token file. The build writes it; nobody edits it (INV-CLR-010). */
export const CONSOLE_CSS = join(REPO_ROOT, "frontend", "src", "styles", "tokens.generated.css");

export const dist = JSON.parse(readFileSync(join(ROOT, "dist", "tokens.json"), "utf8"));
export const TOKENS = dist.tokens;

/** The four governed themes (ADR-066 3.2), in the order dist declares them. */
export const THEMES = Object.freeze(["light", "dark", "light-hc", "dark-hc"]);
export const HC_THEMES = Object.freeze(["light-hc", "dark-hc"]);
/** Each theme's opposite polarity, for the inversion relation (MR-CLR-001). */
export const INVERSE_THEME = Object.freeze({
  light: "dark",
  dark: "light",
  "light-hc": "dark-hc",
  "dark-hc": "light-hc",
});

export const AGENTS = Object.freeze([
  "demand-prophet",
  "routing-navigator",
  "inventory-sentinel",
  "freshness-guardian",
  "pricing-oracle",
  "disruption-shield",
  "supplier-trust",
  "sustainability-agent",
]);

export const SURFACES = Object.freeze(["canvas", "panel", "raised", "sunken"]);
export const TEXT_ROLES = Object.freeze(["primary", "secondary", "tertiary"]);
/** The four meanings that earn colour (ADR-066 rule 2). */
export const MEANINGS = Object.freeze(["attention", "fault", "verified", "degraded"]);
/** What INV-CLR-014/015/024 keep apart: interactive, the four meanings, and neutral. */
export const DISTINCT_ROLES = Object.freeze([
  "color.interactive.base",
  "color.attention.base",
  "color.fault.base",
  "color.verified.base",
  "color.degraded.base",
  "color.text.tertiary",
]);

function themedEntry(path, theme) {
  const t = TOKENS[path];
  if (!t || t.type !== "color") throw new Error(`not a colour token: ${path}`);
  const entry = t[theme];
  if (!entry) throw new Error(`colour token ${path} has no "${theme}" value in dist/tokens.json`);
  return entry;
}

/** The OKLCH coordinates of a colour token, as a culori colour. */
export function color(path, theme) {
  return { mode: "oklch", ...themedEntry(path, theme).oklch };
}

/** The sRGB colour the console paints for a token: its rgb255 channels. */
export function rendered(path, theme) {
  const [r, g, b] = themedEntry(path, theme).rgb255;
  return { mode: "rgb", r: r / 255, g: g / 255, b: b / 255 };
}

export const colorPaths = () => Object.keys(TOKENS).filter((p) => TOKENS[p].type === "color");

/** The CSS custom property a token path becomes: color.agent.x -> --color-agent-x. */
export const cssVarName = (path) => `--${path.split(".").join("-")}`;

// --- color-system.spec.yml is the source of thresholds, ids and roles --------
export const SPEC_TEXT = readFileSync(join(ROOT, "color-system.spec.yml"), "utf8");

/** The text of one top-level block of the spec, up to the next top-level key. */
function specBlock(name) {
  const parts = SPEC_TEXT.split(new RegExp(`^${name}:[ \\t]*\\r?$`, "m"));
  if (parts.length !== 2) {
    throw new Error(`color-system.spec.yml has ${parts.length - 1} "${name}:" blocks; expected 1`);
  }
  return parts[1].split(/^\S/m)[0];
}

/** The `key: number` lines of a top-level block. Comment lines must be indented. */
function numberBlock(name) {
  const out = {};
  for (const line of specBlock(name).split(/\r?\n/)) {
    const m = line.match(/^[ \t]+([A-Za-z0-9_-]+):[ \t]*(-?[0-9]+(?:\.[0-9]+)?)[ \t]*$/);
    if (m) out[m[1]] = Number(m[2]);
  }
  return Object.freeze(out);
}

export const THRESHOLDS = numberBlock("thresholds");
/** The frozen agent hues in degrees (INV-CLR-028), keyed by the dist agent name. */
export const FROZEN_AGENT_HUES = numberBlock("frozen_agent_hues");

// A threshold a test reads but the spec lacks must fail loudly here, not
// compare against undefined somewhere deep in a loop.
const REQUIRED_THRESHOLDS = [
  "wcag_text_normal",
  "wcag_text_hc",
  "wcag_ui_component",
  "apca_primary_lc",
  "apca_secondary_lc",
  "apca_tertiary_lc",
  "agent_pair_min_hue_deg",
  "agent_pair_min_deltaeok",
  "agent_pair_min_deltaeok_cvd",
  "agent_max_hue_drift_deg",
  "semantic_min_deltaeok",
  "semantic_min_deltaeok_cvd",
  "tier_max_chroma",
  "confidence_gate_low",
  "confidence_gate_high",
  "degraded_max_chroma",
  "degraded_min_chroma_gap",
];
const missingThresholds = REQUIRED_THRESHOLDS.filter((k) => !(k in THRESHOLDS));
if (missingThresholds.length > 0) {
  throw new Error(`color-system.spec.yml thresholds lack: ${missingThresholds.join(", ")}`);
}

export const SPEC_VERSION = (SPEC_TEXT.match(/^version:[ \t]*"([^"]+)"/m) || [])[1];
export const INVARIANT_IDS = [...SPEC_TEXT.matchAll(/id:[ \t]*"(INV-CLR-\d+)"/g)].map((m) => m[1]);
export const MR_IDS = [...SPEC_TEXT.matchAll(/id:[ \t]*"(MR-CLR-\d+)"/g)].map((m) => m[1]);

/** The spec's palettes: { name: { encoding, members } }. Members are one flow list. */
export const SPEC_PALETTES = (() => {
  const out = {};
  let current = null;
  for (const line of specBlock("palettes").split(/\r?\n/)) {
    const head = line.match(/^ {2}([a-z0-9_-]+):[ \t]*$/);
    if (head) {
      current = { encoding: null, members: [] };
      out[head[1]] = current;
      continue;
    }
    if (!current) continue;
    const enc = line.match(/^ {4}encoding:[ \t]*([a-z-]+)[ \t]*$/);
    if (enc) current.encoding = enc[1];
    const mem = line.match(/^ {4}members:[ \t]*\[(.*)\][ \t]*$/);
    if (mem) {
      current.members = mem[1]
        .split(",")
        .map((s) => s.trim().replace(/^["']|["']$/g, ""))
        .filter(Boolean);
    }
  }
  return out;
})();

// --- the pairs the console renders --------------------------------------------

/**
 * Text-on-background pairs, each with its APCA emphasis tier and the themes it
 * is drawn in. The meaning foregrounds sit on their subtle fill only in light
 * and dark: the high-contrast themes replace each fill with a border.strong
 * outline (ADR-066 3.2).
 */
export const CONTRAST_PAIRS = (() => {
  const out = [];
  for (const s of SURFACES) {
    for (const t of TEXT_ROLES) {
      out.push({ text: `color.text.${t}`, surface: `color.surface.${s}`, tier: t, themes: THEMES });
    }
  }
  const foregrounds = ["color.interactive.base", ...MEANINGS.map((m) => `color.${m}.fg`)];
  for (const fg of foregrounds) {
    for (const s of ["canvas", "panel", "sunken"]) {
      out.push({ text: fg, surface: `color.surface.${s}`, tier: "secondary", themes: THEMES });
    }
  }
  // Text on filled controls: the primary action and the destructive action.
  for (const fill of ["color.interactive.base", "color.fault.base"]) {
    out.push({ text: "color.text.inverse", surface: fill, tier: "secondary", themes: THEMES });
  }
  for (const m of MEANINGS) {
    out.push({
      text: `color.${m}.fg`,
      surface: `color.${m}.subtle`,
      tier: "secondary",
      themes: Object.freeze(["light", "dark"]),
    });
  }
  return Object.freeze(out.map((p) => Object.freeze(p)));
})();

/**
 * Non-text marks that must reach 3:1 (WCAG 1.4.11) against canvas and panel:
 * input and focusable edges, the focus ring, every meaning fill, and each
 * agent identity. agent.rest is not an identity and is left out.
 */
export const NON_TEXT_PAIRS = (() => {
  const marks = [
    "color.border.strong",
    "color.focus.ring",
    "color.interactive.base",
    ...MEANINGS.map((m) => `color.${m}.base`),
    ...AGENTS.map((a) => `color.agent.${a}`),
  ];
  return Object.freeze(
    marks.flatMap((mark) =>
      ["canvas", "panel"].map((s) => Object.freeze({ mark, surface: `color.surface.${s}`, themes: THEMES })),
    ),
  );
})();

// --- reading the generated stylesheets -----------------------------------------

/** Read a generated file, failing with the step that makes it. */
export function readGenerated(path) {
  try {
    return readFileSync(path, "utf8");
  } catch (err) {
    throw new Error(`${path} is missing (${err.code}); run \`npm run build\` in design-system/color`);
  }
}

const stripCssComments = (css) => css.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, " "));

function closingBrace(text, open) {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "{") depth += 1;
    else if (text[i] === "}") {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return -1;
}

/** The declarations of a rule body, name -> value (the last one wins, as in CSS). */
export function declarations(body) {
  const out = new Map();
  for (const piece of body.split(";")) {
    const at = piece.indexOf(":");
    if (at === -1) continue;
    const name = piece.slice(0, at).trim();
    if (!/^-?-?[A-Za-z_][\w-]*$/.test(name)) continue;
    out.set(name, piece.slice(at + 1).trim());
  }
  return out;
}

const normaliseSelector = (s) =>
  s.replace(/\s+/g, " ").replace(/\s*=\s*/g, "=").replace(/'/g, '"').trim();

function blockList(text) {
  const items = [];
  let i = 0;
  for (;;) {
    const open = text.indexOf("{", i);
    if (open === -1) return items;
    const head = text.slice(i, open);
    // Block-less statements (@import ...;) before the block are not its header.
    const header = head.slice(head.lastIndexOf(";") + 1).trim();
    const close = closingBrace(text, open);
    if (close === -1) throw new Error(`unbalanced "{" after "${header}"`);
    const body = text.slice(open + 1, close);
    if (header.startsWith("@")) {
      items.push({ kind: "at", prelude: header.replace(/\s+/g, " "), children: blockList(body) });
    } else {
      items.push({
        kind: "rule",
        selectors: header.split(",").map(normaliseSelector),
        declarations: declarations(body),
      });
    }
    i = close + 1;
  }
}

/** A stylesheet's top-level style rules and at-rules (at-rules carry their children). */
export const parseCss = (css) => blockList(stripCssComments(css));

/**
 * The declarations a theme block sets: every rule outside @media whose selector
 * list names [data-theme="<theme>"], merged in source order. @layer is looked
 * through; @media is not, because a preference block is not the theme itself.
 */
export function themeDeclarations(items, theme) {
  const want = `[data-theme="${theme}"]`;
  const merged = new Map();
  let rules = 0;
  const visit = (list) => {
    for (const item of list) {
      if (item.kind === "rule" && item.selectors.includes(want)) {
        rules += 1;
        for (const [k, v] of item.declarations) merged.set(k, v);
      } else if (item.kind === "at" && /^@layer\b/.test(item.prelude)) {
        visit(item.children);
      }
    }
  };
  visit(items);
  return { rules, declarations: merged };
}

/** Every @media block, at any depth, with the declarations its rules set. */
export function mediaBlocks(items) {
  const out = [];
  const collect = (list) => {
    const decls = new Map();
    for (const item of list) {
      if (item.kind === "rule") for (const [k, v] of item.declarations) decls.set(k, v);
    }
    return decls;
  };
  const visit = (list) => {
    for (const item of list) {
      if (item.kind !== "at") continue;
      if (/^@media\b/.test(item.prelude)) {
        out.push({ prelude: item.prelude.replace(/\s*:\s*/g, ": "), declarations: collect(item.children) });
      }
      visit(item.children);
    }
  };
  visit(items);
  return out;
}
