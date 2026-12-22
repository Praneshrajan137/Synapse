// Stage G in a real browser (truth session 8): the confirmatory attempt's map, rebuilt from its
// 100 committed parts with the frozen code and compared with the published files, byte for byte.
// The page verifies round 34714612's signature with the stamped verifier, derives two seeds again in
// JavaScript, recomputes both worlds in the worker (synapse_web/proofmap.py) and rebuilds all eight
// files of the map. Each check is shown failing on its plant: a part one unit in the last place
// off, a published map file changed, a changed served byte, a changed noble module, a manifest
// that leaves the seal or the verifier out, and the page's own three checks (a signature that does
// not verify, a recorded seed that is not the one derived here, and a map recomputed from another
// signature; F-119), and a published signature that is not hexadecimal bytes at all (F-122).
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { waitingSeen, watchWaiting } from './waiting-watch.mjs';

const LONG = 8 * 60 * 1000;
const STATES = ['verified', 'mismatch', 'refused', 'error'];
// The commit the sites were built from, read from git: the page must name it (P7).
const HEAD = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();
const FILES = [
  'MAP.md',
  'PROOF.md',
  'SHA256SUMS-MAP',
  'figures/forest-W-d1.svg',
  'figures/forest-W.svg',
  'map.json',
  'per-item-W-d1.csv',
  'per-item-W.csv',
];

async function settle(page, site) {
  await page.goto(`/${site}/proof/`);
  await page.waitForFunction((wanted) => wanted.includes(document.body.dataset.state), STATES, { timeout: LONG });
  return page.evaluate(() => ({ ...document.body.dataset }));
}

test('the clean site verifies the round, derives both seeds and rebuilds all eight files byte for byte', async ({ page }, info) => {
  test.setTimeout(LONG + 60 * 1000);
  await watchWaiting(page);
  const started = Date.now();
  const result = await settle(page, 'clean');
  const seconds = (Date.now() - started) / 1000;
  expect(result.error ?? '').toBe('');
  expect(result.state).toBe('verified');
  expect(result.verified).toBe('true');
  expect(result.seeds).toBe('agree');
  expect(result.files).toBe('8');
  expect(result.mismatched).toBe('');
  expect(result.buildCommit).toBe(HEAD);
  await expect(page.locator('#build-commit')).toContainText(HEAD);
  // F-86: the one sealed file that changed by design is shown, not refused, and bound to the
  // attempt record the same list sealed before the round.
  expect(result.changedByDesign).toBe('docs/truth/proof/map-inputs.json');
  await expect(page.locator('#attempt')).toHaveText(
    '8d6ae8ff07eee40ccbfe75eddd348ce4, whose record (docs/truth/confirm/attempts/8d6ae8ff07eee40ccbfe75eddd348ce4.json, created 2026-12-08T11:22:04Z) is sealed in SHA256SUMS-BLIND',
  );
  // Replicate 0's seed and the bootstrap's, from round 34714612's signature (PREREG-1 sections 5
  // and 7), derived in JavaScript and as the run recorded them; pinned natively in
  // tests/web/test_proofmap.py.
  await expect(page.locator('#seed-js')).toHaveText('3565687583822460204');
  await expect(page.locator('#seed-run')).toHaveText('3565687583822460204');
  await expect(page.locator('#bootstrap-js')).toHaveText('5750896185605433587');
  await expect(page.locator('#bootstrap-run')).toHaveText('5750896185605433587');
  expect(await page.locator('#file-rows tr').evaluateAll((rows) => rows.map((row) => row.dataset.file))).toEqual(FILES);
  expect(await page.locator('#file-rows tr[data-equal="true"]').count()).toBe(8);
  // Substitution 1 (S8-D-07), named on the page: the results record the runner's numpy, the
  // browser runs Pyodide's, and no other field differs.
  await expect(page.locator('#numpy-recorded')).toHaveText('2.4.4');
  await expect(page.locator('#numpy-here')).toHaveText('2.4.6');
  await expect(page.locator('#headline')).toContainText('C1 holds');
  await expect(page.locator('#claim-list li').first()).toContainText('C1 holds on W:');
  const rebuild = Number.parseFloat(await page.locator('#seconds').textContent());
  writeFileSync(`test-results/proof-${info.project.name}.json`, JSON.stringify({ engine: info.project.name, seconds_page: seconds, seconds_rebuild: rebuild }));
  expect(await waitingSeen(page), 'a healthy run never says it is still waiting (F-113)').toBe(0);
});

test('a part one unit in the last place off gets the committed results refused, at the first difference', async ({ page }) => {
  test.setTimeout(LONG + 60 * 1000);
  const result = await settle(page, 'plant-proof-part');
  expect(result.error ?? '').toBe('');
  expect(result.state).toBe('mismatch');
  expect(result.verified).toBe('true');
  expect(result.refused).toBe('8d6ae8ff07eee40ccbfe75eddd348ce4-W.json');
  expect(result.problems).toBe('analysis,parts,rows');
  // The same first difference natively (measured on a planted export, truth session 8, G).
  await expect(page.locator('#verdict')).toContainText(
    '/analysis/cells/L/ablations/surge_today@P/surge/low90: -1.1368683772161603e-15 here, 0.0 in the reference',
  );
  expect(await page.locator('#file-rows tr').count()).toBe(0);
  expect(await page.locator('#claims').isHidden()).toBe(true);
});

