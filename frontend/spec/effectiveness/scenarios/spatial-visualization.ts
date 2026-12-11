/**
 * Effectiveness_Harness — Spatial_Visualization scenario (FE-WS-2, Req 10).
 *
 * The two Spatial_Visualizations are the deck.gl/MapLibre living map (Mission
 * Control) and the sigma/graphology supply-network graph (Twin Lab). Req 10
 * verifies them in a REAL browser: WebGL init (smoke), chromatic-token encoding
 * against the *resolved* token values (not jsdom), an error-with-retry state on
 * WebGL init failure (never a blank canvas), and a keyboard/SR-reachable
 * non-spatial equivalent plus the loading state while loading.
 *
 * This descriptor is the transport-free single source of truth the spatial
 * `*.spec.ts` real-browser check drives against (design "I. surfaces/spec —
 * spatial WebGL / chromatic checks (Req 10)"). It declares:
 *
 *   - `seed` + `seedSchemaIds` so the harness serves BYTE-IDENTICAL, contract-
 *     accurate geospatial and network-graph fixtures on every run (Req 10.5,
 *     1.3, 2.2) — the fixtures themselves are generated from the bound
 *     Domain_Schemas by the shared fixture factory, not hand-authored here.
 *   - `surfaces` — where each Spatial_Visualization renders, the role=img
 *     canvas label it exposes, and the always-in-DOM non-spatial equivalent
 *     (a `<details>` disclosure) that carries the same data to keyboard and
 *     screen-reader users (Req 10.4).
 *   - `chromaticEncodings` - the colour roles the map's WebGL marks read at
 *     runtime. The deck.gl palette (`visualization/deck-gl/palette.ts`) holds
 *     no colour of its own: it reads these same `--color-*` variables through
 *     `@lib/css-tokens`, so the map and the rest of the Console cannot drift
 *     apart (ADR-066 3.2). The real-browser check asserts each role resolves to
 *     the three sRGB channels that reader accepts, and that the marks for a
 *     value outside its limits differ from the marks at rest (Req 10.2).
 *
 * As with the JTBD and Resilience scenarios, descriptors are validated at
 * module load so a malformed or unbound spatial scenario fails fast rather than
 * surfacing as an opaque E2E failure.
 */

import { hasSchema, type SchemaId } from "../schema-registry";

/** The class of Spatial_Visualization a surface renders. */
export type SpatialKind = "geospatial" | "network-graph";

/**
 * A single Spatial_Visualization the Req 10 check drives against: where it
 * renders, the role=img canvas label it exposes for the WebGL smoke check, and
 * the summary text of its always-in-DOM non-spatial equivalent (Req 10.4).
 */
export interface SpatialSurfaceCheck {
  /** The class of Spatial_Visualization. */
  readonly kind: SpatialKind;
  /** Primary-Surface id (mirrors `@app/primary-surfaces`). */
  readonly surfaceId: string;
  /** react-router path of that Surface. */
  readonly surfacePath: string;
  /**
   * A regex source (JS `RegExp` syntax) matching the `aria-label` of the
   * role=img spatial canvas — the accessible handle the smoke check locates the
   * WebGL surface by without depending on the app's internal DOM structure.
   */
  readonly canvasLabelPattern: string;
  /**
   * The visible summary text of the non-spatial equivalent `<details>`
   * disclosure — always in the DOM, keyboard-operable, SR-reachable (Req 10.4).
   */
  readonly nonSpatialSummaryPattern: string;
}

/**
 * A colour role the spatial WebGL marks read at runtime. `cssVar` is resolved
 * in the real browser (`getComputedStyle`) and must hold three sRGB channels
 * "R G B", the form `readRoleRgb` in `@lib/css-tokens` accepts; the deck.gl
 * palette maps each mark to one of these roles (`DECK_MARKS`).
 */
export interface ChromaticEncodingBinding {
  /** The `--color-*` role variable the WebGL mark reads. */
  readonly cssVar: string;
  /** Whether the role marks a value at rest or one outside its limits. */
  readonly state: "rest" | "outside-limits";
  /** What this role encodes on the map, in plain language. */
  readonly encodes: string;
}

/** A named, reproducible Spatial_Visualization correctness scenario (Req 10). */
export interface SpatialScenario {
  /** Stable id used by the E2E spec and reports. */
  readonly id: string;
  /** Deterministic seed fixing the geo/graph fixtures (Req 10.5, 1.3). */
  readonly seed: number;
  /** Short human title for reports. */
  readonly title: string;
  /** One-sentence description of what the scenario proves. */
  readonly narrative: string;
  /**
   * The Domain_Schema ids whose fixtures the harness seeds — the geospatial
   * (route/demand) and network-graph (topology) shapes the two spatial surfaces
   * consume. Every id must resolve in the shared schema registry (asserted at
   * module load), binding the scenario to contract-accurate fixtures (Req 2.2).
   */
  readonly seedSchemaIds: readonly SchemaId[];
  /** The Spatial_Visualizations this scenario verifies (map + supply graph). */
  readonly surfaces: readonly SpatialSurfaceCheck[];
  /** The Chromatic_Tokens the map's WebGL layers mirror (Req 10.2). */
  readonly chromaticEncodings: readonly ChromaticEncodingBinding[];
}

