import {
  COLOR_ROLES,
  type ColorRole,
  type Rgb,
  TokenUnavailableError,
  roleVariable,
} from "@lib/css-tokens";
import { afterEach, describe, expect, it } from "vitest";
import {
  DECK_MARKS,
  type DeckPalette,
  HEAT_ALPHAS,
  SATURATION_RISK,
  SATURATION_WARN,
  heatColorRange,
  readDeckPalette,
  storeFillColor,
} from "../palette";

// The map's WebGL palette is read from the generated colour roles (ADR-065 3.2) and
// holds no colour of its own. jsdom loads no stylesheet, so each test sets the roles
// on <html>, each to its own channels, so a mark read from the wrong role shows.

const root = document.documentElement;

function channelsFor(role: ColorRole): Rgb {
  const i = COLOR_ROLES.indexOf(role);
  return [i, 100 + i, 200 + i];
}

function setEveryRole(): void {
  for (const role of COLOR_ROLES) {
    root.style.setProperty(roleVariable(role), channelsFor(role).join(" "));
  }
}

const MARKS = Object.keys(DECK_MARKS) as Array<keyof DeckPalette>;

afterEach(() => {
  root.style.cssText = "";
});

describe("readDeckPalette", () => {
  it("gives every mark its role's channels at the mark's opacity", () => {
    setEveryRole();
    const palette = readDeckPalette();
    for (const mark of MARKS) {
      const { role, alpha } = DECK_MARKS[mark];
      expect(palette[mark], mark).toEqual([...channelsFor(role), alpha]);
    }
  });

  it("keeps marks neutral, with attention and fault only for values outside their limits", () => {
    expect(DECK_MARKS.attention.role.startsWith("attention-")).toBe(true);
    expect(DECK_MARKS.fault.role.startsWith("fault-")).toBe(true);
    expect(DECK_MARKS.faultLineEnd.role.startsWith("fault-")).toBe(true);
    for (const mark of ["rest", "restLine", "restLineEnd", "rider", "heat"] as const) {
      expect(DECK_MARKS[mark].role.startsWith("text-"), mark).toBe(true);
    }
  });

  it("uses opacities deck.gl accepts", () => {
    for (const mark of MARKS) {
      const { alpha } = DECK_MARKS[mark];
      expect(Number.isInteger(alpha) && alpha >= 0 && alpha <= 255, mark).toBe(true);
    }
  });

  it("reads the roles when called, so a palette read after a theme change is the new one", () => {
    setEveryRole();
    const before = readDeckPalette();
    root.style.setProperty(roleVariable("attention-base"), "1 2 3");
    const after = readDeckPalette();
    expect(after.attention).toEqual([1, 2, 3, DECK_MARKS.attention.alpha]);
    expect(after.attention).not.toEqual(before.attention);
  });

  it("fails loudly when a role is missing instead of inventing a colour (I-7)", () => {
    expect(() => readDeckPalette()).toThrow(TokenUnavailableError);
  });
});

describe("storeFillColor: quiet by default", () => {
  it("is the rest mark at rest: a healthy store is not coloured", () => {
    setEveryRole();
    const palette = readDeckPalette();
    expect(storeFillColor(0, palette)).toEqual(palette.rest);
    expect(storeFillColor(undefined, palette)).toEqual(palette.rest);
    expect(storeFillColor(SATURATION_WARN, palette)).toEqual(palette.rest);
  });

  it("asks for attention above the warn threshold", () => {
    setEveryRole();
    const palette = readDeckPalette();
    expect(storeFillColor(SATURATION_WARN + 0.01, palette)).toEqual(palette.attention);
    expect(storeFillColor(SATURATION_RISK, palette)).toEqual(palette.attention);
  });

  it("marks a fault above the risk threshold", () => {
    setEveryRole();
    const palette = readDeckPalette();
    expect(storeFillColor(SATURATION_RISK + 0.01, palette)).toEqual(palette.fault);
    expect(storeFillColor(1, palette)).toEqual(palette.fault);
  });
});

describe("heatColorRange: demand is a quantity, not a fault", () => {
  it("draws every step in the heat mark's neutral channels, more opaque as demand rises", () => {
    setEveryRole();
    const palette = readDeckPalette();
    const range = heatColorRange(palette);
    expect(range.map(([r, g, b]) => [r, g, b])).toEqual(
      HEAT_ALPHAS.map(() => channelsFor(DECK_MARKS.heat.role)),
    );
    const alphas = range.map((step) => step[3]);
    expect(alphas).toEqual([...HEAT_ALPHAS]);
    expect(alphas.every((alpha, i) => i === 0 || alpha > (alphas[i - 1] ?? 255))).toBe(true);
  });

  it("hands deck.gl the same range for the same palette, and a new one for a new palette", () => {
    setEveryRole();
    const palette = readDeckPalette();
    expect(heatColorRange(palette)).toBe(heatColorRange(palette));
    const next = readDeckPalette();
    expect(heatColorRange(next)).not.toBe(heatColorRange(palette));
  });
});
