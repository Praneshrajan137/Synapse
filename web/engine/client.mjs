// The page's side of the engine: start the worker, ask it things, hear its progress.

export function startEngine({ group, onProgress = () => {}, onProvenance = () => {} }) {
  // Two marks in the page's own timeline, which nothing sends anywhere: when the worker starts, and
  // when its check is done. web/tests/before-the-check.spec.mjs measures each page's fetches against
  // them in every engine: nothing from vendor/ or repo/ before the check (truth session 8, F-101).
  performance.mark('synapse:worker');
  const worker = new Worker(new URL('./worker.mjs', import.meta.url), { type: 'module' });
  const pending = new Map();
  let next = 1;
  worker.onmessage = (event) => {
    const message = event.data;
    if (message.type === 'progress') return onProgress(message.text);
    if (message.type === 'provenance') return onProvenance(message.provenance);
    const waiter = pending.get(message.id);
    if (!waiter) return undefined;
    pending.delete(message.id);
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
  };
  function call(type, payload = {}) {
    return new Promise((resolve, reject) => {
      const id = next;
      next += 1;
      pending.set(id, { resolve, reject });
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
    terminate: () => worker.terminate(),
  };
}
