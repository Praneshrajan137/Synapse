/**
 * The perceptual grid (ADR-066 section 3.13; tasks 1.1 to 1.4): every cell of
 * `cells.ts`, rendered by the seeded e2e build and measured. Run in CI only, by
 * `.github/workflows/frontend.yml::perceptual-grid` (I-0: no browser on the laptop).
 *
 * A cell's test fails only when the cell could not be produced honestly:
 * - the harness is absent (this is the e2e-mode build, or the cell means nothing);
 * - the page bounced to /login;
 * - the theme did not apply;
 * - a seed or fault was refused;
 * - a fault on Overview did not render its universal state;
 * - the self-test was not caught.
 *
 * What a cell measures is judged by `compare.ts` against the committed baseline.
 * A cell whose test fails writes no record, and the comparator refuses a run that is
 * missing any planned cell.
 */

import { type CDPSession, type Page, expect, test } from "@playwright/test";

import {
  CELLS,
  EXPECTED_STATE_ON_OVERVIEW,
  type GridCell,
  REFLOW_MAX_WIDTH,
  THEME_STORE_KEY,
  THEME_STORE_VERSION,
  type TotalKey,
} from "./cells";
import {
  endMotionSample,
  measureAxe,
  measureReflow,
  measureTargets,
  measureText,
  observedStates,
  startMotionSample,
} from "./measure";
import { shotPath, writeRecord } from "./record";

/** After seeding: long enough for one-shot entrance motion (280 ms today) to finish. */
const SETTLE_MS = 1_200;
/** The idle window for the motion sample. */
const MOTION_SAMPLE_MS = 800;
/** WCAG has no minimum text size; ADR-066 3.4 sets 12 px as the floor. */
const MIN_TEXT_PX = 12;
/** The tallest capture: room for every surface's content, bounded for artifact size. */
const MAX_CAPTURE_HEIGHT = 8_000;
/**
 * The instant every cell's page reads from Date.now() (Playwright's clock; timers still
 * run). Countdowns, relative times and staleness then render the same on every run: one
 * procedure-3 cell measured 7 looping animations where two earlier runs of the same code
 * measured 8, because a row's state changed as wall-clock time passed during the cell
 * (run 46840348141). The fixtures are stamped in 2024, so this is after all of them.
 */
const FROZEN_TIME_MS = Date.UTC(2025, 0, 1, 12, 0, 0);
/** Give up waiting for bounded motion to end after this long, and record that it did not. */
const FINITE_MOTION_DEADLINE_MS = 10_000;
/** The DOM must hold still this long before a cell is measured. */
const DOM_QUIET_MS = 600;
/** Give up waiting for a still DOM after this long, and record that it never settled. */
const DOM_SETTLE_DEADLINE_MS = 15_000;

/**
 * Wait until the DOM's structure and text stop changing: element count plus text length,
 * the same for DOM_QUIET_MS. Animation changes computed styles, not this signature, so a
 * looping pulse cannot hold the wait open. Returns the milliseconds waited, or -1 when the
 * DOM was still changing at the deadline (a live feed). The cell is then measured anyway,
 * and the -1 in its record says it may differ between runs.
 */
async function waitForStableDom(page: Page): Promise<number> {
  const signature = (): Promise<string> =>
    page.evaluate(
      () => `${document.querySelectorAll("*").length}:${document.body.innerText.length}`,
    );
  const started = Date.now();
  let last = await signature();
  let quietSince = Date.now();
  while (Date.now() - started < DOM_SETTLE_DEADLINE_MS) {
    await page.waitForTimeout(150);
    const now = await signature();
    if (now !== last) {
      last = now;
      quietSince = Date.now();
    } else if (Date.now() - quietSince >= DOM_QUIET_MS) {
      return Date.now() - started;
    }
  }
  return -1;
}

