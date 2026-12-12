// Stage D in a real browser (truth session 8): Play is playable by keyboard alone, and once it
// reports ready, not one request leaves the page or its worker. The request counter is the test
// server's own (scripts/web/serve.py), so it sees the worker's requests in every engine, whatever
// Playwright's events report. It is shown catching planted requests with the CSP off, on a second
// server, since with the CSP on a planted request to another origin is refused before any counter
// could see it; with the CSP on, the test shows that refusal too.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const PORT = Number(process.env.SYNAPSE_WEB_PORT ?? 8787);
const STRICT = { site: PORT, control: PORT + 1, foreign: PORT + 2 };
const OPEN = { site: PORT + 10, control: PORT + 11, foreign: PORT + 12 };

async function counter(port, method = 'GET') {
  const response = await fetch(`http://127.0.0.1:${port}/count`, { method });
  return response.json();
}

async function ready(page, url) {
  await page.goto(url);
  await page.waitForFunction(() => ['ready', 'refused', 'error'].includes(document.body.dataset.state), null, {
    timeout: 3 * 60 * 1000,
  });
  expect(await page.evaluate(() => document.body.dataset.error ?? '')).toBe('');
  expect(await page.evaluate(() => document.body.dataset.state)).toBe('ready');
}

async function playOneDayByKeyboard(page) {
  for (let i = 0; i < 30; i += 1) {
    if (await page.evaluate(() => document.activeElement?.id === 'start')) break;
    await page.keyboard.press('Tab');
  }
  expect(await page.evaluate(() => document.activeElement?.id)).toBe('start');
  await page.keyboard.press('Enter');
  for (let n = 1; n <= 4; n += 1) {
    await page.waitForFunction(
      (k) =>
        document.body.dataset.state === 'error' ||
        (document.body.dataset.decision === String(k) && document.activeElement?.tagName === 'INPUT'),
      n,
      { timeout: 3 * 60 * 1000 },
    );
    expect(await page.evaluate(() => document.body.dataset.error ?? '')).toBe('');
    const inputs = await page.locator('#order-rows input').count();
    expect(inputs).toBe(2);
    for (let i = 0; i < inputs; i += 1) {
      await page.keyboard.type(String(4 + 3 * i));
      if (i < inputs - 1) await page.keyboard.press('Tab');
    }
    await page.keyboard.press('Enter');
  }
  await page.waitForFunction(() => document.body.dataset.state === 'done', null, { timeout: 3 * 60 * 1000 });
}

test('a whole day is played by keyboard alone, and not one request leaves after Play is ready', async ({ page, context }) => {
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  await counter(STRICT.control, 'POST');
  const seen = [];
  context.on('request', (request) => seen.push(request.url()));
  await playOneDayByKeyboard(page);
  await expect(page.locator('#results')).toBeVisible();
  const advice = await page.evaluate(() => document.body.dataset.advice);
  expect(['shown', 'hidden']).toContain(advice);
  expect(await page.locator('#arm-disclosure').textContent()).toContain(await page.evaluate(() => document.body.dataset.coin));
  const rows = await page.locator('#results-table tbody tr').count();
  expect(rows).toBe(5);
  const counted = await counter(STRICT.control);
  expect(counted.total, JSON.stringify(counted.paths)).toBe(0);
  expect(seen).toEqual([]);
});

test('with the CSP off, the counter catches requests planted in the page and in the worker', async ({ page }) => {
  await ready(page, `http://127.0.0.1:${OPEN.site}/clean/play/`);
  await counter(OPEN.control, 'POST');
  await page.evaluate(() => fetch('/clean/planted-from-the-page').catch(() => null));
  await page.evaluate((port) => fetch(`http://127.0.0.1:${port}/planted-from-the-page`).catch(() => null), OPEN.foreign);
  const [worker] = page.workers();
  const xhr = (url) =>
    new Promise((resolve) => {
      const request = new XMLHttpRequest();
      request.onloadend = () => resolve(request.status);
      request.open('GET', url);
      request.send();
    });
  await worker.evaluate(`(${xhr})('/clean/planted-from-the-worker')`);
  await worker.evaluate(`(${xhr})('http://127.0.0.1:${OPEN.foreign}/planted-from-the-worker')`);
  // The engine also wraps the worker's fetch: a planted fetch of an unlisted URL never leaves.
  const guarded = await worker.evaluate(() => fetch('/clean/planted-fetch-in-the-worker').then(() => 'sent', (e) => String(e)));
  // A file the manifest lists passes the engine's guard, and only the counter can see it fetched.
  const listed = await worker.evaluate(() => fetch('/clean/repo/synapse_web/play.py').then((r) => r.status, (e) => String(e)));
  const counted = await counter(OPEN.control);
  expect(counted.paths).toContain('/clean/planted-from-the-page');
  expect(counted.paths).toContain('foreign:GET /planted-from-the-page');
  expect(counted.paths).toContain('/clean/planted-from-the-worker');
  expect(counted.paths).toContain('foreign:GET /planted-from-the-worker');
  expect(guarded).toContain('refused');
  expect(counted.paths).not.toContain('/clean/planted-fetch-in-the-worker');
  expect(listed).toBe(200);
  expect(counted.paths).toContain('/clean/repo/synapse_web/play.py');
});

test('with the CSP on, requests planted to another origin are refused, from the page and the worker', async ({ page }) => {
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  await counter(STRICT.control, 'POST');
  const fromPage = await page.evaluate(
    (port) => fetch(`http://127.0.0.1:${port}/planted-from-the-page`).then(() => 'sent', () => 'refused'),
    STRICT.foreign,
  );
  const [worker] = page.workers();
  const fromWorker = await worker.evaluate(`new Promise((resolve) => {
    const request = new XMLHttpRequest();
    request.onload = () => resolve('sent');
    request.onerror = () => resolve('refused');
    try { request.open('GET', 'http://127.0.0.1:${STRICT.foreign}/planted-from-the-worker'); request.send(); }
    catch (error) { resolve('refused'); }
  })`);
  expect(fromPage).toBe('refused');
  expect(fromWorker).toBe('refused');
  // No CSP can refuse a request to the page's own origin: there, the counter is the only witness,
  // which is why "nothing is sent" rests on the count during a real game being zero.
  const sameOrigin = await worker.evaluate(() => fetch('/clean/repo/synapse_web/play.py').then((r) => r.status, (e) => String(e)));
  const counted = await counter(STRICT.control);
  expect(counted.paths.filter((path) => path.startsWith('foreign:'))).toEqual([]);
  expect(sameOrigin).toBe(200);
  expect(counted.paths).toEqual(['/clean/repo/synapse_web/play.py']);
});

test('the content security policy is sent on the Play page and on the worker script', async ({ request }) => {
  for (const path of ['/clean/play/', '/clean/engine/worker.mjs']) {
    const response = await request.get(path);
    const csp = response.headers()['content-security-policy'];
    expect(csp, path).toContain("default-src 'none'");
    expect(csp, path).toContain("connect-src 'self'");
    expect(csp, path).not.toContain("'unsafe-eval'");
  }
});

test('Play has no serious accessibility violation, before and after a game', async ({ page }) => {
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  const before = await new AxeBuilder({ page }).analyze();
  expect(before.violations.filter((v) => ['serious', 'critical'].includes(v.impact)).map((v) => v.id)).toEqual([]);
  await playOneDayByKeyboard(page);
  const after = await new AxeBuilder({ page }).analyze();
  expect(after.violations.filter((v) => ['serious', 'critical'].includes(v.impact)).map((v) => v.id)).toEqual([]);
});
