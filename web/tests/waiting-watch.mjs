// The waiting alarm's false-alarm guard (truth session 8, F-111). A page says it is still waiting
// (data-waiting="long") when its engine has been silent for longer than the step's patience
// (engine/client.mjs). On a healthy run that must never happen: a false alarm tells a visitor to
// reload a page that is working, which throws its work away. Each page's healthy-run test watches
// the attribute from before the page loads, and fails if it was ever set. The watch is on the
// document itself. In Chromium and WebKit an init script runs before the page's <html> element
// exists, so a watch on document.documentElement threw a TypeError there and never started, and
// this guard could not have failed; Firefox has the element by then (measured 2026-12-20, truth
// session 8, F-115). waiting.spec.mjs is its positive control: on the stall site the watch must
// see the alarm, in every engine.
export async function watchWaiting(page) {
  await page.addInitScript(() => {
    window.synapseWaitingSeen = [];
    new MutationObserver((records) => {
      for (const record of records) {
        if (record.target.dataset?.waiting === 'long') window.synapseWaitingSeen.push(performance.now());
      }
    }).observe(document, { attributes: true, subtree: true, attributeFilter: ['data-waiting'] });
  });
}

export async function waitingSeen(page) {
  return page.evaluate(() => window.synapseWaitingSeen.length);
}
