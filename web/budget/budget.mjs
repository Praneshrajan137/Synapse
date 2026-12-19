// Stage C's page: first load, then each arm's cold and warm simulated day (truth session 8).
import { startEngine } from '../engine/client.mjs';

const body = document.body;
const status = document.getElementById('status');
const results = document.getElementById('results');

function show(term, value) {
  const dt = document.createElement('dt');
  dt.textContent = term;
  const dd = document.createElement('dd');
  dd.textContent = value;
  results.append(dt, dd);
}

function pageBytes() {
  let transfer = 0;
  let decoded = 0;
  for (const entry of [...performance.getEntriesByType('navigation'), ...performance.getEntriesByType('resource')]) {
    transfer += entry.transferSize ?? 0;
    decoded += entry.decodedBodySize ?? 0;
  }
  return { transfer, decoded };
}

const engine = startEngine({ group: 'budget', onProgress: (text) => { status.textContent = text; } });
try {
  body.dataset.state = 'loading';
  const ready = await engine.boot();
  const loadSeconds = performance.now() / 1000;
  status.textContent = 'Timing one simulated day, twice for each way of ordering.';
  body.dataset.state = 'timing';
  const run = await engine.budget();
  const worker = { transfer: 0, decoded: 0 };
  for (const r of run.resources) {
    worker.transfer += r.transfer ?? 0;
    worker.decoded += r.decoded ?? 0;
  }
  const page = pageBytes();
  const record = {
    user_agent: navigator.userAgent,
    hardware_concurrency: navigator.hardwareConcurrency ?? null,
    first_load_seconds: loadSeconds,
    worker_marks_ms: ready.marks,
    first_load_bytes: { transfer: page.transfer + worker.transfer, decoded: page.decoded + worker.decoded },
    resources: run.resources.length,
    heap_bytes: run.heap_bytes,
    environment: ready.environment,
    ...run.result,
  };
  body.dataset.result = JSON.stringify(record);
  show('First load, until the simulator is checked and ready', `${loadSeconds.toFixed(1)} s`);
  show('Downloaded for it', `${(record.first_load_bytes.decoded / 1e6).toFixed(1)} MB`);
  for (const [name, arm] of Object.entries(run.result.arms)) {
    const label = name === 'rule' ? 'The strong rule' : 'SYNAPSE';
    show(`${label}: first run in this tab, per simulated day (cold)`, `${arm.cold_day_seconds.toFixed(3)} s`);
    show(`${label}: a further simulated day (warm)`, `${arm.warm_day_seconds.toFixed(3)} s`);
  }
  show('Memory the simulator used (WebAssembly heap)', `${(run.heap_bytes / 1e6).toFixed(0)} MB`);
  const worst = Math.max(...Object.values(run.result.arms).flatMap((a) => [a.cold_day_seconds, a.warm_day_seconds]));
  status.textContent = worst < 3
    ? `Every simulated day took under 3 seconds here (the slowest: ${worst.toFixed(3)} s).`
    : `A simulated day took ${worst.toFixed(3)} s here: over the 3-second goal.`;
  body.dataset.state = 'done';
} catch (error) {
  body.dataset.state = error.refusal ? 'refused' : 'error';
  body.dataset.error = error.message;
  status.textContent = `Something went wrong: ${error.message}`;
}
