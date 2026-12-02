// ============================================================================
// The palette checks of the Chromatic suite, written once.
//
// Each check takes a palette { oklch(path, theme), rendered(path, theme) } and
// returns the failures it finds as sentences: an empty array when the law
// holds. The SDD layer runs them on the committed palette. The mutation layer
// runs the SAME functions on corrupted palettes, so a surviving mutant shows
// that the invariant itself has no teeth, not a copy of it.
// ============================================================================
import fc from "fast-check";
import { converter } from "culori";
import { wcag, apca } from "../build/contrast.mjs";
import { deltaEOK, hueDistance, simulateCvd, CVD_TYPES } from "../build/cvd.mjs";
import {
  AGENTS,
  CONTRAST_PAIRS,
  DISTINCT_ROLES,
  FROZEN_AGENT_HUES,
  HC_THEMES,
  NON_TEXT_PAIRS,
  SURFACES,
  TEXT_ROLES,
  THEMES,
  THRESHOLDS,
  color,
  rendered,
} from "./_load.mjs";

export const VISIONS = Object.freeze(["normal", ...CVD_TYPES]);
export const APCA_TARGET = Object.freeze({
  primary: THRESHOLDS.apca_primary_lc,
  secondary: THRESHOLDS.apca_secondary_lc,
  tertiary: THRESHOLDS.apca_tertiary_lc,
});

const fmt = (x, digits = 2) => (Number.isFinite(x) ? x.toFixed(digits) : String(x));
const seen = (c, vision) => (vision === "normal" ? c : simulateCvd(c, vision));
const pairsOf = (n) => {
  const out = [];
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) out.push([i, j]);
  return out;
};

/** The committed palette. */
export const PALETTE = Object.freeze({ oklch: color, rendered });

const toRgb = converter("rgb");
const to8bit = (v) => Math.round(Math.min(1, Math.max(0, v)) * 255) / 255;

/**
 * The committed palette with some roles edited in OKLCH. An edited role is
 * painted from its edit, quantised to 8 bits as the console would paint it.
 * edits: { [path]: (oklch, theme) => oklch }
 */
export function mutate(edits) {
  const oklch = (path, theme) => {
    const base = color(path, theme);
    return edits[path] ? { mode: "oklch", ...edits[path](base, theme) } : base;
  };
  const paint = (path, theme) => {
    if (!edits[path]) return rendered(path, theme);
    const c = toRgb(oklch(path, theme));
    return { mode: "rgb", r: to8bit(c.r), g: to8bit(c.g), b: to8bit(c.b) };
  };
  return { oklch, rendered: paint };
}

/** Every (pair, theme) the pair is drawn in. */
export const pairThemes = (pairs) => pairs.flatMap((p) => p.themes.map((theme) => ({ ...p, theme })));

// INV-CLR-002 / 021
export function wcagFailures(palette, pairs = CONTRAST_PAIRS) {
  const out = [];
  for (const { text, surface, theme } of pairThemes(pairs)) {
    const ratio = wcag(palette.rendered(text, theme), palette.rendered(surface, theme));
    if (!(ratio >= THRESHOLDS.wcag_text_normal)) {
      out.push(`${text} on ${surface} (${theme}): WCAG ${fmt(ratio)}:1 < ${THRESHOLDS.wcag_text_normal}:1`);
    }
  }
  return out;
}

// INV-CLR-003 / 022
export function apcaFailures(palette, pairs = CONTRAST_PAIRS) {
  const out = [];
  for (const { text, surface, tier, theme } of pairThemes(pairs)) {
    const lc = Math.abs(apca(palette.rendered(text, theme), palette.rendered(surface, theme)));
    if (!(lc >= APCA_TARGET[tier])) {
      out.push(`${text} on ${surface} (${theme}): APCA Lc ${fmt(lc, 1)} < ${APCA_TARGET[tier]} (${tier})`);
    }
  }
  return out;
}

