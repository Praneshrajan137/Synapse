// Stage D in a real browser (truth session 8): Play is playable by keyboard alone, and once it
// reports ready, not one request leaves the page or its worker. The request counter is the test
// server's own (scripts/web/serve.py), so it sees the worker's requests in every engine, whatever
// Playwright's events report. It is shown catching planted requests with the CSP off, on a second
// server, since with the CSP on a planted request to another origin is refused before any counter
// could see it; with the CSP on, the test shows that refusal too.
import { execFileSync } from 'node:child_process';
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { CALLS, duration } from '../engine/client.mjs';
import { waitingSeen, watchWaiting } from './waiting-watch.mjs';

const PORT = Number(process.env.SYNAPSE_WEB_PORT ?? 8787);
const STRICT = { site: PORT, control: PORT + 1, foreign: PORT + 2 };
const OPEN = { site: PORT + 10, control: PORT + 11, foreign: PORT + 12 };
// The commit the sites were built from, read from git: the page must name it (P7).
const HEAD = execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' }).trim();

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
  // Counted from before the page loads, never reset: a request fired as the page turns ready is
  // still counted (truth session 8, P7). Every request up to ready must be a GET of a distinct
  // path with no query (nothing carries data out), and the game itself must add none.
  await watchWaiting(page);
  await counter(STRICT.control, 'POST');
  const seen = [];
  context.on('request', (request) => seen.push(`${request.method()} ${request.url()}`));
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  const atReady = await counter(STRICT.control);
  const seenAtReady = seen.length;
  const booted = atReady.paths;
  expect(booted.filter((path) => path.includes('?') || / /.test(path)), JSON.stringify(booted)).toEqual([]);
  expect(new Set(booted).size, JSON.stringify(booted)).toBe(booted.length);
  expect(await page.evaluate(() => document.body.dataset.commit)).toBe(HEAD);
  await expect(page.locator('#provenance-line')).toContainText(HEAD);
  await playOneDayByKeyboard(page);
  await expect(page.locator('#results')).toBeVisible();
  const advice = await page.evaluate(() => document.body.dataset.advice);
  expect(['shown', 'hidden']).toContain(advice);
  expect(await page.locator('#arm-disclosure').textContent()).toContain(await page.evaluate(() => document.body.dataset.coin));
  const rows = await page.locator('#results-table tbody tr').count();
  expect(rows).toBe(5);
  const atEnd = await counter(STRICT.control);
  expect(atEnd.paths.slice(atReady.total), JSON.stringify(atEnd.paths.slice(atReady.total))).toEqual([]);
  expect(seen.slice(seenAtReady)).toEqual([]);
  expect(await waitingSeen(page), 'a healthy run never says it is still waiting (F-113)').toBe(0);
});

