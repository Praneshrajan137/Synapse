/**
 * The perceptual grid's cell matrix (ADR-065 section 3.13; tasks 1.1 and 1.2).
 *
 * This file is the SINGLE source of the matrix. The spec runs one test per cell, and
 * the comparator (`compare.ts`) derives the planned count from the same list. It then
 * refuses a run whose collected records are not exactly the planned set (G5:
 * exhaustive and disjoint, asserted rather than assumed).
 *
 * Surfaces derive from the route registry (`src/app/primary-surfaces.ts`), so a
 * surface added or renamed there is added to or renamed in the grid automatically.
 * That file imports only a TYPE from the app's aliases, which Playwright's and
 * tsx's transforms erase, so this relative import pulls no app module graph in.
 *
 * Stage 2 (ADR-065 decision 3) changed the theme ids to light, dark, light-hc and
 * dark-hc and the persisted store to version 1. The stage 1 baseline's `hc` cells
 * have no cell of the same id here, so the comparator reports them gone and the
 * high-contrast cells start counting from the first baseline that includes them.
 */

import { PRIMARY_SURFACES } from "../../src/app/primary-surfaces";

/** Theme ids as `<html data-theme>` carries them (`src/state/theme.store.ts`, ADR-065 decision 3). */
export const THEMES = ["dark", "light", "light-hc", "dark-hc"] as const;
export type GridTheme = (typeof THEMES)[number];

/** The persisted theme store the app reads on boot (zustand `persist`, version 1 since ADR-065). */
export const THEME_STORE_KEY = "synapse.theme";
export const THEME_STORE_VERSION = 1;

/** Viewport widths: WCAG 1.4.10's 320 px reflow width, a tablet, and a laptop. */
export const WIDTHS = [320, 768, 1280] as const;
const HEIGHT_FOR_WIDTH: Readonly<Record<(typeof WIDTHS)[number], number>> = {
  320: 720,
  768: 1024,
  1280: 800,
};

/** Fault events the harness can apply (`spec/effectiveness/harness.ts::FaultEvent`). */
export type GridFault = "offline" | "http-503" | "schema-violation" | "ws-flap";

/** The rendered universal state each fault produces on Mission Control (fault-transition spec). */
export const EXPECTED_STATE_ON_OVERVIEW: Readonly<Record<GridFault, string>> = {
  offline: "offline",
  "http-503": "degraded",
  "schema-violation": "error",
  "ws-flap": "degraded",
};

export type VisionDeficiency = "protanopia" | "deuteranopia" | "tritanopia" | "achromatopsia";

export type Emulation =
  | { readonly kind: "none" }
  | {
      readonly kind: "media";
      readonly label: "reduced-motion" | "forced-colors" | "contrast-more";
      readonly reducedMotion?: "reduce";
      readonly forcedColors?: "active";
      readonly contrast?: "more";
    }
  | { readonly kind: "vision"; readonly label: VisionDeficiency; readonly type: VisionDeficiency }
  | {
      readonly kind: "throttle";
      readonly label: "cpu4-slow-network";
      readonly cpuRate: number;
      readonly downloadBps: number;
      readonly uploadBps: number;
      readonly latencyMs: number;
    };

/** The measurements a cell contributes to the run's totals. */
export type GridCheck = "axe" | "text" | "targets" | "reflow" | "motion" | "timing";

export interface GridCell {
  readonly id: string;
  readonly group: "surface" | "state" | "emulation" | "throttle" | "selftest";
  readonly surfaceId: string;
  readonly path: string;
  readonly theme: GridTheme;
  readonly width: number;
  readonly height: number;
  /** Harness scenario seeded after the page boots; null when nothing is seeded. */
  readonly seedScenario: string | null;
  /** Fault applied after seeding; null for a healthy cell. */
  readonly fault: GridFault | null;
  readonly emulation: Emulation;
  readonly checks: readonly GridCheck[];
}

/**
 * A decision id the harness answers for any detail request (the decision-detail
 * overlay in `harness.ts` builds a contract-valid body for whatever id is asked).
 */
export const GRID_DECISION_ID = "6f1e2d3c-4b5a-4c6d-8e7f-0a1b2c3d4e5f";

/**
 * Which harness scenario seeds each surface's data. HTTP-backed views are served by
 * the MSW handlers for any scenario, so the scenario mostly decides which STREAM
 * channels get a burst. Not seedable today: Markets' pricing and freshness channels
 * (no scenario declares PricingUpdate or FreshnessAlert), which render their honest
 * empty state.
 */
const SEED_FOR_PATH: Readonly<Record<string, string>> = {
  "/": "resilience.firehose-stress",
  "/cockpit": "jtbd.resolve-escalation",
  "/agents": "jtbd.identify-degraded-agent",
  "/twin": "spatial.visualization-correctness",
  "/markets": "spatial.visualization-correctness",
  "/steering": "jtbd.adjust-steering",
};
const DEFAULT_SEED = "jtbd.reconstruct-rationale";