// INV-CLR-026
export function hcTextFailures(palette) {
  const out = [];
  for (const theme of HC_THEMES) {
    for (const t of TEXT_ROLES) {
      for (const s of SURFACES) {
        const text = `color.text.${t}`;
        const surface = `color.surface.${s}`;
        const ratio = wcag(palette.rendered(text, theme), palette.rendered(surface, theme));
        if (!(ratio >= THRESHOLDS.wcag_text_hc)) {
          out.push(`${text} on ${surface} (${theme}): WCAG ${fmt(ratio)}:1 < ${THRESHOLDS.wcag_text_hc}:1`);
        }
      }
    }
  }
  return out;
}

// INV-CLR-027
export function nonTextFailures(palette, pairs = NON_TEXT_PAIRS) {
  const out = [];
  for (const { mark, surface, theme } of pairThemes(pairs)) {
    const ratio = wcag(palette.rendered(mark, theme), palette.rendered(surface, theme));
    if (!(ratio >= THRESHOLDS.wcag_ui_component)) {
      out.push(`${mark} against ${surface} (${theme}): ${fmt(ratio)}:1 < ${THRESHOLDS.wcag_ui_component}:1`);
    }
  }
  return out;
}

// INV-CLR-004
export function agentFailures(palette) {
  const out = [];
  for (const theme of THEMES) {
    const paths = AGENTS.map((a) => `color.agent.${a}`);
    for (const [i, j] of pairsOf(paths.length)) {
      const label = `${AGENTS[i]}/${AGENTS[j]} (${theme})`;
      const dh = hueDistance(palette.oklch(paths[i], theme).h, palette.oklch(paths[j], theme).h);
      if (!(dh >= THRESHOLDS.agent_pair_min_hue_deg)) {
        out.push(`${label}: hue distance ${fmt(dh, 1)} deg < ${THRESHOLDS.agent_pair_min_hue_deg}`);
      }
      const de = deltaEOK(palette.rendered(paths[i], theme), palette.rendered(paths[j], theme));
      if (!(de >= THRESHOLDS.agent_pair_min_deltaeok)) {
        out.push(`${label}: deltaEOK ${fmt(de, 4)} < ${THRESHOLDS.agent_pair_min_deltaeok}`);
      }
    }
  }
  return out;
}

// INV-CLR-005 / 023
export function agentCvdFailures(palette) {
  const out = [];
  for (const theme of THEMES) {
    for (const cvd of CVD_TYPES) {
      const sim = AGENTS.map((a) => simulateCvd(palette.rendered(`color.agent.${a}`, theme), cvd));
      for (const [i, j] of pairsOf(sim.length)) {
        const de = deltaEOK(sim[i], sim[j]);
        if (!(de >= THRESHOLDS.agent_pair_min_deltaeok_cvd)) {
          out.push(
            `${AGENTS[i]}/${AGENTS[j]} (${theme}, ${cvd}): deltaEOK ${fmt(de, 4)} < ${THRESHOLDS.agent_pair_min_deltaeok_cvd}`,
          );
        }
      }
    }
  }
  return out;
}

// INV-CLR-006 / 020
export function tierFailures(palette) {
  const out = [];
  for (const theme of THEMES) {
    const tiers = [1, 2, 3, 4].map((n) => palette.oklch(`color.tier.${n}`, theme));
    for (let i = 0; i < 3; i++) {
      if (!(tiers[i].l > tiers[i + 1].l)) {
        out.push(`color.tier.${i + 1} (L ${tiers[i].l}) is not lighter than color.tier.${i + 2} (L ${tiers[i + 1].l}) (${theme})`);
      }
    }
    tiers.forEach((t, i) => {
      if (!(t.c <= THRESHOLDS.tier_max_chroma)) {
        out.push(`color.tier.${i + 1} chroma ${t.c} > ${THRESHOLDS.tier_max_chroma}: a tier carries no hue (${theme})`);
      }
    });
  }
  return out;
}

