// The page's side of the engine: start the worker, ask it things, hear its progress.

// No page waits in silence (truth session 8, F-96, F-111). A worker that stalls, or dies without an
// error event, never answers, and a page cannot tell it from a slow one: on CI, WebKit's engine
// once stalled inside Pyodide's loadPackage after its check, and the parity page said "Starting
// Python (Pyodide)" for 18 minutes. So while a call is pending, a silence longer than the call's
// patience is reported through onWaiting, naming the step, and the page keeps waiting: a late
// answer still counts, and nothing is sent twice. The next word from the worker ends the report.
// Starting a new worker would fetch the site's files again, which Play never does once it is ready.
export const PATIENCE_MS = 20_000;

// What each call does, and how long the worker may be silent while it does it (F-113). A call's
// patience is the longer of PATIENCE_MS and ten times its longest silence in a healthy run on the
// laptop, in the slowest of three engines, rounded up (truth session 8: the rule is S8-D-11, fixed
// before the measurement, S8-M-71, of 2026-12-20). Too short, and the page would tell a visitor to
// reload a page that is working, which throws its work away: the 20 s that every call had at
// first did so on four of five healthy pages in Firefox. Ten is reasoned, not measured: no phone
// was measured. The boot and Play name their steps as they go; every other call is one
// computation that posts nothing until it ends, so it names its own. A call with no entry is
// refused: none goes untimed.
export const CALLS = Object.freeze({
  boot: { step: '', patienceMs: 90_000 },
  play: { step: '', patienceMs: 90_000 },
  parity: { step: 'Comparing each check with the native reference', patienceMs: 3_300_000 },
  budget: { step: 'Timing one simulated day, twice for each way of ordering', patienceMs: 240_000 },
  'contest:rehearsal': { step: "Deriving the contest's seed", patienceMs: 20_000 },
  'contest:check': { step: "Running the contest's days and comparing each fingerprint", patienceMs: 1_080_000 },
  'proofmap:head': { step: "Reading the attempt's results and their seeds", patienceMs: 20_000 },
  'proofmap:map': { step: 'Rebuilding the confirmatory map from its 100 parts', patienceMs: 360_000 },
});

/** A wait in words: seconds below two minutes, else whole minutes. */
export function duration(ms) {
  const seconds = Math.round(ms / 1000);
  return seconds < 120 ? `${seconds} seconds` : `${Math.round(seconds / 60)} minutes`;
}

/** What a page says while it waits, by default in its own status line. */
export function waitingText(ms, step) {
  const last = step ? ` Its last step: ${step}.` : '';
  return (
    `No word from the simulator for ${duration(ms)} or more.${last} On a slow device it may still ` +
    'be working, so you can keep waiting. If nothing changes, reload the page.'
  );
}

export function startEngine({ group, onProgress = () => {}, onProvenance = () => {}, onWaiting }) {
  // Two marks in the page's own timeline, which nothing sends anywhere: when the worker starts, and
  // when its check is done. web/tests/before-the-check.spec.mjs measures each page's fetches against
  // them in every engine: nothing from vendor/ or repo/ before the check (truth session 8, F-101).
  performance.mark('synapse:worker');
  const worker = new Worker(new URL('./worker.mjs', import.meta.url), { type: 'module' });
  const pending = new Map();
  let next = 1;
  // The step the engine is on; when the worker last said anything, or when a call was sent with
  // none pending; and the silence timed from then while a call is pending.
  let step = '';
  let since = 0;
  let silence;
  let waiting = false;
  // The longest patience of the calls pending: a short call sent while a long one runs must not
  // shorten the long one's.
  const patience = () => Math.max(PATIENCE_MS, ...[...pending.values()].map((waiter) => waiter.patienceMs));
  const report =
    onWaiting ??
    ((ms) => {
      if (ms) onProgress(waitingText(ms, step));
      else if (step) onProgress(step);
    });
  function stalled() {
    silence = undefined;
    waiting = true;
    document.body.dataset.waiting = 'long';
    report(patience(), step);
  }
  function timeSilence() {
    clearTimeout(silence);
    silence = pending.size ? setTimeout(stalled, Math.max(0, since + patience() - performance.now())) : undefined;
  }
  // Any word from the worker ends a report, and times the silence afresh while a call is pending.
  function heard() {
    since = performance.now();
    if (waiting) {
      waiting = false;
      delete document.body.dataset.waiting;
      report(0, step);
    }
    timeSilence();
  }
  worker.onmessage = (event) => {
    const message = event.data;
    if (message.type === 'progress') {
      step = message.text;
      heard();
      return onProgress(message.text);
    }
    if (message.type === 'provenance') {
      heard();
      return onProvenance(message.provenance);
    }
    const waiter = pending.get(message.id);
    pending.delete(message.id);
    heard();
    if (!waiter) return undefined;
    if (message.type === 'error') {
      const error = new Error(message.message);
      error.refusal = message.refusal;
      error.path = message.path;
      error.commit = message.commit;
      waiter.reject(error);
    } else {
      waiter.resolve(message);
    }
    return undefined;
  };
  worker.onerror = (event) => {
    for (const waiter of pending.values()) waiter.reject(new Error(`The engine stopped: ${event.message}`));
    pending.clear();
    heard();
  };
  function call(type, payload = {}) {
    const name = payload.action === undefined ? type : `${type}:${payload.action}`;
    const entry = (key) => (Object.hasOwn(CALLS, key) ? CALLS[key] : undefined);
    const known = entry(name) ?? entry(type);
    if (!known) return Promise.reject(new Error(`the engine has no patience for a ${name} call, so it would go untimed`));
    return new Promise((resolve, reject) => {
      const id = next;
      next += 1;
      // A silence runs from the worker's last word, or from this call if none was pending. Sending
      // is not hearing: a call sent while another waits keeps that silence's start, and the
      // longest patience of the two.
      if (!pending.size) since = performance.now();
      pending.set(id, { resolve, reject, patienceMs: known.patienceMs });
      step = known.step || step;
      if (!waiting) timeSilence();
      worker.postMessage({ id, type, ...payload });
    });
  }
  // Frozen, so a page's own code cannot write over what the engine does: a write to it throws where
  // it is made, before the boot, in every engine (truth session 8, F-118; three plants in
  // web/tests/before-the-check.spec.mjs). tests/web/test_page_imports.py reads a page's form only.
  return Object.freeze({
    boot: () =>
      call('boot', { group }).then((answer) => {
        performance.mark('synapse:checked');
        return answer;
      }),
    parity: (checks) => call('parity', { checks }),
    budget: () => call('budget'),
    play: (action, payload) => call('play', { action, payload }),
    contest: (action, payload) => call('contest', { action, payload }),
    proofmap: (action, payload) => call('proofmap', { action, payload }),
    terminate: () => {
      clearTimeout(silence);
      worker.terminate();
    },
  });
}