/**
 * Wait until every finite animation has finished, so the motion sample sees only what
 * moves at rest. A bounded entrance or the 4.5 s attention pulse is motion with a cause
 * (ADR-066 3.5); counting it as idle made the count depend on how long the cell took to
 * settle. Returns the milliseconds waited, or -1 when one was still playing at the
 * deadline, which the record then shows.
 */
async function waitForFiniteMotion(page: Page): Promise<number> {
  const started = Date.now();
  while (Date.now() - started < FINITE_MOTION_DEADLINE_MS) {
    const playing = await page.evaluate(
      () =>
        document.getAnimations().filter((animation) => {
          const end = animation.effect?.getComputedTiming().endTime;
          return (
            animation.playState === "running" && typeof end === "number" && Number.isFinite(end)
          );
        }).length,
    );
    if (playing === 0) return Date.now() - started;
    await page.waitForTimeout(100);
  }
  return -1;
}

/**
 * Cancel every running animation, so the checks after the motion sample read each
 * element's resting style, as the screenshot (`animations: "disabled"`) already does.
 * Contrast on an element whose opacity is animating depends on the frame axe samples:
 * two runs of one commit measured 1380 and 1387 axe nodes, and every extra node sat on
 * an `.animate-demo-pulse` element (runs 46831296457 and 46834620545). Motion is
 * measured first, so a loop is still counted. Returns how many animations it cancelled.
 */
async function restAnimations(page: Page): Promise<number> {
  return page.evaluate(() => {
    const running = document.getAnimations();
    for (const animation of running) animation.cancel();
    return running.length;
  });
}

/**
 * Screenshot the whole surface. The Shell scrolls inside `<main>`, not the document, so
 * `fullPage` alone captures only the viewport (measured: every run-46807953676 shot was
 * exactly the viewport). After every measurement has run, grow the viewport to the
 * content's height, so the capture shows the surface as a tall window would. Returns the
 * capture height.
 */
async function captureFullHeight(page: Page, cell: GridCell): Promise<number> {
  const contentHeight = await page.evaluate(() => {
    const main = document.querySelector("main");
    const hidden = main === null ? 0 : Math.max(0, main.scrollHeight - main.clientHeight);
    return Math.ceil(document.documentElement.clientHeight + hidden);
  });
  const height = Math.min(MAX_CAPTURE_HEIGHT, Math.max(cell.height, contentHeight));
  if (height !== cell.height) {
    await page.setViewportSize({ width: cell.width, height });
    await page.waitForTimeout(200);
  }
  await page.screenshot({ path: shotPath(cell.id), fullPage: true, animations: "disabled" });
  return height;
}

test.describe.configure({ mode: "parallel" });

for (const cell of CELLS) {
  test(cell.id, async ({ page }) => {
    await runCell(page, cell);
  });
}

