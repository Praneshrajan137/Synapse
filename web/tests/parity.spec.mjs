// Stage A and B in a real browser: parity with the native reference, provenance, and every check
// shown failing on its plant (truth session 8). Each plant is a site assembled with one fault
// (scripts/web/assemble.py, PLANTS); a clean build carries none of them.
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { waitingSeen, watchWaiting } from './waiting-watch.mjs';

const ALL = ['constants', 'bootstrap_stream', 'phi', 'golden_decisions', 'bench', 'dry_run_analysis', 'dry_run_replicates'];
const KERNEL_TREE = 'd90187290701bb5b06cf4f920d7604dea938c3f0';
const manifest = (site) => JSON.parse(readFileSync(new URL(`../_sites/${site}/manifest.json`, import.meta.url), 'utf8'));
const CLEAN = manifest('clean');
// The commit the sites were assembled from, read from git, not from the site's own manifest (whose
// commit the page already checks): truth session 8, P7.
const HEAD = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();

// The test server's control port (playwright.config.mjs): the site's port plus one.
const CONTROL = Number(process.env.SYNAPSE_WEB_PORT ?? 8787) + 1;
const OUTSIDE_REPO = ['../planted-outside-1', '..\\planted-outside-2', '%2e%2e/planted-outside-3'];

async function settle(page, site, query = '') {
  await page.goto(`/${site}/parity/${query}`);
  await page.waitForFunction(() => ['done', 'refused', 'error'].includes(document.body.dataset.state), null, {
    timeout: 18 * 60 * 1000,
  });
  return page.evaluate(() => ({ ...document.body.dataset }));
}

async function rows(page) {
  return page.locator('#results tbody tr').evaluateAll((trs) =>
    trs.map((tr) => ({ check: tr.dataset.check, equal: tr.dataset.equal, text: tr.textContent })),
  );
}

test('the clean site: every check equals the native reference bit for bit, on the real commit', async ({ page }) => {
  await watchWaiting(page);
  const state = await settle(page, 'clean');
  expect(state.error ?? '').toBe('');
  expect(state.state).toBe('done');
  expect(state.commit).toBe(HEAD);
  expect(CLEAN.commit).toBe(HEAD);
  expect(state.kernelTree).toBe(KERNEL_TREE);
  const results = await rows(page);
  expect(results.map((r) => r.check)).toEqual(ALL);
  for (const r of results) expect(r.equal, r.text).toBe('true');
  expect(state.verdict).toBe('equal');
  expect(await waitingSeen(page), 'a healthy run never says it is still waiting (F-113)').toBe(0);
});