/**
 * The spatial-visualization correctness scenario (Req 10).
 *
 * Seeds deterministic geospatial fixtures (route plans + demand forecasts the
 * living map plots) and a deterministic network-graph fixture (the supply
 * topology the sigma graph lays out), then drives the two spatial surfaces
 * through the WebGL smoke, chromatic-encoding, error-with-retry, and
 * non-spatial-equivalent checks.
 */
export const SPATIAL_VISUALIZATION: SpatialScenario = {
  id: "spatial.visualization-correctness",
  seed: 100_101,
  title: "Spatial visualization correctness in a real browser",
  narrative:
    "Seed deterministic geospatial (route/demand) and network-graph (topology) fixtures, then verify each Spatial_Visualization initializes WebGL without throwing (smoke), encodes agent/tier/confidence with the same resolved Chromatic_Token values as the rest of the Console, renders the error Universal_State with a retry affordance on WebGL init failure (never a blank canvas), and exposes a keyboard/SR-reachable non-spatial equivalent plus the loading state while loading.",
  // Geospatial: the route arcs + demand heatmap the living map plots. Network-
  // graph: the supply topology the sigma/graphology graph lays out.
  seedSchemaIds: ["RoutePlan", "DemandForecast", "TopologyResponse"],
  surfaces: [
    {
      kind: "geospatial",
      surfaceId: "mission-control",
      surfacePath: "/",
      // CityMap: <div role="img" aria-label="{city} live map">.
      canvasLabelPattern: "live map$",
      // MapDataTable: <summary>Map data as a table (…)</summary>.
      nonSpatialSummaryPattern: "^Map data as a table",
    },
    {
      kind: "network-graph",
      surfaceId: "twin-lab",
      surfacePath: "/twin",
      // SupplyNetworkGraph: <div role="img" aria-label="Supply network: …">.
      canvasLabelPattern: "^Supply network:",
      // SupplyNetworkTable: <summary>Supply network as a table (…)</summary>.
      nonSpatialSummaryPattern: "^Supply network as a table",
    },
  ],
  // The roles of DECK_MARKS in visualization/deck-gl/palette.ts. Marks are
  // neutral; attention and fault colour only a value outside its limits
  // (ADR-066 3.7).
  chromaticEncodings: [
    {
      cssVar: "--color-text-tertiary",
      state: "rest",
      encodes: "a store, a route leg or a rider with nothing wrong",
    },
    {
      cssVar: "--color-text-secondary",
      state: "rest",
      encodes: "the far end of a route leg at rest, and demand density on the heatmap",
    },
    {
      cssVar: "--color-attention-base",
      state: "outside-limits",
      encodes: "a store above 70% saturation: a person may be needed",
    },
    {
      cssVar: "--color-fault-base",
      state: "outside-limits",
      encodes: "a store above 90% saturation, or a route leg that violates freshness",
    },
    {
      cssVar: "--color-fault-fg",
      state: "outside-limits",
      encodes: "the far end of a route leg that violates freshness",
    },
  ],
};

/** Every registered Spatial_Visualization scenario (Req 10). */
export const SPATIAL_SCENARIOS: readonly SpatialScenario[] = [SPATIAL_VISUALIZATION];

// --- Load-time integrity checks (fail fast on a malformed/unbound scenario) ---

{
  const seenIds = new Set<string>();
  for (const s of SPATIAL_SCENARIOS) {
    if (seenIds.has(s.id)) {
      throw new Error(`Duplicate Spatial_Visualization scenario id: ${s.id}`);
    }
    seenIds.add(s.id);

    if (s.seedSchemaIds.length === 0) {
      throw new Error(`Spatial_Visualization scenario ${s.id} declares no seed schema ids`);
    }
    const unbound = s.seedSchemaIds.filter((id) => !hasSchema(id));
    if (unbound.length > 0) {
      throw new Error(
        `Spatial_Visualization scenario ${s.id} references unregistered schema id(s): ${unbound.join(", ")}`,
      );
    }

    if (s.surfaces.length === 0) {
      throw new Error(`Spatial_Visualization scenario ${s.id} declares no spatial surfaces`);
    }
    // Both classes of Spatial_Visualization (map + graph) must be covered so
    // Req 10 is not silently narrowed to a single surface.
    const kinds = new Set(s.surfaces.map((v) => v.kind));
    for (const required of ["geospatial", "network-graph"] as const) {
      if (!kinds.has(required)) {
        throw new Error(
          `Spatial_Visualization scenario ${s.id} is missing a ${required} surface`,
        );
      }
    }

    if (s.chromaticEncodings.length === 0) {
      throw new Error(
        `Spatial_Visualization scenario ${s.id} declares no chromatic encodings to verify`,
      );
    }
    for (const enc of s.chromaticEncodings) {
      if (!/^--color-[a-z0-9-]+$/.test(enc.cssVar)) {
        throw new Error(
          `Spatial_Visualization scenario ${s.id} encoding cssVar must be a --color-* role: ${enc.cssVar}`,
        );
      }
    }
    // A map whose marks outside their limits look like its marks at rest says
    // nothing, so both kinds must be declared for the browser check to compare.
    for (const state of ["rest", "outside-limits"] as const) {
      if (!s.chromaticEncodings.some((enc) => enc.state === state)) {
        throw new Error(
          `Spatial_Visualization scenario ${s.id} declares no "${state}" colour role`,
        );
      }
    }
  }
}

/** The Spatial_Visualization scenario with the given id, or `undefined`. */
export function getSpatialScenario(id: string): SpatialScenario | undefined {
  return SPATIAL_SCENARIOS.find((s) => s.id === id);
}