// INV-CLR-014 (visions = ["normal"]), 015 (visions = CVD_TYPES), 024 (both)
export function roleFailures(palette, visions = VISIONS) {
  const out = [];
  for (const theme of THEMES) {
    for (const vision of visions) {
      const floor = vision === "normal" ? THRESHOLDS.semantic_min_deltaeok : THRESHOLDS.semantic_min_deltaeok_cvd;
      const cols = DISTINCT_ROLES.map((p) => seen(palette.rendered(p, theme), vision));
      for (const [i, j] of pairsOf(cols.length)) {
        const de = deltaEOK(cols[i], cols[j]);
        if (!(de >= floor)) {
          out.push(`${DISTINCT_ROLES[i]}/${DISTINCT_ROLES[j]} (${theme}, ${vision}): deltaEOK ${fmt(de, 4)} < ${floor}`);
        }
      }
    }
  }
  return out;
}

// INV-CLR-016
export function drainFailures(palette) {
  const out = [];
  for (const theme of THEMES) {
    const degraded = palette.oklch("color.degraded.base", theme).c;
    if (!(degraded <= THRESHOLDS.degraded_max_chroma)) {
      out.push(`color.degraded.base chroma ${degraded} > ${THRESHOLDS.degraded_max_chroma} (${theme})`);
    }
    for (const role of ["interactive", "attention", "fault", "verified"]) {
      const full = palette.oklch(`color.${role}.base`, theme).c;
      if (!(degraded <= full - THRESHOLDS.degraded_min_chroma_gap)) {
        out.push(
          `color.degraded.base chroma ${degraded} is not ${THRESHOLDS.degraded_min_chroma_gap} below color.${role}.base (${full}) (${theme})`,
        );
      }
    }
  }
  return out;
}

// INV-CLR-028
export function frozenHueFailures(palette) {
  const out = [];
  for (const agent of AGENTS) {
    const frozen = FROZEN_AGENT_HUES[agent];
    if (!Number.isFinite(frozen)) {
      out.push(`${agent}: no frozen hue in color-system.spec.yml frozen_agent_hues`);
      continue;
    }
    for (const theme of THEMES) {
      const h = palette.oklch(`color.agent.${agent}`, theme).h;
      const drift = hueDistance(h, frozen);
      if (!(drift < THRESHOLDS.agent_max_hue_drift_deg)) {
        out.push(`color.agent.${agent} hue ${h} is ${fmt(drift, 1)} deg from its frozen ${frozen} (${theme})`);
      }
    }
  }
  return out;
}

/** Every palette law of the suite, for "a mutation fails the colour suite". */
export function suiteFailures(palette) {
  return [
    ...wcagFailures(palette),
    ...apcaFailures(palette),
    ...hcTextFailures(palette),
    ...nonTextFailures(palette),
    ...agentFailures(palette),
    ...agentCvdFailures(palette),
    ...tierFailures(palette),
    ...roleFailures(palette),
    ...drainFailures(palette),
    ...frozenHueFailures(palette),
  ];
}

// --- confidence (INV-CLR-029) -------------------------------------------------

export const ROLE_NAMES = Object.freeze(["attention", "neutral", "unknown"]);
export const ZONE_NAMES = Object.freeze(["low", "escalation", "autonomous"]);

/** The largest double below a positive x. */
export function justBelow(x) {
  const f = new Float64Array([x]);
  new BigUint64Array(f.buffer)[0] -= 1n;
  return f[0];
}

const GATE = THRESHOLDS.confidence_gate_high;

/** The step law of ADR-065 decision 1, as three fast-check properties of `role`. */
export function confidenceStep(role) {
  return {
    below: fc.property(fc.double({ min: 0, max: GATE, maxExcluded: true, noNaN: true }), (v) => role(v) === "attention"),
    atOrAbove: fc.property(fc.double({ min: GATE, max: 1, noNaN: true }), (v) => role(v) === "neutral"),
    notFinite: fc.property(
      fc.constantFrom(Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY),
      (v) => role(v) === "unknown",
    ),
  };
}

/** Run parameters that always include the edges of each side of the gate. */
export const STEP_RUNS = Object.freeze({
  below: { numRuns: 200, examples: [[0], [0.5], [THRESHOLDS.confidence_gate_low], [justBelow(GATE)]] },
  atOrAbove: { numRuns: 200, examples: [[GATE], [0.86], [1]] },
  notFinite: { numRuns: 100, examples: [[Number.NaN], [Number.POSITIVE_INFINITY], [Number.NEGATIVE_INFINITY]] },
});
