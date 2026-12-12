// Stage C in a real browser: the first load, and each arm's cold and warm simulated day, measured
// in the engine's worker on the named mid laptop (truth session 8). The numbers are recorded in
// test-results/budget-<engine>.json and the record; the test fails if a simulated day takes 3 s
// or more (PLAN 9.1 row 8). Each test starts in a fresh browser context: an empty cache.
import { writeFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const LIMIT_SECONDS = 3;

async function measure(page) {
  await page.goto('/clean/budget/');
  await page.waitForFunction(() => ['done', 'refused', 'error'].includes(document.body.dataset.state), null, {
    timeout: 10 * 60 * 1000,
  });
  const state = await page.evaluate(() => ({ ...document.body.dataset }));
  expect(state.error ?? '').toBe('');
  expect(state.state).toBe('done');
  return JSON.parse(state.result);
}

test('a simulated day takes under 3 s for both arms, cold and warm', async ({ page, browserName, browser }, testInfo) => {
  const record = await measure(page);
  record.browser = { name: browserName, version: browser.version() };
  writeFileSync(`test-results/budget-${browserName}.json`, `${JSON.stringify(record, null, 1)}\n`);
  await testInfo.attach('budget', { body: JSON.stringify(record), contentType: 'application/json' });
  for (const [name, arm] of Object.entries(record.arms)) {
    expect(arm.cold_day_seconds, `${name} cold`).toBeLessThan(LIMIT_SECONDS);
    expect(arm.warm_day_seconds, `${name} warm`).toBeLessThan(LIMIT_SECONDS);
  }
  expect(record.scenario_digest).toBe('92c52f4ef9a0dd09');
});

test('a 4x slower CPU, emulated in Chromium (a stand-in for a slower laptop)', async ({ page, browserName, browser }) => {
  test.skip(browserName !== 'chromium', 'CPU throttling is a Chromium DevTools feature');
  const session = await page.context().newCDPSession(page);
  await session.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const record = await measure(page);
  record.browser = { name: browserName, version: browser.version(), cpu_throttling_rate: 4 };
  writeFileSync('test-results/budget-chromium-throttled-4x.json', `${JSON.stringify(record, null, 1)}\n`);
});