interface GridSurface {
  readonly surfaceId: string;
  readonly path: string;
  readonly seedScenario: string | null;
}

/** Every primary surface, then the routes reached from inside one. */
export const SURFACES: readonly GridSurface[] = [
  ...PRIMARY_SURFACES.map((s) => ({
    surfaceId: s.id,
    path: s.path,
    seedScenario: SEED_FOR_PATH[s.path] ?? DEFAULT_SEED,
  })),
  {
    surfaceId: "decision-detail",
    path: `/decisions/${GRID_DECISION_ID}`,
    seedScenario: DEFAULT_SEED,
  },
  // `?phase=5` opens the replay on its terminal phase, so the capture does not depend
  // on how far an autoplaying timer got.
  {
    surfaceId: "council-replay",
    path: `/council/${GRID_DECISION_ID}?phase=5`,
    seedScenario: DEFAULT_SEED,
  },
  // The sign-in page, rendered with no session (a session makes /login redirect). The
  // harness serves `authenticated` mode, so this is the sign-in form. The id is "sign-in",
  // not "login": the old login cells measured Mission Control mid-boot after a redirect,
  // and a new id keeps those numbers out of the comparison.
  { surfaceId: "sign-in", path: "/login", seedScenario: null },
];

const ALL_CHECKS: readonly GridCheck[] = ["axe", "text", "targets", "reflow", "motion"];

function surfaceCells(): GridCell[] {
  const cells: GridCell[] = [];
  for (const surface of SURFACES) {
    for (const theme of THEMES) {
      for (const width of WIDTHS) {
        cells.push({
          id: `surface--${surface.surfaceId}--${theme}--${width}`,
          group: "surface",
          surfaceId: surface.surfaceId,
          path: surface.path,
          theme,
          width,
          height: HEIGHT_FOR_WIDTH[width],
          seedScenario: surface.seedScenario,
          fault: null,
          emulation: { kind: "none" },
          checks: ALL_CHECKS,
        });
      }
    }
  }
  return cells;
}

/** States with a backing harness fault. Overview uses the fault scenarios' own channels. */
const STATE_FAULTS: ReadonlyArray<{
  readonly surfaceId: string;
  readonly path: string;
  readonly seedScenario: string;
  readonly fault: GridFault;
}> = [
  {
    surfaceId: "mission-control",
    path: "/",
    seedScenario: "resilience.fault.offline-online",
    fault: "offline",
  },
  {
    surfaceId: "mission-control",
    path: "/",
    seedScenario: "resilience.fault.http-503",
    fault: "http-503",
  },
  {
    surfaceId: "mission-control",
    path: "/",
    seedScenario: "resilience.fault.schema-violation",
    fault: "schema-violation",
  },
  {
    surfaceId: "mission-control",
    path: "/",
    seedScenario: "resilience.fault.ws-flap",
    fault: "ws-flap",
  },
  {
    surfaceId: "override-cockpit",
    path: "/cockpit",
    seedScenario: "jtbd.resolve-escalation",
    fault: "offline",
  },
  {
    surfaceId: "override-cockpit",
    path: "/cockpit",
    seedScenario: "jtbd.resolve-escalation",
    fault: "http-503",
  },
];

const STATE_THEMES: readonly GridTheme[] = ["dark", "light"];

function stateCells(): GridCell[] {
  const cells: GridCell[] = [];
  for (const state of STATE_FAULTS) {
    for (const theme of STATE_THEMES) {
      cells.push({
        id: `state--${state.surfaceId}--${state.fault}--${theme}`,
        group: "state",
        surfaceId: state.surfaceId,
        path: state.path,
        theme,
        width: 1280,
        height: HEIGHT_FOR_WIDTH[1280],
        seedScenario: state.seedScenario,
        fault: state.fault,
        emulation: { kind: "none" },
        checks: ALL_CHECKS,
      });
    }
  }
  return cells;
}

const EMULATIONS: readonly Emulation[] = [
  { kind: "media", label: "reduced-motion", reducedMotion: "reduce" },
  { kind: "media", label: "forced-colors", forcedColors: "active" },
  { kind: "media", label: "contrast-more", contrast: "more" },
  { kind: "vision", label: "protanopia", type: "protanopia" },
  { kind: "vision", label: "deuteranopia", type: "deuteranopia" },
  { kind: "vision", label: "tritanopia", type: "tritanopia" },
  { kind: "vision", label: "achromatopsia", type: "achromatopsia" },
];