// The coin decides what the visitor sees, and nothing else does (P36): the page's draw is forced
// each way, before the page loads, and the advice column must follow its lowest bit exactly.
for (const [arm, first] of [
  ['shown', 0x0000_0003],
  ['hidden', 0x0000_0002],
]) {
  test(`a draw whose lowest bit is ${first & 1} shows the advice ${arm === 'shown' ? 'at every decision' : 'nowhere'}`, async ({ page }) => {
    await page.addInitScript((forced) => {
      const real = crypto.getRandomValues.bind(crypto);
      let used = false;
      crypto.getRandomValues = (array) => {
        if (!used && array instanceof Uint32Array && array.length === 3) {
          used = true;
          array.set(forced);
          return array;
        }
        return real(array);
      };
    }, [first, 0x1234_5678, 0x9abc_def0]);
    await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
    await page.locator('#start').click();
    for (let n = 1; n <= 4; n += 1) {
      await page.waitForFunction((k) => document.body.dataset.state === 'error' || document.body.dataset.decision === String(k), n, {
        timeout: 3 * 60 * 1000,
      });
      expect(await page.evaluate(() => document.body.dataset.error ?? '')).toBe('');
      expect(await page.evaluate(() => document.body.dataset.advice)).toBe(arm);
      expect(await page.evaluate(() => document.body.dataset.coin)).toBe(`0x${first.toString(16).padStart(8, '0')}`);
      const cells = page.locator('#order-rows td.advice-column');
      expect(await cells.count()).toBe(2);
      for (let i = 0; i < 2; i += 1) {
        if (arm === 'shown') {
          await expect(cells.nth(i)).toBeVisible();
          await expect(cells.nth(i)).toHaveText(/^\d+$/);
        } else {
          await expect(cells.nth(i)).toBeHidden();
          await expect(cells.nth(i)).toHaveText('');
        }
      }
      const inputs = page.locator('#order-rows input');
      for (let i = 0; i < 2; i += 1) await inputs.nth(i).fill('5');
      await page.locator('#place').click();
    }
    await page.waitForFunction(() => document.body.dataset.state === 'done', null, { timeout: 3 * 60 * 1000 });
  });
}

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
  // Methods other than GET, which a counter that saw only GETs would have missed (P7).
  await page.evaluate(() => fetch('/clean/planted-post-from-the-page', { method: 'POST', body: 'x' }).catch(() => null));
  await page.evaluate(() => fetch('/clean/planted-head-from-the-page', { method: 'HEAD' }).catch(() => null));
  await page.evaluate(
    (port) => fetch(`http://127.0.0.1:${port}/planted-post-from-the-page`, { method: 'POST', body: 'x' }).catch(() => null),
    OPEN.foreign,
  );
  const xhrPost = (url) =>
    new Promise((resolve) => {
      const request = new XMLHttpRequest();
      request.onloadend = () => resolve(request.status);
      request.open('POST', url);
      request.send('x');
    });
  await worker.evaluate(`(${xhrPost})('/clean/planted-post-from-the-worker')`);
  // The engine's fetch only reads: a planted POST, even to a listed file, never leaves.
  const posted = await worker.evaluate(() =>
    fetch('/clean/repo/synapse_web/play.py', { method: 'POST', body: 'x' }).then(() => 'sent', (e) => String(e)),
  );
  // A null method is a given method: fetch sends it as "null", so the guard must refuse it too, not
  // read it as absent and pass it as a GET (CodeRabbit on #166).
  const nulled = await worker.evaluate(() =>
    fetch('/clean/repo/synapse_web/play.py', { method: null }).then(() => 'sent', (e) => String(e)),
  );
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
  expect(counted.paths).toContain('POST /clean/planted-post-from-the-page');
  expect(counted.paths).toContain('HEAD /clean/planted-head-from-the-page');
  expect(counted.paths).toContain('foreign:POST /planted-post-from-the-page');
  expect(counted.paths).toContain('POST /clean/planted-post-from-the-worker');
  expect(posted).toContain('only reads');
  expect(nulled).toContain('only reads');
  expect(counted.paths).not.toContain('POST /clean/repo/synapse_web/play.py');
  // The one request to the listed file is the plain GET above; no other method reached it.
  expect(counted.paths.filter((p) => p.endsWith(' /clean/repo/synapse_web/play.py'))).toEqual([]);
});

test('the results sentence agrees with the table: a tie is a tie, and a win is strict', async ({ page }) => {
  // CodeRabbit on #166: a visitor who tied the better store was told they lost less than both.
  // The sentence compares the cents the table shows, so 10.004 against 10 is a tie there too.
  await page.goto(`http://127.0.0.1:${STRICT.site}/clean/play/`);
  const said = await page.evaluate(async () => {
    const { summary } = await import('./summary.mjs');
    return [summary(10, 10, 12), summary(10.004, 12, 10), summary(9.99, 10, 12), summary(10.5, 10, 12)];
  });
  expect(said[0]).toBe('You lost as much money as the better of the strong rule and SYNAPSE on these six products.');
  expect(said[1]).toBe(said[0]);
  expect(said[2]).toBe('You lost less money than both the strong rule and SYNAPSE on these six products.');
  expect(said[3]).toBe('You lost 0.50 more than the better of the two on these six products.');
});

// Lost answers, planted before the page loads (CodeRabbit on #166): the worker acts on each request,
// and the page is told that the first lose[action] answers to that action failed. Every request the
// page sends the worker is logged in window.plantedLog, with its payload as text.
async function plantLostAnswers(page, lose) {
  await plantAnswers(page, { lose });
}