async function runCell(page: Page, cell: GridCell): Promise<void> {
  const consoleErrors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error" && consoleErrors.length < 20) {
      consoleErrors.push(message.text().slice(0, 240));
    }
  });
  page.on("pageerror", (error) => {
    if (consoleErrors.length < 20) consoleErrors.push(`pageerror: ${error.message.slice(0, 240)}`);
  });

  await page.setViewportSize({ width: cell.width, height: cell.height });

  if (cell.group === "selftest") {
    await runSelftest(page, cell, consoleErrors);
    return;
  }

  const emulation = cell.emulation;
  if (emulation.kind === "media") {
    await page.emulateMedia({
      ...(emulation.reducedMotion ? { reducedMotion: emulation.reducedMotion } : {}),
      ...(emulation.forcedColors ? { forcedColors: emulation.forcedColors } : {}),
      ...(emulation.contrast ? { contrast: emulation.contrast } : {}),
    });
  }
  let cdp: CDPSession | null = null;
  if (emulation.kind === "vision" || emulation.kind === "throttle") {
    cdp = await page.context().newCDPSession(page);
  }
  if (emulation.kind === "throttle" && cdp !== null) {
    await cdp.send("Network.enable");
    await cdp.send("Network.emulateNetworkConditions", {
      offline: false,
      downloadThroughput: emulation.downloadBps,
      uploadThroughput: emulation.uploadBps,
      latency: emulation.latencyMs,
    });
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: emulation.cpuRate });
  }

  // The session and theme the app reads on boot. Admin sees every surface; a viewer's
  // view of the same routes is a stage-3 cell. The login cell gets NO session: with one,
  // /login redirects to the landing route, so runs 46807953676 and 46818923908 measured
  // Mission Control mid-boot in the login cells, and the two runs disagreed.
  const seedSession = cell.path !== "/login";
  await page.addInitScript(
    ({ key, version, theme, session }) => {
      if (session) {
        sessionStorage.setItem(
          "synapse.session",
          JSON.stringify({
            state: { role: "admin", operatorTokenRef: "e2e-operator" },
            version: 0,
          }),
        );
      }
      localStorage.setItem(key, JSON.stringify({ state: { theme }, version }));
    },
    { key: THEME_STORE_KEY, version: THEME_STORE_VERSION, theme: cell.theme, session: seedSession },
  );

  await page.clock.setFixedTime(FROZEN_TIME_MS);
  const navStarted = Date.now();
  await page.goto(cell.path);
  await expect(page.locator("main").first(), `${cell.id}: no <main> rendered`).toBeVisible();
  const mainVisibleMs = Date.now() - navStarted;

  if (cell.path === "/login") {
    expect(
      new URL(page.url()).pathname,
      `${cell.id}: /login redirected, so the sign-in page was not rendered`,
    ).toBe("/login");
  } else {
    expect(
      page.url(),
      `${cell.id}: bounced to /login, so the surface was not rendered`,
    ).not.toContain("/login");
  }
  expect(
    await harnessReady(page),
    "window.__atlasHarness is absent: the grid must run against the e2e-mode build (pnpm build:e2e)",
  ).toBe(true);
  await expect(page.locator("html"), `${cell.id}: theme not applied`).toHaveAttribute(
    "data-theme",
    cell.theme,
  );

  if (cell.seedScenario !== null) await seedScenario(page, cell.seedScenario);
  if (cell.fault !== null) {
    if (cell.seedScenario === null)
      throw new Error(`${cell.id}: a fault cell needs a seeded scenario`);
    await driveFault(page, cell.seedScenario, cell.fault);
    if (cell.path === "/") {
      const expected = EXPECTED_STATE_ON_OVERVIEW[cell.fault];
      await expect(
        page.locator(`[data-universal-state="${expected}"]`).first(),
        `${cell.id}: the "${expected}" state did not render, so this cell would not show the state it names`,
      ).toBeVisible();
    }
  }
  if (emulation.kind === "vision" && cdp !== null) {
    await cdp.send("Emulation.setEmulatedVisionDeficiency", { type: emulation.type });
  }

  const metrics: Partial<Record<TotalKey, number>> = {};
  const details: Record<string, unknown> = { mainVisibleMs };

  await page.evaluate(async () => {
    await document.fonts?.ready;
  });
  await page.waitForTimeout(SETTLE_MS);
  details.domSettledMs = await waitForStableDom(page);

  // Motion first, in a fixed idle window, before anything else touches the page, and
  // only once the bounded motion has ended.
  details.finiteMotionMs = await waitForFiniteMotion(page);
  if (cell.checks.includes("motion")) {
    await startMotionSample(page);
    await page.waitForTimeout(MOTION_SAMPLE_MS);
    const motion = await endMotionSample(page, MOTION_SAMPLE_MS);
    metrics.infiniteAnimations = motion.infiniteAnimations;
    metrics.idleMovers = motion.idleMovers;
    details.motion = motion;
  }
  details.animationsRested = await restAnimations(page);
  if (cell.checks.includes("axe")) {
    const axe = await measureAxe(page);
    metrics.axeNodes = axe.nodes;
    details.axe = axe;
  }
  if (cell.checks.includes("text")) {
    const text = await measureText(page, MIN_TEXT_PX);
    metrics.smallText = text.count;
    details.text = text;
  }
  if (cell.checks.includes("targets")) {
    const targets = await measureTargets(page);
    metrics.smallTargets = targets.count;
    details.targets = targets;
  }
  if (cell.checks.includes("reflow") && cell.width <= REFLOW_MAX_WIDTH) {
    const reflow = await measureReflow(page);
    metrics.reflowRegions = reflow.regions;
    details.reflow = reflow;
  }

  const states = await observedStates(page);
  const dataTheme = await page.locator("html").getAttribute("data-theme");
  const diagnostics = await harnessDiagnostics(page);
  details.captureHeight = await captureFullHeight(page, cell);

  writeRecord({
    id: cell.id,
    group: cell.group,
    surfaceId: cell.surfaceId,
    path: cell.path,
    theme: cell.theme,
    width: cell.width,
    emulation: emulation.kind === "none" ? "none" : emulation.label,
    finalUrl: page.url(),
    dataTheme,
    observedStates: states,
    metrics,
    details,
    consoleErrors,
    harnessDiagnostics: diagnostics.slice(-12),
  });
}