/**
 * Emulation cells are read mainly as screenshots. A vision simulation changes the
 * rendered pixels and nothing in the DOM, so its axe, text and target numbers would
 * only duplicate the surface cell's. Forced colours and increased contrast change
 * computed styles, so they also run axe. Every emulation counts motion: under reduced
 * motion the expected count is zero.
 */
function checksFor(emulation: Emulation): readonly GridCheck[] {
  if (emulation.kind === "media" && emulation.label !== "reduced-motion") return ["axe", "motion"];
  return ["motion"];
}

function emulationCells(): GridCell[] {
  const cells: GridCell[] = [];
  const targets = [
    { surfaceId: "mission-control", path: "/", seedScenario: SEED_FOR_PATH["/"] ?? DEFAULT_SEED },
    {
      surfaceId: "override-cockpit",
      path: "/cockpit",
      seedScenario: SEED_FOR_PATH["/cockpit"] ?? DEFAULT_SEED,
    },
  ];
  for (const target of targets) {
    for (const emulation of EMULATIONS) {
      if (emulation.kind === "none" || emulation.kind === "throttle") continue;
      for (const theme of STATE_THEMES) {
        cells.push({
          id: `emulation--${target.surfaceId}--${emulation.label}--${theme}`,
          group: "emulation",
          surfaceId: target.surfaceId,
          path: target.path,
          theme,
          width: 1280,
          height: HEIGHT_FOR_WIDTH[1280],
          seedScenario: target.seedScenario,
          fault: null,
          emulation,
          checks: checksFor(emulation),
        });
      }
    }
  }
  return cells;
}

/** The mobile profile of `tests/e2e/mobile-reality.spec.ts`: 4x CPU, ~1.6 Mbit/s, 150 ms. */
const THROTTLE: Emulation = {
  kind: "throttle",
  label: "cpu4-slow-network",
  cpuRate: 4,
  downloadBps: Math.floor((1.6 * 1024 * 1024) / 8),
  uploadBps: Math.floor((750 * 1024) / 8),
  latencyMs: 150,
};

const THROTTLE_CELL: GridCell = {
  id: "throttle--mission-control--dark--320",
  group: "throttle",
  surfaceId: "mission-control",
  path: "/",
  theme: "dark",
  width: 320,
  height: HEIGHT_FOR_WIDTH[320],
  seedScenario: SEED_FOR_PATH["/"] ?? DEFAULT_SEED,
  fault: null,
  emulation: THROTTLE,
  checks: ["motion", "timing"],
};

/**
 * The check that proves the checks can fail: a page with text at about 1.3:1 contrast.
 * The test fails unless axe reports `color-contrast` on it. Excluded from totals.
 */
export const SELFTEST_CELL: GridCell = {
  id: "selftest--planted-low-contrast",
  group: "selftest",
  surfaceId: "selftest",
  path: "about:blank",
  theme: "light",
  width: 1280,
  height: HEIGHT_FOR_WIDTH[1280],
  seedScenario: null,
  fault: null,
  emulation: { kind: "none" },
  checks: ["axe"],
};

export const CELLS: readonly GridCell[] = [
  ...surfaceCells(),
  ...stateCells(),
  ...emulationCells(),
  THROTTLE_CELL,
  SELFTEST_CELL,
];

/** The totals the comparator ratchets. Each may only fall. */
export const TOTAL_KEYS = [
  "axeNodes",
  "smallText",
  "smallTargets",
  "reflowRegions",
  "infiniteAnimations",
  "idleMovers",
] as const;
export type TotalKey = (typeof TOTAL_KEYS)[number];

/** Which check feeds which total. */
export const TOTAL_CHECK: Readonly<Record<TotalKey, GridCheck>> = {
  axeNodes: "axe",
  smallText: "text",
  smallTargets: "targets",
  reflowRegions: "reflow",
  infiniteAnimations: "motion",
  idleMovers: "motion",
};

/** Reflow counts only where WCAG 1.4.10 applies: widths up to 360 CSS px. */
export const REFLOW_MAX_WIDTH = 360;

/**
 * The measurement procedure's version. Bump it whenever HOW a cell is measured changes
 * (settling, what counts, capture). A baseline measured by another procedure is not
 * comparable, so the comparator refuses it and asks for a re-measured baseline, committed
 * from CI. The bump and the new totals both show in the PR diff, which is where an
 * upward reset is reviewed.
 *
 * 1: run 46807953676 (the first baseline).
 * 2: login measured without a session (cell id "sign-in"); every cell waits for a still DOM.
 * 3: after the motion sample, every running animation is cancelled, so axe, text, targets
 *    and reflow read resting styles (two procedure-2 runs of one commit differed by 7 axe
 *    nodes, all on animating elements).
 * 4: the page's clock is fixed at one instant, and the motion sample waits for every finite
 *    animation to end, so neither wall-clock time nor settling time changes a count.
 */
export const GRID_PROCEDURE_VERSION = 4;