// Planted answers: the first lose[action] answers to an action arrive as errors, and the first
// hold[action] are held until the test calls window.releaseHeld(), as a worker that stalls would
// hold them (F-96).
async function plantAnswers(page, { lose = {}, hold = {} }) {
  await page.addInitScript((planted) => {
    const lose = { ...planted.lose };
    const hold = { ...planted.hold };
    const asked = new WeakMap();
    window.plantedLog = [];
    window.heldAnswers = [];
    window.releaseHeld = () => {
      const held = window.heldAnswers.splice(0);
      for (const deliver of held) deliver();
      return held.length;
    };
    const proto = Worker.prototype;
    const post = proto.postMessage;
    proto.postMessage = function postMessage(message, ...rest) {
      if (!asked.has(this)) asked.set(this, new Map());
      asked.get(this).set(message?.id, message);
      if (message?.type === 'play') {
        const { number = null, quantities = null } = message.payload ?? {};
        const payload = JSON.stringify(message.payload ?? null);
        window.plantedLog.push({ action: message.action, number, quantities, payload });
      }
      return post.call(this, message, ...rest);
    };
    let owner = proto;
    let slot = Object.getOwnPropertyDescriptor(owner, 'onmessage');
    while (!slot) {
      owner = Object.getPrototypeOf(owner);
      slot = Object.getOwnPropertyDescriptor(owner, 'onmessage');
    }
    Object.defineProperty(proto, 'onmessage', {
      configurable: true,
      get() {
        return slot.get.call(this);
      },
      set(handler) {
        const worker = this;
        slot.set.call(this, (event) => {
          const request = asked.get(worker)?.get(event.data?.id);
          const action = request?.type === 'play' ? request.action : '';
          if (event.data?.type !== 'error' && lose[action] > 0) {
            lose[action] -= 1;
            handler({ data: { id: event.data.id, type: 'error', message: `planted: the answer to ${action} was lost` } });
            return;
          }
          if (event.data?.type !== 'error' && hold[action] > 0) {
            hold[action] -= 1;
            window.heldAnswers.push(() => handler(event));
            return;
          }
          handler(event);
        });
      },
    });
  }, { lose, hold });
}

// A lost answer, planted before the page loads (CodeRabbit on #166): the worker acts on the
// request, and the page is told it failed. The visitor's retry must be neither refused nor recorded
// twice, at a decision and after the last one, when the answer lost is the results'.
test('an answer lost after the worker acted is recovered by a retry, which records nothing twice', async ({ page }) => {
  await plantLostAnswers(page, { submit: 1, results: 1 });
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  const now = () => page.evaluate(() => ({ ...document.body.dataset }));
  const until = (check, arg = null) => page.waitForFunction(check, arg, { timeout: 3 * 60 * 1000 });
  const place = async () => {
    for (const input of await page.locator('#order-rows input').all()) await input.fill('5');
    await page.locator('#place').click();
  };
  const lost = (action) => `planted: the answer to ${action} was lost`;

  await page.locator('#start').click();
  await until(() => document.body.dataset.state === 'playing' && document.body.dataset.decision === '1');
  await place();
  // The worker recorded order 1; the page was told the answer was lost.
  await until(() => document.body.dataset.state === 'error');
  expect(await now()).toMatchObject({ decision: '1', error: lost('submit') });
  // The order stands as it was sent (CodeRabbit on #166): until it is answered the inputs are locked,
  // and a visitor who tries to change a number changes nothing, so the retry cannot be refused.
  const inputs = page.locator('#order-rows input');
  for (const input of await inputs.all()) await expect(input).not.toBeEditable();
  await inputs.first().focus();
  await page.keyboard.press('ControlOrMeta+A');
  await page.keyboard.type('7');
  expect(await inputs.first().inputValue()).toBe('5');
  await page.locator('#place').click();
  await until(
    (message) =>
      document.body.dataset.state === 'playing'
        ? document.body.dataset.decision !== '1'
        : document.body.dataset.error !== message,
    lost('submit'),
  );
  let seen = await now();
  expect(seen.error).toBeUndefined();
  expect(seen).toMatchObject({ state: 'playing', decision: '2' });
  for (const k of [3, 4]) {
    await place();
    await until((n) => document.body.dataset.state === 'error' || document.body.dataset.decision === String(n), k);
    expect(await now()).toMatchObject({ state: 'playing', decision: String(k) });
  }
  await expect(page.locator('#decision-title')).toContainText('Order 4 of 4');
  await place();
  // The worker recorded the last order; the results' answer was lost.
  await until(() => document.body.dataset.state === 'error');
  expect(await now()).toMatchObject({ decision: '4', error: lost('results') });
  await page.locator('#place').click();
  await until(
    (message) => document.body.dataset.state === 'done' || document.body.dataset.error !== message,
    lost('results'),
  );
  seen = await now();
  expect(seen.error).toBeUndefined();
  expect(seen.state).toBe('done');
  await expect(page.locator('#results')).toBeVisible();
  expect(await page.locator('#results-table tbody tr').count()).toBe(5);
  // What the page asked, in order: each retry resent the same order under the same number, with the
  // same quantities as first sent.
  const log = await page.evaluate(() => window.plantedLog);
  expect(log.map(({ action, number }) => [action, number])).toEqual([
    ['new', null],
    ['submit', 1],
    ['submit', 1],
    ['submit', 2],
    ['submit', 3],
    ['submit', 4],
    ['results', null],
    ['submit', 4],
    ['results', null],
  ]);
  expect(log[2].quantities).toEqual(log[1].quantities);
  expect(log[7].quantities).toEqual(log[5].quantities);
  expect(Object.values(log[1].quantities)).toEqual([5, 5]);
});

