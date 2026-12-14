// The site's browser tests, in the three engines (truth session 8).
//
// The sites under test are assembled from git by `python -m scripts.web.assemble --test-sites
// web/_sites --vendor web/_vendor` (the clean site and every plant) and served by
// scripts/web/serve.py, which applies each site's own _headers. A second server serves the same
// sites with the content security policy removed: the privacy test must show its request counter
// catching a planted fetch that a CSP would otherwise have stopped. Parity is never retried: a
// check that passes on a second try has not passed.
import { defineConfig, devices } from '@playwright/test';

const python = process.env.SYNAPSE_PYTHON ?? 'python';
const port = Number(process.env.SYNAPSE_WEB_PORT ?? 8787);
const serve = (first, flags = '') =>
  `${python} -m scripts.web.serve --sites web/_sites --port ${first} --control ${first + 1} --foreign ${first + 2} ${flags}`.trim();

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
  // Never reuse a server already on a port: it may serve another worktree's sites (truth session
  // 8: two runs on one port tested the wrong build). A taken port fails loudly.
  webServer: [
    {
      command: serve(port),
      cwd: '..',
      url: `http://127.0.0.1:${port}/clean/index.html`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: serve(port + 10, '--no-csp'),
      cwd: '..',
      url: `http://127.0.0.1:${port + 10}/clean/index.html`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
