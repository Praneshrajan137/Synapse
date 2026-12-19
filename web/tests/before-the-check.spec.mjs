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
// - Positive control: the contest page fetches the verifier and noble's SHA-256 after the check.
//   So each engine's record is shown to list a page's module imports, and an empty list above is a
//   measurement, not blindness.
// Eight plants rewrite the contest page's module in flight, and each shows a rule failing.
import { existsSync, readdirSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const WAIT = 4 * 60 * 1000;
// Any case: the laptop's file system serves VENDOR/ as vendor/.
const FOREIGN = /^(vendor|repo)\//i;
// The pages: each folder of the site that holds an index.html. Each starts an engine.
const PAGES = readdirSync(new URL('../', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && existsSync(new URL(`../${entry.name}/index.html`, import.meta.url)))
  .map((entry) => entry.name)
  .sort();
// What a page imports once its engine's check is done: the positive control.
const AFTER_THE_CHECK = {
  contest: ['repo/scripts/beacon/confirm_core.mjs', 'vendor/noble-hashes/sha2.js'],
};
// The worker's own third-party module imports, with the helpers they import. Chromium alone lists
// these in the page's record, once each (S8-M-51). They are tests/web/test_page_imports.py's
// WORKER_UNCHECKED, without the one the worker imports by import(), which no engine lists in the
// page's record.
const WORKER_OWN_IN_CHROMIUM = new Set([
  'vendor/noble-hashes/_md.js',
  'vendor/noble-hashes/_u64.js',
  'vendor/noble-hashes/legacy.js',
  'vendor/noble-hashes/sha2.js',
  'vendor/noble-hashes/utils.js',
]);

// The page's record: each fetch from the site, as a served path with its start time, and the two
// marks. A path is read as the test server reads a request (scripts/web/serve.py): each segment
// percent-decoded, and the empty ones dropped. So '..//vendor/x.js' and '../%76endor/x.js' count
// as the 'vendor/x.js' they fetch (F-103).
async function record(page) {
  return page.evaluate(() => {
    const at = (name) => performance.getEntriesByName(name, 'mark')[0]?.startTime ?? null;
    const decode = (part) => {
      try {
        return decodeURIComponent(part);
      } catch {
        return part;
      }
    };
    const served = (url) => new URL(url).pathname.split('/').filter(Boolean).map(decode);
    const site = served(location.href)[0];
    const fetched = performance
      .getEntriesByType('resource')
      .map((entry) => ({ parts: served(entry.name), start: entry.startTime }))
      .filter(({ parts }) => parts.length > 1 && parts[0] === site)
      .map(({ parts, start }) => ({ path: parts.slice(1).join('/'), start }));
    return { worker: at('synapse:worker'), checked: at('synapse:checked'), fetched };
  });
}

// The fetches that break a rule, each as "<path> before the worker started" or
// "<path> before the check". In Chromium each of the worker's own modules is excused once, for the
// worker's own fetch, and one that is not listed at all is reported as missing.
function broken({ worker, checked, fetched }, browserName) {
  const excused = new Set(browserName === 'chromium' ? WORKER_OWN_IN_CHROMIUM : []);
  const caught = [];
  for (const { path, start } of fetched.filter((entry) => FOREIGN.test(entry.path))) {
    if (start < worker) caught.push(`${path} before the worker started`);
    else if (start < checked && !excused.delete(path)) caught.push(`${path} before the check`);
  }
  return [...caught, ...[...excused].map((path) => `${path} not listed for the worker (E-TP-48)`)];
}

async function checked(page, name) {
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
  const seen = await record(page);
  expect(seen.worker, 'the page records when its engine started').not.toBeNull();
  return seen;
}

test('every page of the site is walked', () => {
  expect(PAGES).toEqual(expect.arrayContaining(['budget', 'contest', 'parity', 'play']));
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
  // Another spelling of a served file. The test server decodes a request's path and drops its
  // empty segments (scripts/web/serve.py), so each of these fetches noble-curves' utils.js.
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
];

for (const [what, rewrite, caught] of PLANTS) {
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
  });
}