// A start whose answer is lost (CodeRabbit on #166): the visitor must not be stranded on the coin.
// The coin stands as drawn: "Try again" resends the same start, by keyboard, and the game begins.
test('a start whose answer is lost is retried as the same game, by keyboard', async ({ page }) => {
  await plantLostAnswers(page, { new: 1 });
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  const now = () => page.evaluate(() => ({ ...document.body.dataset }));
  const lost = 'planted: the answer to new was lost';
  await page.locator('#start').focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.body.dataset.state === 'error', null, { timeout: 3 * 60 * 1000 });
  const failed = await now();
  expect(failed.error).toBe(lost);
  const retry = page.locator('#retry-start');
  await expect(retry).toBeVisible();
  await expect(retry).toBeFocused();
  // A worker whose game is gone fails every retry, and the page cannot tell it apart from one that
  // lost an answer, so the message also names the step after the retry (F-96).
  await expect(page.locator('#busy')).toContainText('If that keeps failing, reload the page to start a new game.');
  await page.keyboard.press('Enter');
  await page.waitForFunction(
    (message) => document.body.dataset.state === 'playing' || document.body.dataset.error !== message,
    lost,
    { timeout: 3 * 60 * 1000 },
  );
  const seen = await now();
  expect(seen.error).toBeUndefined();
  expect(seen).toMatchObject({ state: 'playing', decision: '1', coin: failed.coin });
  await expect(retry).toBeHidden();
  const log = await page.evaluate(() => window.plantedLog);
  expect(log.map(({ action }) => action)).toEqual(['new', 'new']);
  expect(log[1].payload).toBe(log[0].payload);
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
  const samePost = await page.evaluate(() =>
    fetch('/clean/planted-post', { method: 'POST', body: 'x' }).then((r) => r.status, (e) => String(e)),
  );
  const counted = await counter(STRICT.control);
  expect(counted.paths.filter((path) => path.startsWith('foreign:'))).toEqual([]);
  expect(sameOrigin).toBe(200);
  expect(samePost).toBe(501);
  expect(counted.paths).toEqual(['/clean/repo/synapse_web/play.py', 'POST /clean/planted-post']);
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

// An answer that does not come (CodeRabbit on #166, F-96): a worker that stalls, or dies without an
// error, left the page waiting in silence, the start included. After Play's patience
// (engine/client.mjs, CALLS) the page now says so and names the next step, and it keeps waiting, so
// an answer that comes late still counts and nothing is sent twice. Held here at the start and at
// the first order, then released.
test('an answer that does not come is waited for out loud, and a late answer still counts', async ({ page }) => {
  await plantAnswers(page, { hold: { new: 1, submit: 1 } });
  await ready(page, `http://127.0.0.1:${STRICT.site}/clean/play/`);
  const busy = page.locator('#busy');
  const late = `No answer yet after ${duration(CALLS.play.patienceMs)}.`;
  const patient = { timeout: CALLS.play.patienceMs + 60_000 };
  const step = 'If nothing changes, reloading the page starts a new game.';
  const waiting = () => page.evaluate(() => document.body.dataset.waiting);
  const until = (check, arg = null) => page.waitForFunction(check, arg, { timeout: 3 * 60 * 1000 });

  await page.locator('#start').click();
  await expect(busy).toContainText(late, patient);
  await expect(busy).toContainText(step);
  await expect(busy).toBeVisible();
  expect(await waiting()).toBe('long');
  expect(await page.evaluate(() => window.releaseHeld())).toBe(1);
  await until(() => document.body.dataset.state === 'playing' && document.body.dataset.decision === '1');
  await expect(busy).toHaveText('');
  expect(await waiting()).toBeUndefined();

  for (const input of await page.locator('#order-rows input').all()) await input.fill('5');
  await page.locator('#place').click();
  await expect(busy).toContainText(late, patient);
  expect(await page.evaluate(() => document.body.dataset.state)).toBe('playing');
  expect(await page.evaluate(() => window.releaseHeld())).toBe(1);
  await until(() => document.body.dataset.decision === '2');
  await expect(busy).toHaveText('');
  expect(await waiting()).toBeUndefined();

  const log = await page.evaluate(() => window.plantedLog);
  expect(log.map(({ action, number }) => [action, number])).toEqual([
    ['new', null],
    ['submit', 1],
  ]);
});
