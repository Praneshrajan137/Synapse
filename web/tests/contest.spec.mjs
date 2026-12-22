// Stage E in a real browser (truth session 8): the contest's reveal, rehearsed on a past beacon
// round. The page verifies the round with the sealed verifier, derives the seed in JavaScript and
// in the simulator, runs the days in the worker and compares every fingerprint d_k with the native
// reference. Each check is shown failing on its plant: a changed reference digest, a changed served
// byte, and a changed verifier, which the engine refuses and the import map's integrity refuses.
import { execFileSync } from 'node:child_process';
import { writeFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { waitingSeen, watchWaiting } from './waiting-watch.mjs';

const LONG = 5 * 60 * 1000;
// The commit the sites were built from, read from git: the page must name it (P7).
const HEAD = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();

async function settle(page, site, states) {
  await page.goto(`/${site}/contest/`);
  await page.waitForFunction((wanted) => wanted.includes(document.body.dataset.state), states, { timeout: LONG });
  return page.evaluate(() => ({ ...document.body.dataset }));
}

test('the clean site verifies the round, agrees on the seed, and matches all 120 days', async ({ page }, info) => {
  await watchWaiting(page);
  const first = await settle(page, 'clean', ['verified', 'mismatch', 'refused', 'error']);
  expect(first.error ?? '').toBe('');
  expect(first.state).toBe('verified');
  expect(first.verified).toBe('true');
  expect(first.seed).toBe('agree');
  expect(first.days).toBe('7');
  expect(first.mismatched).toBe('');
  expect(await page.locator('#seed-js').textContent()).toBe('1928133904864080040');
  expect(first.buildCommit).toBe(HEAD);
  await expect(page.locator('#build-commit')).toContainText(HEAD);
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
  // PREREG-1 section 8's one statistic, after the last day: the authors' exactly, its bootstrap seed
  // derived twice (a rehearsal's numbers, pinned natively in tests/contest/test_statistic.py).
  expect(all.statistic).toBe('equal');
  await expect(page.locator('#stat-same')).toHaveText('Yes, every field, bit for bit');
  await expect(page.locator('#stat-seed-js')).toHaveText('740351101825013946');
  await expect(page.locator('#stat-seed-py')).toHaveText('740351101825013946');
  await expect(page.locator('#stat-estimate')).toContainText('exactly -0.3319099362633163');
  await expect(page.locator('#stat-interval')).toContainText('exactly -0.7254738017265959 to 0.14734343244625406');
  writeFileSync(`test-results/contest-${info.project.name}.json`, JSON.stringify({ engine: info.project.name, seconds_120_days: seconds }));
  expect(await waitingSeen(page), 'a healthy run never says it is still waiting (F-113)').toBe(0);
});

test('a reference digest changed on day 3 is reported at day 3 and nowhere else', async ({ page }) => {
  const result = await settle(page, 'plant-contest-reference', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('mismatch');
  expect(result.mismatched).toBe('3');
  await expect(page.locator('#verdict')).toContainText('Days with a different fingerprint: 3.');
  await expect(page.locator('#day-rows tr[data-equal="false"] td').last()).toContainText('the digest is not');
});

test('a statistic one unit in the last place off is reported at the statistic and nowhere else', async ({ page }) => {
  // The reference's upper end of the interval, one unit in the last place higher; every day is the
  // same. Before the last day there is no statistic, so the first seven days still verify.
  const first = await settle(page, 'plant-contest-statistic', ['verified', 'mismatch', 'refused', 'error']);
  expect(first.error ?? '').toBe('');
  expect(first.state).toBe('verified');
  expect(first.statistic).toBeUndefined();
  await page.locator('#all-days').click();
  await page.waitForFunction(() => document.body.dataset.days === '120' || ['refused', 'error'].includes(document.body.dataset.state), null, {
    timeout: LONG,
  });
  const all = await page.evaluate(() => ({ ...document.body.dataset }));
  expect(all.error ?? '').toBe('');
  expect(all.state).toBe('mismatch');
  expect(all.mismatched).toBe('');
  expect(all.statistic).toBe('different');
  expect(await page.locator('#day-rows tr[data-equal="true"]').count()).toBe(120);
  await expect(page.locator('#stat-same')).toContainText('No: /high: 0.14734343244625406 here, 0.14734343244625409 in the reference');
  await expect(page.locator('#verdict')).toHaveText('Mismatch. The statistic after the last day differs: see below.');
});

test('a changed computation, not a changed reference, is caught from day 0, at the cost', async ({ page }) => {
  // The contest's code changed with its manifest: the page boots, computes, and every day differs,
  // the first one at a cost (each day's cost one unit in the last place higher), the rest through
  // the chain (P7: only a changed reference had been shown).
  const result = await settle(page, 'plant-contest-computation', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.error ?? '').toBe('');
  expect(result.state).toBe('mismatch');
  expect(result.mismatched).toBe('0,1,2,3,4,5,6');
  await expect(page.locator('#day-rows tr[data-equal="false"] td').nth(2)).toContainText('/cost:');
  expect(result.buildCommit).not.toBe(HEAD);
});

test('a changed noble module is refused by the worker, by name, before the page imports it', async ({ page }) => {
  const result = await settle(page, 'plant-noble', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('refused');
  expect(result.error).toContain('vendor/noble-curves/abstract/der.js');
  expect(result.error).toContain('the browser refused it');
  expect(await page.locator('#days').isHidden()).toBe(true);
});

// The page itself must never run a changed noble module, and must refuse it by name (CodeRabbit on
// #167, F-98). It used to import noble's SHA-256 statically, which is loaded before the engine's
// check. Measured on 2026-12-19: Chromium 160, Firefox 162 and WebKit 27.2 each refused the page's
// whole script by the import map's integrity, so the visitor saw "Loading and checking the
// simulator." and no refusal by name. WebKit enforces the map on a static import but not on
// import() (F-76), which is why the page imports noble only after the worker's check. The planted
// module marks the global it runs in.
test('a changed noble hash module is refused by name, and the page never runs it', async ({ page }) => {
  const result = await settle(page, 'plant-noble-hashes', ['verified', 'mismatch', 'refused', 'error']);
  expect(result.state).toBe('refused');
  expect(result.error).toContain('vendor/noble-hashes/sha2.js');
  expect(result.error).toContain('the browser refused it');
  expect(await page.evaluate(() => globalThis.synapsePlantedSha2 ?? null)).toBeNull();
  expect(await page.locator('#days').isHidden()).toBe(true);
});

// The blind words' sums seal the verifier this page runs. A served manifest that leaves either out
// of the page's group passes the blob, tree and commit checks, since the files it does list are the
// commit's, so the page must require the seal itself (CodeRabbit on #167, F-99).
for (const [site, named] of [
  ['plant-blind-unloaded', 'docs/truth/proof/SHA256SUMS-BLIND'],
  ['plant-verifier-unloaded', 'scripts/beacon/confirm_core.mjs'],
]) {
  test(`a manifest that leaves out ${named} is refused by name`, async ({ page }) => {
    const result = await settle(page, site, ['verified', 'mismatch', 'refused', 'error']);
    expect(result.state).toBe('refused');
    expect(result.error).toContain(named);
    expect(await page.locator('#days').isHidden()).toBe(true);
  });
}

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
  // integrity; WebKit 27.2 as Playwright ships it does not, nor a modulepreload link's. There the
  // engine's check above, which refuses the changed verifier before the page would import it, is
  // the only one. Safari is unmeasured: MDN lists it as enforcing the map's integrity from 18
  // (truth session 8, F-85). If this WebKit starts to enforce it, this expectation fails, and the
  // record is to be updated.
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
