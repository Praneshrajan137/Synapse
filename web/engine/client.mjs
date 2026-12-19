// The page's side of the engine: start the worker, ask it things, hear its progress.

// No page waits in silence (truth session 8, F-96, F-111). A worker that stalls, or dies without an
// error event, never answers, and a page cannot tell it from a slow one: on CI, WebKit's engine
// once stalled inside Pyodide's loadPackage after its check, and the parity page said "Starting
// Python (Pyodide)" for 18 minutes. So while a call is pending, PATIENCE_MS with no word from the
// worker is reported through onWaiting, with the last step the worker named, and the page keeps
// waiting: a late answer still counts, and nothing is sent twice. The next word from the worker
// ends the report. Starting a new worker would fetch the site's files again, which Play never does
// once it is ready.
export const PATIENCE_MS = 20_000;

/** What a page says while it waits, by default in its own status line. */
export function waitingText(seconds, step) {
  const last = step ? ` Its last step: ${step}.` : '';
  return (
    `No word from the simulator for ${seconds} seconds or more.${last} On a slow device it may still ` +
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
  // The last step the worker named, and the silence timed while a call is pending.
  let step = '';
  let silence;
  let waiting = false;
  const report =
    onWaiting ??
    ((seconds) => {
      if (seconds) onProgress(waitingText(seconds, step));
      else if (step) onProgress(step);
    });
  function stalled() {
    silence = undefined;
    waiting = true;
    document.body.dataset.waiting = 'long';
    report(PATIENCE_MS / 1000, step);
  }
  // Any word from the worker ends a report, and times the silence afresh while a call is pending.
  function heard() {
    clearTimeout(silence);
    silence = undefined;
    if (waiting) {
      waiting = false;
      delete document.body.dataset.waiting;
      report(0, step);
    }
    if (pending.size) silence = setTimeout(stalled, PATIENCE_MS);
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
    return new Promise((resolve, reject) => {
      const id = next;
      next += 1;
      pending.set(id, { resolve, reject });
      // Timed from when it is sent, unless a silence is already being timed or reported.
      if (silence === undefined && !waiting) silence = setTimeout(stalled, PATIENCE_MS);
      worker.postMessage({ id, type, ...payload });
    });
  }
  return {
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
  };
}