test('a published map file changed to say C1 fails is found, and no other file', async ({ page }) => {
  test.setTimeout(LONG + 60 * 1000);
  const result = await settle(page, 'plant-proof-map');
  expect(result.error ?? '').toBe('');
  expect(result.state).toBe('mismatch');
  expect(result.mismatched).toBe('MAP.md');
  expect(result.files).toBe('7');
  await expect(page.locator('#verdict')).toHaveText('Mismatch. Files that differ: MAP.md.');
  await expect(page.locator('#file-rows tr[data-file="MAP.md"] td').first()).toContainText('the first differing byte is at offset');
});

test('a sealed file that does not change by design is still refused by the blind list, with its manifest rebuilt', async ({ page }) => {
  const result = await settle(page, 'plant-proof-blind');
  expect(result.state).toBe('refused');
  expect(result.error).toContain('docs/truth/proof/sentences.json');
  expect(result.error).toContain('that docs/truth/proof/SHA256SUMS-BLIND seals');
  expect(await page.locator('#checks').isHidden()).toBe(true);
});

// The page's own three checks, each shown failing on its plant (F-119, CodeRabbit on #168). The
// first two refuse before the map is asked for, so no file of it is rendered.
test('a signature that does not verify is refused by the stamped verifier, before the map', async ({ page }) => {
  const result = await settle(page, 'plant-proof-signature');
  expect(result.state).toBe('refused');
  expect(result.error).toBe("the round's signature does not verify");
  expect(result.verified).toBe('false');
  await expect(page.locator('#verified')).toHaveText('No');
  expect(await page.locator('#map').isHidden()).toBe(true);
  expect(await page.locator('#file-rows tr').count()).toBe(0);
});

test('a published signature that is not hexadecimal bytes is refused by name, before the map', async ({ page }) => {
  const result = await settle(page, 'plant-proof-signature-hex');
  expect(result.state).toBe('refused');
  expect(result.error).toBe('the published signature is not lowercase hex of even length');
  expect(await page.locator('#map').isHidden()).toBe(true);
  expect(await page.locator('#file-rows tr').count()).toBe(0);
});

test('a recorded seed that is not the one derived here is refused, before the map', async ({ page }) => {
  const result = await settle(page, 'plant-proof-seed');
  expect(result.state).toBe('refused');
  expect(result.error).toBe('JavaScript and the run derive different seeds');
  expect(result.verified).toBe('true');
  expect(result.seeds).toBe('disagree');
  await expect(page.locator('#bootstrap-js')).toHaveText('5750896185605433587');
  await expect(page.locator('#bootstrap-run')).toHaveText('5750896185605433588');
  expect(await page.locator('#map').isHidden()).toBe(true);
  expect(await page.locator('#file-rows tr').count()).toBe(0);
});

test('a map recomputed from a signature other than the one verified is refused', async ({ page }) => {
  test.setTimeout(LONG + 60 * 1000);
  const result = await settle(page, 'plant-proof-substituted');
  expect(result.state).toBe('refused');
  expect(result.error).toBe('the map was recomputed from a signature other than the one verified here');
  expect(result.verified).toBe('true');
  expect(result.seeds).toBe('agree');
  expect(await page.locator('#map').isHidden()).toBe(true);
  expect(await page.locator('#file-rows tr').count()).toBe(0);
});

// The page hashes with noble's sha2.js, and imports the beacon verifier, which the blind words'
// sums seal. A changed noble module is refused by the worker, by name, and never runs in the page
// (F-98); a served manifest that leaves the seal or the verifier out of the page's group is refused
// by name (F-99).
test('a changed noble hash module is refused by name, and the page never runs it', async ({ page }) => {
  const result = await settle(page, 'plant-noble-hashes');
  expect(result.state).toBe('refused');
  expect(result.error).toContain('vendor/noble-hashes/sha2.js');
  expect(result.error).toContain('the browser refused it');
  expect(await page.evaluate(() => globalThis.synapsePlantedSha2 ?? null)).toBeNull();
  expect(await page.locator('#checks').isHidden()).toBe(true);
});

for (const [site, named] of [
  ['plant-blind-unloaded', 'docs/truth/proof/SHA256SUMS-BLIND'],
  ['plant-verifier-unloaded', 'scripts/beacon/confirm_core.mjs'],
]) {
  test(`a manifest that leaves out ${named} is refused by name`, async ({ page }) => {
    const result = await settle(page, site);
    expect(result.state).toBe('refused');
    expect(result.error).toContain(named);
    expect(await page.locator('#checks').isHidden()).toBe(true);
  });
}

test('one changed served byte makes the page refuse before anything is computed', async ({ page }) => {
  const result = await settle(page, 'plant-byte');
  expect(result.state).toBe('refused');
  expect(result.error).toContain('synapse_kernel/release/objective.py');
  expect(await page.locator('#checks').isHidden()).toBe(true);
  expect(await page.locator('#map').isHidden()).toBe(true);
});