/** Proves the accessibility check can fail: planted text at about 1.3:1 must be reported. */
async function runSelftest(page: Page, cell: GridCell, consoleErrors: string[]): Promise<void> {
  await page.setContent(
    [
      "<!doctype html>",
      '<html lang="en"><head><title>Perceptual grid self-test</title></head>',
      "<body><main><h1>Perceptual grid self-test</h1>",
      '<p style="color: rgb(119 119 119); background: rgb(136 136 136)">',
      "This sentence is planted at about 1.3 to 1 contrast.</p></main></body></html>",
    ].join(""),
  );
  const axe = await measureAxe(page);
  const caught = axe.violations.some((v) => v.id === "color-contrast");
  writeRecord({
    id: cell.id,
    group: cell.group,
    surfaceId: cell.surfaceId,
    path: cell.path,
    theme: cell.theme,
    width: cell.width,
    emulation: "none",
    finalUrl: page.url(),
    dataTheme: null,
    observedStates: [],
    metrics: {},
    details: { axe, caught },
    consoleErrors,
    harnessDiagnostics: [],
  });
  expect(
    caught,
    "axe did not report the planted low-contrast text, so a zero from this grid would mean nothing",
  ).toBe(true);
}

interface GridHarness {
  seedScenario(id: string): Promise<void>;
  driveFault(id: string, event: string): Promise<void>;
  diagnostics(): readonly string[];
}

async function harnessReady(page: Page): Promise<boolean> {
  return page.evaluate(() => {
    const harness = (window as unknown as { __atlasHarness?: Partial<GridHarness> }).__atlasHarness;
    return typeof harness?.seedScenario === "function" && typeof harness.driveFault === "function";
  });
}

async function seedScenario(page: Page, scenarioId: string): Promise<void> {
  await page.evaluate(async (id) => {
    const harness = (window as unknown as { __atlasHarness: GridHarness }).__atlasHarness;
    await harness.seedScenario(id);
  }, scenarioId);
}

async function driveFault(page: Page, scenarioId: string, event: string): Promise<void> {
  await page.evaluate(
    async ({ id, ev }) => {
      const harness = (window as unknown as { __atlasHarness: GridHarness }).__atlasHarness;
      await harness.driveFault(id, ev);
    },
    { id: scenarioId, ev: event },
  );
}

async function harnessDiagnostics(page: Page): Promise<readonly string[]> {
  return page.evaluate(() => {
    const harness = (window as unknown as { __atlasHarness?: GridHarness }).__atlasHarness;
    return harness ? [...harness.diagnostics()] : [];
  });
}
