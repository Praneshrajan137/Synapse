// Stage E in a real browser (truth session 8): the contest's reveal, rehearsed on a past beacon
// round. The page verifies the round with the sealed verifier, derives the seed in JavaScript and
// in the simulator, runs the days in the worker and compares every fingerprint d_k with the native
// reference. Each check is shown failing on its plant: a changed reference digest, a changed served
// byte, and a changed verifier, which the engine refuses and the import map's integrity refuses.
import { writeFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const LONG = 5 * 60 * 1000;

async function settle(page, site, states) {
  await page.goto(`/${site}/contest/`);
  await page.waitForFunction((wanted) => wanted.includes(document.body.dataset.state), states, { timeout: LONG });
  return page.evaluate(() => ({ ...document.body.dataset }));
}

test('the clean site verifies the round, agrees on the seed, and matches all 120 days', async ({ page }, info) => {
  const first = await settle(page, 'clean', ['verified', 'mismatch', 'refused', 'error']);
  expect(first.error ?? '').toBe('');
  expect(first.state).toBe('verified');
  expect(first.verified).toBe('true');
  expect(first.seed).toBe('agree');
  expect(first.days).toBe('7');
  expect(first.mismatched).toBe('');
  expect(await page.locator('#seed-js').textContent()).toBe('1928133904864080040');
  const started = Date.now();
  await page.locator('#all-days').click();
  await page.waitForFunction(() => document.body.dataset.days === '120' || ['mismatch', 'error'].includes(document.body.dataset.state), null, {
    timeout: LONG,
  });
  const seconds = (Date.now() - started) / 1000;
  const all = await page.evaluate(() => ({ ...document.body.dataset }));
  expect(all.error ?? '').toBe('');
  expect(all.state).toBe('verified');
  expect(all.mismatched).toBe('');
  expect(await page.locator('#day-rows tr[data-equal="true"]').count()).toBe(120);
  const lastRow = page.locator('#day-rows tr').last();
  await expect(lastRow.locator('td').first()).toHaveText(/^95a2c81977b3b6f3/);
  writeFileSync(`test-results/contest-${info.project.name}.json`, JSON.stringify({ engine: info.project.name, seconds_120_days: seconds }));
});

test('a reference digest changed on day 3 is reported at day 3 and nowhere else', async ({ page }) => {
  const result = await settle(page, 'plant-contest-reference', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('mismatch');
  expect(result.mismatched).toBe('3');
  await expect(page.locator('#verdict')).toContainText('Days with a different fingerprint: 3.');
  await expect(page.locator('#day-rows tr[data-equal="false"] td').last()).toContainText('the digest is not');
});

test('one changed served byte makes the page refuse before any day runs', async ({ page }) => {
  const result = await settle(page, 'plant-byte', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('refused');
  expect(result.error).toContain('synapse_kernel/release/objective.py');
  expect(await page.locator('#days').isHidden()).toBe(true);
});

test('a changed verifier is refused by the engine, and its import by the integrity the page pins', async ({ page }, info) => {
  const result = await settle(page, 'plant-verifier', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('refused');
  expect(result.error).toContain('scripts/beacon/confirm_core.mjs');
  const imported = await page.evaluate(async () => {
    const url = new URL('../repo/scripts/beacon/confirm_core.mjs', document.baseURI).href;
    try {
      await import(url);
      return 'loaded';
    } catch (error) {
      return `refused: ${error.message}`;
    }
  });
  // Measured in truth session 8 (S8-M-22): Chromium 160 and Firefox 162 enforce an import map's
  // integrity; WebKit 27.2 does not, nor a modulepreload link's. In WebKit the engine's check
  // above, which refuses the changed verifier before the page would import it, is the only one.
  // If WebKit starts to enforce it, this expectation fails, and the record is to be updated.
  expect(imported).toMatch(info.project.name === 'webkit' ? /^loaded$/ : /^refused/);
});

test('on the clean site the same import loads, so the refusal above is the integrity check', async ({ page }) => {
  await settle(page, 'clean', ['verified', 'mismatch', 'refused', 'error']);
  const imported = await page.evaluate(async () => {
    const url = new URL('../repo/scripts/beacon/confirm_core.mjs', document.baseURI).href;
    const module = await import(url);
    return typeof module.verifyRound;
  });
  expect(imported).toBe('function');
});