test('plant "byte": one served byte changed, so the page refuses and names the file', async ({ page }) => {
  const state = await settle(page, 'plant-byte', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('synapse_kernel/release/objective.py');
  // The size is kept, so the blob id refuses it (P7: an appended byte tripped only the size check).
  expect(state.error).toMatch(/git blob id/);
  expect(await rows(page)).toEqual([]);
});

test('plant "vendor": one byte of the NumPy wheel changed, so the browser refuses it by its SRI hash', async ({ page }) => {
  const state = await settle(page, 'plant-vendor', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('vendor/wheels/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl');
  expect(state.error).toContain('NumPy did not load from it');
  // The planted wheel is a valid zip with other bytes, so only the fetch's SRI hash can refuse
  // it: the detail is each engine's fetch failure, never an unpacking error (F-77, measured).
  expect(state.error).toMatch(/Failed to fetch|NetworkError when attempting to fetch resource|Load failed/);
  expect(state.error).not.toMatch(/BadZipFile|CRC|Traceback/);
  expect(await rows(page)).toEqual([]);
});

// The served manifest's own fields that no commit binds: the third-party list and the anchors
// (truth session 8, F-108). Each plant keeps every file and id the commit's, so each passed the
// blob, tree and commit checks before the page took its pins from the lock it checks.
const WHEEL = 'vendor/wheels/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl';

test('plant "vendor-both": the wheel repacked and its manifest entry changed to match, so the page refuses the manifest by the lock it checked', async ({ page }) => {
  const state = await settle(page, 'plant-vendor-both', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('the manifest');
  expect(state.error).toContain(WHEEL);
  expect(state.error).toContain('web/vendor.lock.json');
  // The files and the trees are the commit's, so the page computed the clean site's commit
  // before it refused.
  expect(state.commit).toBe(CLEAN.commit);
  expect(await rows(page)).toEqual([]);
});

test('plant "vendor-manifest": the served manifest lists an unpinned wheel beside the pinned one, so the page refuses it by the lock it checked', async ({ page }) => {
  const state = await settle(page, 'plant-vendor-manifest', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('the manifest');
  expect(state.error).toContain('vendor/wheels/numpy-0.0.0-planted.whl');
  expect(await rows(page)).toEqual([]);
});

test('plant "lock-unloaded": the served groups leave out the lock, so the page refuses and names it', async ({ page }) => {
  const state = await settle(page, 'plant-lock-unloaded', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('web/vendor.lock.json');
  expect(state.error).toContain('not loaded');
  expect(await rows(page)).toEqual([]);
});

test('plant "groups-outside": the served groups list paths outside repo/, so the worker refuses them before fetching any', async ({ page }) => {
  await fetch(`http://127.0.0.1:${CONTROL}/count`, { method: 'POST' });
  const state = await settle(page, 'plant-groups-outside', '?checks=constants');
  const { paths } = await (await fetch(`http://127.0.0.1:${CONTROL}/count`)).json();
  expect(paths.filter((path) => path.includes('planted-outside'))).toEqual([]);
  expect(state.state).toBe('refused');
  for (const path of OUTSIDE_REPO) expect(state.error).toContain(path);
  expect(await rows(page)).toEqual([]);
});

test('plant "anchors": the served manifest names another folder as the kernel and another commit as the confirmatory one, so the page refuses it', async ({ page }) => {
  const state = await settle(page, 'plant-anchors', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('the manifest');
  expect(state.error).toContain('kernel');
  expect(state.error).toContain('synapse_web');
  expect(state.error).toContain('confirmatory_commit');
  expect(await rows(page)).toEqual([]);
});

test('plant "frozen": a frozen file and the manifest changed together, so the commit id changes and the sealed sums refuse', async ({ page }) => {
  const state = await settle(page, 'plant-frozen', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('synapse_kernel/release/objective.py');
  expect(state.error).toContain('SHA256SUMS-W');
  expect(state.commit).toBeTruthy();
  expect(state.commit).not.toBe(CLEAN.commit);
  expect(state.commit).toBe(manifest('plant-frozen').commit);
});

test('plant "ulp": a cost one unit in the last place off, so parity fails at that cost', async ({ page }) => {
  const state = await settle(page, 'plant-ulp', '?checks=constants,dry_run_replicates');
  expect(state.state).toBe('done');
  expect(state.commit).not.toBe(CLEAN.commit);
  expect(state.verdict).toBe('mismatch');
  const results = await rows(page);
  const constants = results.find((r) => r.check === 'constants');
  const replicates = results.find((r) => r.check === 'dry_run_replicates');
  expect(constants.equal).toBe('true');
  expect(replicates.equal).toBe('false');
  expect(replicates.text).toContain('cost');
});

test('plant "reference": the reference one unit in the last place off, so the comparison names it', async ({ page }) => {
  const state = await settle(page, 'plant-reference', '?checks=constants');
  expect(state.state).toBe('done');
  expect(state.verdict).toBe('mismatch');
  const [constants] = await rows(page);
  expect(constants.equal).toBe('false');
  expect(constants.text).toContain('z_world');
});

test('plant "memory": a frozen module changed in memory, so the run-time check refuses', async ({ page }) => {
  const state = await settle(page, 'plant-memory', '?checks=constants');
  expect(state.state).toBe('refused');
  expect(state.error).toContain('synapse_kernel.release.objective.planted_binding was added in memory after import');
});

test('the content security policy is sent on the page and on the worker script', async ({ request }) => {
  for (const path of ['/clean/parity/', '/clean/engine/worker.mjs']) {
    const response = await request.get(path);
    expect(response.status()).toBe(200);
    const csp = response.headers()['content-security-policy'];
    expect(csp, path).toContain("default-src 'none'");
    expect(csp, path).toContain("script-src 'self' 'wasm-unsafe-eval'");
    expect(csp, path).toContain("connect-src 'self'");
    expect(csp, path).not.toContain("'unsafe-eval'");
  }
});
