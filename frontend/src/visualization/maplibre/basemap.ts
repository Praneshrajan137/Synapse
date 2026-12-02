// MapLibre GL set-up for the self-hosted basemap (FE-INV-020, FE-INV-024): the
// tile worker's URL and the PMTiles protocol, registered once per page before
// the first Map is constructed. Idempotent. Also the basemap style, coloured from
// the generated colour roles.

import { type ColorRole, hexColor, readRoleRgb } from "@lib/css-tokens";
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";

let prepared = false;

/**
 * Process-wide MapLibre set-up; call it before constructing a Map.
 *
 * maplibre-gl v6 is ESM-only and, inside a bundler's module graph, cannot find
 * its own worker, so a bundled app must call `setWorkerUrl` once before the
 * first Map exists (v5 to v6 migration guide). `?worker&url` is the Vite form
 * maplibre's installation guide prescribes: Vite bundles the worker entry, and
 * anything it imports, into one hashed asset
 * (`assets/maplibre-gl-worker-[hash].js`) and returns that asset's URL.
 *
 * Without it nothing fails loudly: the map, its controls and the deck.gl
 * overlay all mount, but no vector tile is ever decoded, because the worker
 * that decodes them never starts. `tests/e2e/map-worker.spec.ts` observes it.
 */
export function prepareMapLibre(): void {
  if (prepared) return;
  maplibregl.setWorkerUrl(workerUrl);
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  prepared = true;
}

/**
 * The colour role each basemap layer paints with. The map is a neutral ground for
 * the marks drawn over it, so every layer takes a surface or border role. Water is
 * sunken, a step darker than land, so the coastline reads as depth.
 */
export const BASEMAP_ROLE = {
  background: "surface-canvas",
  land: "surface-panel",
  water: "surface-sunken",
  roads: "border-subtle",
  buildings: "surface-raised",
} as const satisfies Readonly<Record<string, ColorRole>>;

export type BasemapLayer = keyof typeof BASEMAP_ROLE;

function layerColor(layer: BasemapLayer): string {
  return hexColor(readRoleRgb(BASEMAP_ROLE[layer]));
}

/**
 * The self-hosted Protomaps style under the current `<html data-theme>`.
 *
 * MapLibre's style spec takes colour strings in its paint JSON and cannot read CSS
 * variables, so each layer's role is read now and written as hex. Build the style
 * again, and hand it to `map.setStyle`, after `onThemeChange` fires. A role that
 * cannot be read throws `TokenUnavailableError`, so the map never paints a colour no
 * theme declared.
 */
export function buildBasemapStyle(tilesUrl: string): maplibregl.StyleSpecification {
  return {
    version: 8,
    sources: {
      synapse_tiles: {
        type: "vector",
        url: `pmtiles://${tilesUrl}`,
      },
    },
    glyphs: "https://protomaps.github.io/basemaps-assets/fonts/{fontstack}/{range}.pbf",
    layers: [
      {
        id: "background",
        type: "background",
        paint: { "background-color": layerColor("background") },
      },
      {
        id: "land",
        type: "fill",
        source: "synapse_tiles",
        "source-layer": "earth",
        paint: { "fill-color": layerColor("land") },
      },
      {
        id: "water",
        type: "fill",
        source: "synapse_tiles",
        "source-layer": "water",
        paint: { "fill-color": layerColor("water") },
      },
      {
        id: "roads",
        type: "line",
        source: "synapse_tiles",
        "source-layer": "roads",
        paint: {
          "line-color": layerColor("roads"),
          "line-width": 0.5,
        },
      },
      {
        id: "buildings",
        type: "fill",
        source: "synapse_tiles",
        "source-layer": "buildings",
        paint: { "fill-color": layerColor("buildings"), "fill-opacity": 0.4 },
      },
    ],
  } as unknown as maplibregl.StyleSpecification;
}
