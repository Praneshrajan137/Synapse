// No page waits in silence (truth session 8, F-96, F-111). On CI, WebKit's engine once stalled
// inside Pyodide's loadPackage, after its check: no answer came and no error, and the parity page
// said "Starting Python (Pyodide)" for 18 minutes. The stall plant's engine stalls at that step,
// with no error (scripts/web/assemble.py). Every page that starts an engine must say, within the
// boot's patience (engine/client.mjs, CALLS), that it is still waiting, and name the step it waits
// on. The pages are the site's own folders, so a new page is held to this without being listed. It
// is also the positive control of waiting-watch.mjs, the watch each healthy run uses to show it
// never said so (F-113, F-115): here the watch must see what the page said.
import { existsSync, readdirSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import { CALLS, duration } from '../engine/client.mjs';
import { waitingSeen, watchWaiting } from './waiting-watch.mjs';

const PAGES = readdirSync(new URL('../', import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory() && existsSync(new URL(`../${entry.name}/index.html`, import.meta.url)))
  .map((entry) => entry.name)
  .sort();
const STEP = 'Starting Python (Pyodide)';
const PATIENCE = CALLS.boot.patienceMs;
const SAID = `No word from the simulator for ${duration(PATIENCE)} or more`;

test('every page of the site is held to it', () => {
  expect(PAGES).toEqual(expect.arrayContaining(['budget', 'contest', 'parity', 'play', 'proof']));
});

test('every page says it is still waiting when its engine stalls, and names the step', async ({ context }) => {
  test.setTimeout(PATIENCE + 3 * 60 * 1000);
  const opened = await Promise.all(
    PAGES.map(async (name) => {
      const page = await context.newPage();
      await watchWaiting(page);
      await page.goto(`/plant-stall/${name}/`);
      return { name, page };
    }),
  );
  const heard = await Promise.all(
    opened.map(async ({ name, page }) => {
      const waiting = await page
        .waitForFunction(() => document.body.dataset.waiting === 'long', null, { timeout: PATIENCE + 60_000 })
        .then(
          () => true,
          () => false,
        );
      const text = await page.evaluate(() => document.body.innerText);
      const seen = (await waitingSeen(page)) > 0;
      return { name, waiting, said: text.includes(SAID), step: text.includes(STEP), seen };
    }),
  );
  expect(heard).toEqual(PAGES.map((name) => ({ name, waiting: true, said: true, step: true, seen: true })));
});
