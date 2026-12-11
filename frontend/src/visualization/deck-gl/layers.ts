import { HeatmapLayer } from "@deck.gl/aggregation-layers";
import { ArcLayer, IconLayer, ScatterplotLayer } from "@deck.gl/layers";
import type { RoutePlan } from "@domain/route-plan";
import { type DeckPalette, heatColorRange, storeFillColor } from "./palette";

// Deck.gl layer factories. Pure constructors: the surface assembles what it needs
// from the firehose store, and no I/O happens here (FE-INV-020). Every colour comes
// from the palette the caller read under the current theme (./palette). Each colour
// accessor names that palette as its update trigger, so a palette read after a
// theme change repaints the marks without new data.

export interface StorePoint {
  readonly id: string;
  readonly lat: number;
  readonly lon: number;
  readonly orders_per_min?: number;
  readonly saturation?: number;
}

export function storeLayer(stores: ReadonlyArray<StorePoint>, palette: DeckPalette) {
  return new ScatterplotLayer<StorePoint>({
    id: "dark-stores",
    data: stores as StorePoint[],
    pickable: true,
    radiusUnits: "pixels",
    getPosition: (s) => [s.lon, s.lat],
    getRadius: (s) => 4 + Math.min(14, (s.orders_per_min ?? 0) * 0.5),
    // Neutral at rest; attention and fault colour only a saturation past its limit.
    getFillColor: (s) => storeFillColor(s.saturation, palette),
    updateTriggers: { getFillColor: palette },
  });
}

export function routeArcLayer(routes: ReadonlyArray<RoutePlan>, palette: DeckPalette) {
  const arcs = routes.flatMap((route) => {
    const stops = route.stops as ReadonlyArray<Record<string, unknown>>;
    if (stops.length < 2) return [];
    return stops.slice(1).map((stop, idx) => {
      const prev = stops[idx];
      return {
        id: `${route.route_id}-${idx}`,
        source: [Number(prev?.lon ?? 0), Number(prev?.lat ?? 0)],
        target: [Number(stop.lon ?? 0), Number(stop.lat ?? 0)],
        riskColor: (route.freshness_violations ?? 0) > 0 ? 1 : 0,
      };
    });
  });
  return new ArcLayer<{
    id: string;
    source: [number, number];
    target: [number, number];
    riskColor: number;
  }>({
    id: "route-arcs",
    data: arcs,
    getSourcePosition: (d) => d.source,
    getTargetPosition: (d) => d.target,
    // A leg with nothing wrong is neutral, one step stronger at its far end so the
    // direction of travel reads without a hue. Only a freshness violation is a fault.
    getSourceColor: (d) => (d.riskColor ? palette.fault : palette.restLine),
    getTargetColor: (d) => (d.riskColor ? palette.faultLineEnd : palette.restLineEnd),
    getWidth: (d) => (d.riskColor ? 2.5 : 1.5),
    updateTriggers: { getSourceColor: palette, getTargetColor: palette },
  });
}

export interface RiderPoint {
  readonly id: string;
  readonly lat: number;
  readonly lon: number;
}

const RIDER_ICON_ATLAS = {
  rider: { x: 0, y: 0, width: 32, height: 32, mask: true },
};

export function riderLayer(riders: ReadonlyArray<RiderPoint>, palette: DeckPalette) {
  return new IconLayer<RiderPoint>({
    id: "riders",
    data: riders as RiderPoint[],
    iconAtlas: "/icons/rider.png", // P4 may swap to inline SVG
    iconMapping: RIDER_ICON_ATLAS,
    getIcon: () => "rider",
    sizeUnits: "pixels",
    getSize: 18,
    getPosition: (r) => [r.lon, r.lat],
    getColor: palette.rider,
  });
}

export interface DemandPoint {
  readonly lat: number;
  readonly lon: number;
  readonly weight: number;
}

export function demandHeatmapLayer(points: ReadonlyArray<DemandPoint>, palette: DeckPalette) {
  return new HeatmapLayer<DemandPoint>({
    id: "demand-heatmap",
    data: points as DemandPoint[],
    getPosition: (p) => [p.lon, p.lat],
    getWeight: (p) => p.weight,
    radiusPixels: 60,
    intensity: 1.2,
    threshold: 0.05,
    // Demand is a quantity, not a fault: one neutral at rising opacity in place of
    // deck.gl's default yellow-to-red range (ADR-066 3.7).
    colorRange: heatColorRange(palette),
  });
}
