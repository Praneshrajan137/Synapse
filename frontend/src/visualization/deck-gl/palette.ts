// Deck.gl colour palette: the one place the map's WebGL layers get colour.
//
// deck.gl accessors take numeric `[r, g, b, a]` tuples, which CSS variables cannot
// be, so the palette is READ from the generated colour roles at call time through
// `@lib/css-tokens` and holds no colour of its own. A missing role throws
// `TokenUnavailableError` instead of falling back to an invented colour (I-7).
// Read it again after `onThemeChange` fires.
//
// Marks are neutral; attention and fault colour only values outside their limits
// (ADR-066 3.7). A store at rest is quiet, never a cheerful green.

import { type ColorRole, readRoleRgb } from "@lib/css-tokens";

export type RGBA = [number, number, number, number];

/** Each mark the map draws, in the colour of its role. */
export interface DeckPalette {
  /** A store at or below the warn threshold. */
  readonly rest: RGBA;
  /** The source end of a route leg with nothing wrong. */
  readonly restLine: RGBA;
  /**
   * The far end of a route leg with nothing wrong: one neutral step stronger, so
   * the direction of travel reads without a hue.
   */
  readonly restLineEnd: RGBA;
  /** A rider. */
  readonly rider: RGBA;
  /** A store whose saturation is above SATURATION_WARN: a person may be needed. */
  readonly attention: RGBA;
  /** A store above SATURATION_RISK, or a route leg that violates freshness. */
  readonly fault: RGBA;
  /** The far end of a route leg that violates freshness. */
  readonly faultLineEnd: RGBA;
  /** Demand density: the heatmap draws this one neutral at rising opacity. */
  readonly heat: RGBA;
}

/** A mark's colour role, and its opacity from 0 to 255. */
export interface DeckMark {
  readonly role: ColorRole;
  readonly alpha: number;
}

export const DECK_MARKS: Readonly<Record<keyof DeckPalette, DeckMark>> = {
  rest: { role: "text-tertiary", alpha: 150 },
  restLine: { role: "text-tertiary", alpha: 120 },
  restLineEnd: { role: "text-secondary", alpha: 170 },
  rider: { role: "text-tertiary", alpha: 220 },
  attention: { role: "attention-base", alpha: 220 },
  fault: { role: "fault-base", alpha: 230 },
  faultLineEnd: { role: "fault-fg", alpha: 210 },
  heat: { role: "text-secondary", alpha: 255 },
};

function markColor(key: keyof DeckPalette): RGBA {
  const { role, alpha } = DECK_MARKS[key];
  const [r, g, b] = readRoleRgb(role);
  return [r, g, b, alpha];
}

/** The palette under the current `<html data-theme>`. Throws if any role is unreadable. */
export function readDeckPalette(): DeckPalette {
  return {
    rest: markColor("rest"),
    restLine: markColor("restLine"),
    restLineEnd: markColor("restLineEnd"),
    rider: markColor("rider"),
    attention: markColor("attention"),
    fault: markColor("fault"),
    faultLineEnd: markColor("faultLineEnd"),
    heat: markColor("heat"),
  };
}

export const SATURATION_WARN = 0.7;
export const SATURATION_RISK = 0.9;

/**
 * Dark-store fill by congestion (saturation in [0, 1]): quiet at rest, attention
 * above SATURATION_WARN, fault above SATURATION_RISK.
 */
export function storeFillColor(saturation: number | undefined, palette: DeckPalette): RGBA {
  const sat = saturation ?? 0;
  if (sat > SATURATION_RISK) return palette.fault;
  if (sat > SATURATION_WARN) return palette.attention;
  return palette.rest;
}

/** The heatmap's opacity at each step of its range, from the least demand to the most. */
export const HEAT_ALPHAS = [40, 80, 120, 160, 200, 240] as const;

const heatRanges = new WeakMap<DeckPalette, RGBA[]>();

/**
 * The heatmap's colour range: the heat mark at each HEAT_ALPHAS opacity. Demand is a
 * quantity, not a fault, so the range never takes a hue. One palette always gets the
 * same array, because HeatmapLayer rebuilds its colour texture whenever `colorRange`
 * is a different object.
 */
export function heatColorRange(palette: DeckPalette): RGBA[] {
  const cached = heatRanges.get(palette);
  if (cached) return cached;
  const [r, g, b] = palette.heat;
  const range = HEAT_ALPHAS.map((alpha): RGBA => [r, g, b, alpha]);
  heatRanges.set(palette, range);
  return range;
}
