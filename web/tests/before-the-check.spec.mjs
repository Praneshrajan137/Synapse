// What each page fetched before its engine's check, as the browser itself records it (truth
// session 8, F-101). tests/web/test_page_imports.py reads the code; this measures, in each engine,
// what the page fetched, whatever syntax fetched it. It reads the page's resource timing against
// two marks that the engine's client sets (web/engine/client.mjs): `synapse:worker`, just before it
// starts the worker, and `synapse:checked`, when the worker has checked every file.
//
// - Before the worker starts, no page has fetched anything from vendor/ or repo/, in any engine. A
//   static import, an inline module's import and a classic script are all fetched by then.
// - Before the check, the same holds in Firefox and WebKit, whose page record lists only the
//   page's own fetches. Chromium's record also lists the worker's own module imports (measured
//   2026-12-19, S8-M-51), with the same initiatorType as the page's, "script". But it lists a
//   page's fetch of the same module again, beside the worker's, whichever comes first (measured
//   2026-12-19, F-102). So there each of the worker's own modules is excused once, and a further
//   fetch of it is the page's. That each is listed once is checked too: a Chromium that stopped
//   listing them fails here instead of passing unseen.
// - Positive control: the contest and proof pages fetch the verifier and noble's SHA-256 after the
//   check.
//   So each engine's record is shown to list a page's module imports, and an empty list above is a
//   measurement, not blindness.
// - Which file each fetch reached is the test server's to say: its control port answers from the
//   mapping the server serves by (scripts/web/serve.py, served_file). This spec held a copy of that
//   mapping until F-104, and each copy missed spellings that reach vendor/: a doubled slash and a
//   percent-escape (F-103), then an encoded slash and an encoded '..' (CodeRabbit on #167). On the
//   laptop the server also serves vendor/ for capitals, an encoded backslash and a trailing dot or
//   space (measured 2026-12-19).
// - The record is complete before it is read (CodeRabbit on #167). What leaves a fetch out of it
//   fails here: a record that filled up or was cleared, any worker besides the engine's, and a
//   frame. And a browser lists a fetch only once it has finished, so on a page with none of those,
//   each request still open when the check is seen is waited for.
// Fifteen plants rewrite the contest page's module in flight, and each shows a rule failing. Three
// more replace the page's engine boot, and show the engine refusing the write (F-118).
import { existsSync, readdirSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const WAIT = 4 * 60 * 1000;
// The test server's control port (playwright.config.mjs): the site's port plus one.
const CONTROL = Number(process.env.SYNAPSE_WEB_PORT ?? 8787) + 1;
const FOREIGN = /^(vendor|repo)\//;
// The pages: each folder of the site that holds an index.html. Each starts an engine.
const PAGES = readdirSync(new URL('../', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && existsSync(new URL(`../${entry.name}/index.html`, import.meta.url)))
  .map((entry) => entry.name)
  .sort();
// What a page imports once its engine's check is done: the positive control.
const AFTER_THE_CHECK = {
  contest: ['repo/scripts/beacon/confirm_core.mjs', 'vendor/noble-hashes/sha2.js'],
  proof: ['repo/scripts/beacon/confirm_core.mjs', 'vendor/noble-hashes/sha2.js'],
};
// The worker's own third-party module imports, with the helpers they import. Chromium alone lists
// these in the page's record, once each (S8-M-51). They are tests/web/test_page_imports.py's
// WORKER_UNCHECKED, without the one the worker imports by import(), which no engine lists in the
// page's record.
// What leaves a fetch out of the page's record, each one a failure rather than a pass (CodeRabbit
// on #167): a record that filled up or was cleared, and a worker of any kind or a frame of the
// page's own, whose fetches it does not list. A service worker, such as an offline design would
// add, fails here until its fetches are accounted for.
const GAPS = {
  full: 'the record of fetches filled up, so it may have dropped one',
  cleared: 'the page cleared its record of fetches',
  workers: "a worker besides the engine's, whose fetches the page's record does not list",
  frames: "a frame, whose fetches the page's record does not list",
  shared: "a shared worker, whose fetches the page's record does not list",
  service: "a service worker, whose fetches the page's record does not list",
  unwatched: 'the page was not watched from its start',
};

// Run in the page before any code of its own (record() reads what it notes): a record that fills
// up, a record cleared, and each worker started, of any kind. A frame is seen from outside, by
// Playwright, in checked().
function watchTheRecord() {
  const gaps = [];
  Object.defineProperty(globalThis, '__synapseRecordGaps', { value: gaps });
  performance.addEventListener('resourcetimingbufferfull', () => gaps.push('full'));
  const clear = performance.clearResourceTimings.bind(performance);
  performance.clearResourceTimings = () => {
    gaps.push('cleared');
    clear();
  };
  for (const [name, key] of [
    ['Worker', 'worker'],
    ['SharedWorker', 'shared'],
  ]) {
    const Original = globalThis[name];
    if (!Original) continue;
    globalThis[name] = class extends Original {
      constructor(...args) {
        super(...args);
        gaps.push(key);
      }
    };
  }
  const container = navigator.serviceWorker;
  if (container) {
    const register = container.register.bind(container);
    container.register = (...args) => {
      gaps.push('service');
      return register(...args);
    };
  }
}
const WORKER_OWN_IN_CHROMIUM = new Set([
  'vendor/noble-hashes/_md.js',
  'vendor/noble-hashes/_u64.js',
  'vendor/noble-hashes/legacy.js',
  'vendor/noble-hashes/sha2.js',
  'vendor/noble-hashes/utils.js',
]);

// The page's record: each fetch from the page's own origin, with its start time, and the two
// marks. Each fetch is given as the path, in its site, of the file the test server served for it;
// one that the server answered with a 404 ran nothing, and is left out.
async function record(page) {
  const seen = await page.evaluate(() => {
    const at = (name) => performance.getEntriesByName(name, 'mark')[0]?.startTime ?? null;
    const fetched = performance
      .getEntriesByType('resource')
      .map((entry) => ({ url: new URL(entry.name), start: entry.startTime }))
      .filter(({ url }) => url.origin === location.origin)
      .map(({ url, start }) => ({ request: url.pathname + url.search, start }));
    return { worker: at('synapse:worker'), checked: at('synapse:checked'), fetched };
  });
  const response = await fetch(`http://127.0.0.1:${CONTROL}/served`, {
    method: 'POST',
    body: JSON.stringify(seen.fetched.map(({ request }) => request)),
  });
  expect(response.ok, 'the test server says which file each fetch reached').toBe(true);
  const served = await response.json();
  const fetched = seen.fetched.flatMap(({ start }, index) => (served[index] === null ? [] : [{ path: served[index], start }]));
  return { ...seen, fetched, gaps: await gapsIn(page) };
}

// What leaves a fetch out of the page's record, as noted by watchTheRecord(). The engine starts one
// worker: any other, of any kind, fetches outside the page's record.
async function gapsIn(page) {
  const noted = await page.evaluate(() => {
    const gaps = globalThis.__synapseRecordGaps;
    return gaps ? [...gaps] : ['unwatched'];
  });
  const workers = noted.filter((key) => key === 'worker').length;
  const gaps = [...new Set(noted.filter((key) => key !== 'worker'))].map((key) => GAPS[key]);
  if (workers > 1) gaps.push(GAPS.workers);
  return gaps;
}

// The fetches that break a rule, each as "<path> before the worker started" or
// "<path> before the check". In Chromium each of the worker's own modules is excused once, for the
// worker's own fetch, and one that is not listed at all is reported as missing.
function broken({ worker, checked, fetched, gaps }, browserName) {
  const excused = new Set(browserName === 'chromium' ? WORKER_OWN_IN_CHROMIUM : []);
  const caught = [];
  for (const { path, start } of fetched.filter((entry) => FOREIGN.test(entry.path))) {
    if (start < worker) caught.push(`${path} before the worker started`);
    else if (start < checked && !excused.delete(path)) caught.push(`${path} before the check`);
  }
  return [...gaps, ...caught, ...[...excused].map((path) => `${path} not listed for the worker (E-TP-48)`)];
}

// The page's own fetches from vendor/ or repo/. In Chromium each of the worker's own modules is
// excused once, as in broken(). One not listed is not reported: a page that stops before its
// engine's check can end before its worker's imports do, and is right in either order.
function ownFetches(fetched, browserName) {
  const excused = new Set(browserName === 'chromium' ? WORKER_OWN_IN_CHROMIUM : []);
  return fetched.map(({ path }) => path).filter((path) => FOREIGN.test(path) && !excused.delete(path));
}

async function checked(page, name) {
  const open = new Set();
  let frames = 0;
  page.on('request', (request) => open.add(request));
  for (const event of ['requestfinished', 'requestfailed']) page.on(event, (request) => open.delete(request));
  page.on('frameattached', () => {
    frames += 1;
  });
  await page.addInitScript(watchTheRecord);
  await page.goto(`/clean/${name}/`);
  await page.waitForFunction(
    () =>
      performance.getEntriesByName('synapse:checked', 'mark').length > 0 ||
      ['refused', 'error'].includes(document.body.dataset.state),
    null,
    { timeout: WAIT },
  );
  const state = await page.evaluate(() => document.body.dataset.state ?? '');
  expect(['refused', 'error'], `the engine's check did not pass: ${state}`).not.toContain(state);
  // The browser lists a fetch only once it has finished, so each request still open when the check
  // is seen is waited for: a fetch the page started before the check is then in the record. A page
  // with a gap already fails on it, and is not waited for: in Chromium, Playwright reports a shared
  // worker's script request on the page and never reports it finished (measured 2026-12-19).
  const pending = [...open];
  if (frames === 0 && (await gapsIn(page)).length === 0) {
    await expect
      .poll(() => pending.filter((request) => open.has(request)).map((request) => request.url()), {
        message: 'every request open when the check was seen has finished',
        timeout: WAIT,
      })
      .toEqual([]);
  }
  const seen = await record(page);
  expect(seen.worker, 'the page records when its engine started').not.toBeNull();
  // What was open when the check was seen, for a plant to assert that its fetch was in flight.
  const openAtCheck = pending.map((request) => request.url());
  return { ...seen, openAtCheck, gaps: frames === 0 ? seen.gaps : [...seen.gaps, GAPS.frames] };
}

test('every page of the site is walked', () => {
  expect(PAGES).toEqual(expect.arrayContaining(['budget', 'contest', 'parity', 'play', 'proof']));
});

for (const name of PAGES) {
  test(`${name}: nothing from vendor/ or repo/ is fetched before the engine's check`, async ({ page, browserName }) => {
    const seen = await checked(page, name);
    expect(broken(seen, browserName)).toEqual([]);
    const after = AFTER_THE_CHECK[name] ?? [];
    if (after.length === 0) return;
    await page.waitForFunction(
      (paths) =>
        paths.every((path) =>
          performance.getEntriesByType('resource').some((entry) => new URL(entry.name).pathname.endsWith(`/${path}`)),
        ),
      after,
      { timeout: WAIT },
    );
    const later = await record(page);
    for (const path of after) {
      const fetched = later.fetched.find((entry) => entry.path === path && entry.start >= later.checked);
      expect(fetched, `${path} is in this engine's record, after the check`).toBeTruthy();
    }
  });
}

// Each rule shown failing: the contest page's own module, rewritten in flight. The page's module
// is not pinned (only third-party and repository modules are), so the rewritten one runs.
const PLANTS = [
  [
    'a static import',
    (code) => `import '../vendor/noble-hashes/sha2.js';\n${code}`,
    'vendor/noble-hashes/sha2.js before the worker started',
  ],
  [
    'an import() before the check',
    (code) => code.replace('await engine.boot();', "await import('../vendor/noble-curves/utils.js');\n  await engine.boot();"),
    'vendor/noble-curves/utils.js before the check',
  ],
  // A module the worker imports too: Chromium lists the page's fetch beside the worker's, whichever
  // comes first (measured 2026-12-19). Here the page's comes first.
  [
    'an import() of a module the worker also imports',
    (code) => code.replace('await engine.boot();', "await import('../vendor/noble-hashes/sha2.js');\n  await engine.boot();"),
    'vendor/noble-hashes/sha2.js before the check',
  ],
  // Another spelling of a served file. The test server decodes a request's path before it reads
  // it (scripts/web/serve.py), so each of these fetches noble-curves' utils.js (F-103).
  [
    'an import() spelled with a doubled slash',
    (code) => code.replace('await engine.boot();', "await import('..//vendor/noble-curves/utils.js');\n  await engine.boot();"),
    'vendor/noble-curves/utils.js before the check',
  ],
  [
    'an import() spelled with a percent-escape',
    (code) => code.replace('await engine.boot();', "await import('../%76endor/noble-curves/utils.js');\n  await engine.boot();"),
    'vendor/noble-curves/utils.js before the check',
  ],
  // An encoded slash, and an encoded '..': the server decodes the whole path before it resolves
  // it, so each fetches noble-curves' utils.js (F-104). A specifier is relative only when it
  // starts with '/', './' or '../', so the second starts with './': '..%2f' alone is a bare name,
  // which the browser refuses to resolve (measured 2026-12-19).
  [
    'an import() spelled with an encoded slash',
    (code) => code.replace('await engine.boot();', "await import('../%2fvendor/noble-curves/utils.js');\n  await engine.boot();"),
    'vendor/noble-curves/utils.js before the check',
  ],
  [
    "an import() spelled with an encoded '..'",
    (code) => code.replace('await engine.boot();', "await import('./..%2fvendor/noble-curves/utils.js');\n  await engine.boot();"),
    'vendor/noble-curves/utils.js before the check',
  ],
  // The same, three seconds later, when the worker's own fetch of it is long done.
  [
    "the same import() after the worker's own fetch",
    (code) =>
      code.replace(
        'await engine.boot();',
        "await new Promise((resolve) => setTimeout(resolve, 3000));\n  await import('../vendor/noble-hashes/sha2.js');\n  await engine.boot();",
      ),
    'vendor/noble-hashes/sha2.js before the check',
  ],
  // A fetch started at the page's load event, seconds before the check, and still in flight when
  // the check passes: a browser lists a fetch only once it has finished (CodeRabbit on #167). The
  // test server answers it thirty seconds late (`?hold=30`, scripts/web/serve.py), so the browser's
  // own record says when it started. Two other plants did not test the record (measured 2026-12-19):
  // held by Playwright, Firefox's page.goto waited for it and WebKit's record dated it at its
  // release; made in the check's own task, WebKit's record dated it after the check. The test
  // asserts this one was in flight when the check was seen.
  [
    'a fetch still in flight when the check passes',
    (code) =>
      code.replace(
        'await engine.boot();',
        [
          "const start = () => fetch('../vendor/noble-curves/utils.js?hold=30').catch(() => null);",
          "if (document.readyState === 'complete') start();",
          "else addEventListener('load', start, { once: true });",
          'await engine.boot();',
        ].join('\n  '),
      ),
    'vendor/noble-curves/utils.js before the check',
    (seen) =>
      expect(seen.openAtCheck ?? [], 'the held fetch was in flight when the check was seen').toContainEqual(
        expect.stringContaining('?hold=30'),
      ),
  ],
  // Six ways a fetch leaves no entry in the page's record: the page clears it, or fills the record
  // first, or a worker of any kind or a frame of its own fetches it.
  [
    'an import() whose entry the page then clears',
    (code) =>
      code.replace(
        'await engine.boot();',
        "await import('../vendor/noble-curves/utils.js');\n  performance.clearResourceTimings();\n  await engine.boot();",
      ),
    GAPS.cleared,
  ],
  [
    'an import() after the page has filled its record',
    (code) =>
      code.replace(
        'await engine.boot();',
        "performance.setResourceTimingBufferSize(0);\n  await import('../vendor/noble-curves/utils.js');\n  await engine.boot();",
      ),
    GAPS.full,
  ],
  [
    'a second worker',
    (code) =>
      code.replace(
        'await engine.boot();',
        "new Worker(new URL('../engine/worker.mjs', import.meta.url), { type: 'module' });\n  await engine.boot();",
      ),
    GAPS.workers,
  ],
  [
    'a frame that imports a module',
    (code) =>
      code.replace(
        'await engine.boot();',
        "document.body.append(Object.assign(document.createElement('iframe'), { srcdoc: '<script type=\"module\" src=\"../vendor/noble-curves/utils.js\"></script>' }));\n  await engine.boot();",
      ),
    GAPS.frames,
  ],
  [
    'a shared worker',
    (code) =>
      code.replace(
        'await engine.boot();',
        "new SharedWorker(new URL('../engine/worker.mjs', import.meta.url), { type: 'module' });\n  await engine.boot();",
      ),
    GAPS.shared,
  ],
  // Playwright blocks a service worker's registration in these tests (playwright.config.mjs), so
  // this plant shows the attempt alone caught.
  [
    'a service worker',
    (code) =>
      code.replace(
        'await engine.boot();',
        "navigator.serviceWorker.register(new URL('../engine/worker.mjs', import.meta.url), { type: 'module' }).catch(() => null);\n  await engine.boot();",
      ),
    GAPS.service,
  ],
];

for (const [what, rewrite, caught, premise] of PLANTS) {
  test(`a contest page planted with ${what} is caught`, async ({ page, browserName }) => {
    let planted = false;
    await page.route('**/contest/contest.mjs', async (route) => {
      const response = await route.fetch();
      const code = await response.text();
      const body = rewrite(code);
      planted = body !== code;
      await route.fulfill({ response, body });
    });
    const seen = await checked(page, 'contest');
    expect(planted, 'the plant changed the module').toBe(true);
    expect(broken(seen, browserName)).toContain(caught);
    premise?.(seen);
  });
}

// A page's own code cannot replace its engine's boot (F-118; CodeRabbit on #167). The page guard
// reads a page's form, not whether its code is honest, so it passes a page that writes its own
// boot over the engine's (tests/web/test_page_imports.py). So the engine refuses the write itself:
// startEngine returns a frozen engine, and a write to it throws where it is made, in every engine.
// The page then stops in its boot's try, before it imports anything. Each plant writes the boot a
// different way: in the boot's statement, by Object.defineProperty, and in a function declared
// after the boot and hoisted, which a statement that names no engine calls.
const REPLACED_BOOTS = [
  ['an assignment', 'engine.boot = async () => {};\n  await engine.boot();'],
  ['Object.defineProperty', "Object.defineProperty(engine, 'boot', { value: async () => {} });\n  await engine.boot();"],
  ['a hoisted function', 'replaceTheBoot();\n  await engine.boot();'],
];

for (const [how, boot] of REPLACED_BOOTS) {
  test(`a contest page that replaces its engine's boot by ${how} stops there, and fetches nothing (F-118)`, async ({ page, browserName }) => {
    let planted = false;
    await page.route('**/contest/contest.mjs', async (route) => {
      const response = await route.fetch();
      const code = await response.text();
      planted = code.includes('await engine.boot();');
      const body = `${code.replace('await engine.boot();', boot)}\nfunction replaceTheBoot() {\n  engine.boot = async () => {};\n}\n`;
      await route.fulfill({ response, body });
    });
    await page.addInitScript(watchTheRecord);
    await page.goto('/clean/contest/');
    // A page whose boot was replaced goes on to import the verifier, from repo/, with no check: wait
    // for that too, so the plant fails at once rather than at the timeout. Its worker never imports
    // from repo/, so Chromium's listing of the worker's own modules does not end the wait.
    await page.waitForFunction(
      () =>
        ['refused', 'error', 'verified', 'mismatch'].includes(document.body.dataset.state) ||
        performance.getEntriesByType('resource').some((entry) => new URL(entry.name).pathname.includes('/repo/')),
      null,
      { timeout: WAIT },
    );
    expect(planted, 'the plant changed the module').toBe(true);
    const { fetched, gaps } = await record(page);
    expect(gaps, 'the record of fetches is complete').toEqual([]);
    const seen = await page.evaluate(() => ({
      checked: performance.getEntriesByName('synapse:checked', 'mark').length,
      state: document.body.dataset.state ?? '',
      error: document.body.dataset.error ?? '',
    }));
    expect(ownFetches(fetched, browserName), 'the page fetched nothing from vendor/ or repo/').toEqual([]);
    expect(seen.checked, 'no check ran').toBe(0);
    expect(seen.state).toBe('error');
    expect(seen.error, "the engine's own refusal of the write").toMatch(/read.?only|redefine/i);
  });
}
