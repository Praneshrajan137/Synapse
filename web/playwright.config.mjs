// The site's browser tests, in the three engines (truth session 8).
//
// The sites under test are assembled from git by `python -m scripts.web.assemble --test-sites
// web/_sites --vendor web/_vendor` (the clean site and every plant) and served by
// scripts/web/serve.py, which applies each site's own _headers. Parity is never retried: a check
// that passes on a second try has not passed.
import { defineConfig, devices } from '@playwright/test';

const python = process.env.SYNAPSE_PYTHON ?? 'python';
const port = Number(process.env.SYNAPSE_WEB_PORT ?? 8787);

export default defineConfig({
  testDir: './tests',
  timeout: 20 * 60 * 1000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['json', { outputFile: 'test-results/report.json' }]],
  use: {
    baseURL: `http://127.0.0.1:${port}`,
    serviceWorkers: 'block',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  webServer: {
    command: `${python} -m scripts.web.serve --sites web/_sites --port ${port} --control ${port + 1} --foreign ${port + 2}`,
    cwd: '..',
    url: `http://127.0.0.1:${port}/clean/index.html`,
    // Never reuse a server already on the port: it may serve another worktree's sites (truth
    // session 8: two runs on one port tested the wrong build). A taken port fails loudly.
    reuseExistingServer: false,
    timeout: 60_000,
  },
});
