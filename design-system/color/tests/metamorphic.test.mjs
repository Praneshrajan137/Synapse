// ============================================================================
// Testing layer 4 - Metamorphic. Theme inversion, colour-vision-deficiency
// simulation and chroma rationing are transforms a property must survive,
// over the four governed themes (Chromatic v3.0.0, ADR-066).
// MR-CLR-003 retired: ADR-066 decision 1 (confidence has no hue axis to advance along).
// ============================================================================
import { describe, it, expect } from "vitest";
import { AGENTS, CONTRAST_PAIRS, INVERSE_THEME, THEMES, THRESHOLDS, TOKENS, color, rendered } from "./_load.mjs";
import { APCA_TARGET } from "./_checks.mjs";
import { wcag, apca } from "../build/contrast.mjs";
import { deltaEOK, simulateCvd, CVD_TYPES } from "../build/cvd.mjs";

describe("MR-CLR-001 - theme inversion preserves legibility", () => {
  it("MR-CLR-001 every pair drawn in a theme and in its opposite polarity is legible in both", () => {
    const failures = [];
    let checked = 0;
    for (const { text, surface, tier, themes } of CONTRAST_PAIRS) {
      for (const theme of themes) {
        const inverse = INVERSE_THEME[theme];
        if (!themes.includes(inverse)) continue;
        checked += 1;
        for (const m of [theme, inverse]) {
          const ratio = wcag(rendered(text, m), rendered(surface, m));
          const lc = Math.abs(apca(rendered(text, m), rendered(surface, m)));
          if (!(ratio >= THRESHOLDS.wcag_text_normal) || !(lc >= APCA_TARGET[tier])) {
            failures.push(`${text} on ${surface}: not legible in ${m} (polarity couple ${theme}/${inverse})`);
          }
        }
      }
    }
    expect(checked, "pair-theme couples under inversion").toBeGreaterThan(0);
    expect([...new Set(failures)]).toEqual([]);
  });

  it("MR-CLR-001 the four themes form two polarity couples", () => {
    for (const theme of THEMES) {
      expect(INVERSE_THEME[INVERSE_THEME[theme]], theme).toBe(theme);
      expect(INVERSE_THEME[theme], theme).not.toBe(theme);
    }
  });
});

describe("MR-CLR-002 - CVD simulation preserves agent distinctness", () => {
  it("MR-CLR-002 agent distinctness survives the deutan, protan and tritan transform in every theme", () => {
    for (const theme of THEMES) {
      const cols = AGENTS.map((a) => rendered(`color.agent.${a}`, theme));
      for (const cvd of CVD_TYPES) {
        const sim = cols.map((c) => simulateCvd(c, cvd));
        let min = Infinity;
        for (let i = 0; i < sim.length; i++) {
          for (let j = i + 1; j < sim.length; j++) min = Math.min(min, deltaEOK(sim[i], sim[j]));
        }
        expect(min, `${theme}/${cvd}`).toBeGreaterThanOrEqual(THRESHOLDS.agent_pair_min_deltaeok_cvd);
      }
    }
  });
});

describe("MR-CLR-004 - degradation (chroma rationing) preserves identity", () => {
  // The process-state grammar (ADR-044): state = chroma factor over the
  // FROZEN identity hue. The transform must never read as a different agent.
  const ration = (c, f) => ({ mode: "oklch", l: c.l, c: c.c * f, h: c.h });

  it("MR-CLR-004 every factor < 1 strictly reduces chroma and leaves L and H untouched, in every theme", () => {
    const factors = ["interrupted", "waiting", "thinking", "debating"].map((n) => TOKENS[`factor.agentstate.${n}`].value);
    for (const theme of THEMES) {
      for (const agent of AGENTS) {
        const identity = color(`color.agent.${agent}`, theme);
        for (const f of factors) {
          const rationed = ration(identity, f);
          expect(rationed.c, `${agent} ${theme} f=${f} chroma`).toBeLessThan(identity.c);
          expect(rationed.l, `${agent} ${theme} f=${f} lightness`).toBe(identity.l);
          expect(Math.abs(rationed.h - identity.h), `${agent} ${theme} f=${f} hue drift`).toBeLessThan(2);
        }
      }
    }
  });

  it("MR-CLR-004 rationing never collapses two agents into the same colour, in every theme", () => {
    // Even at the deepest drain (interrupted) the 8 identities stay pairwise
    // separable; the CVD-grade floor applies because drained chroma
    // approaches the CVD-compressed regime.
    const f = TOKENS["factor.agentstate.interrupted"].value;
    for (const theme of THEMES) {
      const drained = AGENTS.map((a) => ration(color(`color.agent.${a}`, theme), f));
      for (let i = 0; i < drained.length; i++) {
        for (let j = i + 1; j < drained.length; j++) {
          expect(deltaEOK(drained[i], drained[j]), `${AGENTS[i]}/${AGENTS[j]} ${theme} drained`).toBeGreaterThanOrEqual(
            THRESHOLDS.agent_pair_min_deltaeok_cvd,
          );
        }
      }
    }
  });
});
