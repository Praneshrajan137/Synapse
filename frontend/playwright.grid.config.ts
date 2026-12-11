import { defineConfig, devices } from "@playwright/test";

/**
 * The perceptual grid (ADR-066 section 3.13): every surface, theme, width, state and
 * emulation in `tests/grid/cells.ts`, rendered and measured. It runs against the
 * seeded e2e-mode build (`dist-e2e/`, served by `pnpm preview:e2e`), whose MSW
 * worker and scripted sockets make every cell reproducible with no live network
 * (FE-INV-054).
 *
 *     pnpm build:e2e && pnpm test:grid && pnpm grid:compare
 *
 * CI only: `.github/workflows/frontend.yml::perceptual-grid` (I-0).
 *
 * Retries stay at 0. A cell that passes only on a second try would hide the flake
 * behind a green result. Unlike the JTBD harness suite, cells share no state, so
 * they run in parallel.
 */

const isCi = !!process.env.CI;
const baseUrlOverride = process.env.PLAYWRIGHT_BASE_URL;
const jsonReport =
  process.env.PLAYWRIGHT_JSON_OUTPUT_NAME ?? "artifacts/test-reports/playwright-grid.json";

export default defineConfig({
  testDir: "./tests/grid",
  testMatch: /grid\.spec\.ts$/,
  globalSetup: "./tests/grid/global-setup.ts",
  fullyParallel: true,
  workers: isCi ? 3 : 1,
  forbidOnly: isCi,
  retries: 0,
  reporter: isCi
    ? [["list"], ["github"], ["json", { outputFile: jsonReport }]]
    : [["list"], ["json", { outputFile: jsonReport }]],
  timeout: 120_000,
  expect: { timeout: 15_000 },
  use: {
    baseURL: baseUrlOverride ?? "http://localhost:3001",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: "off",
  },
  projects: [{ name: "grid-chromium", use: { ...devices["Desktop Chrome"] } }],
  ...(baseUrlOverride
    ? {}
    : {
        webServer: {
          command: "pnpm preview:e2e",
          url: "http://localhost:3001",
          reuseExistingServer: !isCi,
          timeout: 60_000,
        },
      }),
});
