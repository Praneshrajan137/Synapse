// The engine: a module Web Worker that checks what it is given, then runs the frozen kernel in
// Pyodide (truth session 8, stages A and B).
//
// Every fetch the worker makes is held to what it checks. Before the check it may fetch only the
// repository files its page's group lists, and provenance.mjs checks each. After it, it may fetch
// the third-party files the checked lock pins, each with the SRI hash the lock gives, so the
// browser itself refuses altered bytes. The served manifest's own list of them binds nothing, so
// the worker never fetches by it (truth session 8, F-108). Any other URL is refused.
//
// Module imports are not fetches, and a worker has no import map, so the modules the worker
// imports run unchecked here, in every engine: noble's vendor/noble-hashes/legacy.js and
// vendor/noble-hashes/sha2.js (with the helpers they import), which hash.mjs computes every check
// with, and Pyodide's vendor/pyodide/pyodide.mjs, which loads Pyodide's JavaScript half
// (pyodide.asm.mjs). They are the engine's own code, as this file is: each is pinned in the lock
// and checked by scripts/web/verify_served.py, not here (truth session 8, F-98;
// tests/web/test_page_imports.py holds this list to the imports).
import { Refusal, VERIFYING, verify } from './provenance.mjs';

const realFetch = self.fetch.bind(self);
// The one NumPy wheel the lock pins (web/vendor.lock.json; tests/web/test_assemble.py holds the
// two equal). The engine loads this name only, and only once the checked lock pins it (truth
// session 8, #163's review; F-108).
const WHEEL = 'vendor/wheels/numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl';
const allowed = new Map();
const SITE = new URL('../', self.location.href);
let pyodide = null;
let files = null;

function post(message) {
  self.postMessage(message);
}

function guardFetches() {
  self.fetch = (input, init) => {
    const options = init ?? {};
    const url = new URL(input instanceof Request ? input.url : String(input), self.location.href).href;
    // The engine only ever reads: any other method is refused before it leaves (truth session 8,
    // P7: a POST to a listed file would otherwise pass both this guard and the CSP). Only an absent
    // method falls back to the Request's own, or GET. A given one, null included, is checked as
    // fetch would send it: fetch sends null as the method "null" (CodeRabbit on #166).
    const given = options.method !== undefined ? options.method : input instanceof Request ? input.method : 'GET';
    const method = String(given).toUpperCase();
    if (method !== 'GET') return Promise.reject(new TypeError(`the engine refused a ${method} to ${url}: it only reads`));
    const rule = allowed.get(url);
    if (!rule) {
      return Promise.reject(new TypeError(`the engine refused ${url}: it is neither a file of this page's group nor one the checked lock pins`));
    }
    return realFetch(url, rule.integrity ? { ...options, integrity: rule.integrity } : options);
  };
}


async function boot(group) {
  const t0 = performance.now();
  const marks = {};
  const manifest = await (await realFetch(new URL('manifest.json', SITE))).json();
  const listed = manifest.groups?.[group];
  // A served group is the host's, so only a path that resolves inside repo/ is allowed: "..", a
  // backslash or a percent-encoded ".." would resolve outside it and be fetched before any check
  // refused it (CodeRabbit on #169; shown on the plant groups-outside).
  const repo = new URL('repo/', SITE).href;
  const outside = [];
  for (const path of Array.isArray(listed) ? listed : []) {
    const url = typeof path === 'string' ? new URL(`repo/${path}`, SITE).href : repo;
    if (url.startsWith(repo) && url !== repo) allowed.set(url, {});
    else outside.push(String(path));
  }
  if (outside.length > 0) {
    throw new Refusal(
      'manifest.json',
      `its group lists paths that resolve outside repo/, so the engine fetched none of them: ${outside.join(', ')}`,
    );
  }
  guardFetches();
  const checked = await verify(
    manifest,
    group,
    async (path) => new Uint8Array(await (await self.fetch(new URL(`repo/${path}`, SITE))).arrayBuffer()),
    (done, total) => post({ type: 'progress', text: `Checked ${done} of ${total} files against the manifest` }),
  );
  files = checked.files;
  for (const [served, pin] of checked.vendor) {
    allowed.set(new URL(served, SITE).href, { integrity: pin.sri });
  }
  if (VERIFYING.has(group)) {
    // The page imports the beacon verifier's noble modules itself, and WebKit does not hold an
    // import map to its integrity (truth session 8, F-76). So the worker fetches each of them
    // first, with the lock's SRI hash, which every engine enforces on fetch: a changed one is
    // refused here, by name, before the page imports anything (P7).
    for (const served of [...checked.vendor.keys()].filter((p) => p.startsWith('vendor/noble-')).sort()) {
      try {
        await (await self.fetch(new URL(served, SITE))).arrayBuffer();
      } catch (error) {
        throw new Refusal(served, `the browser refused it: its bytes are not the SHA-256 the lock pins (${error.message})`, manifest.commit);
      }
    }
  }
  marks.verified = performance.now() - t0;
  post({ type: 'provenance', provenance: checked.provenance });

  post({ type: 'progress', text: 'Starting Python (Pyodide)' });
  const { loadPyodide } = await import('../vendor/pyodide/pyodide.mjs');
  pyodide = await loadPyodide({ indexURL: new URL('vendor/pyodide/', SITE).href });
  marks.pyodide = performance.now() - t0;
  if (!checked.vendor.has(WHEEL)) {
    throw new Refusal(WHEEL, 'the checked lock does not pin the NumPy wheel this engine loads', manifest.commit);
  }
  const wheel = WHEEL;
  const failures = [];
  await pyodide.loadPackage(new URL(wheel, SITE).href, {
    messageCallback: () => {},
    errorCallback: (text) => failures.push(String(text)),
  });
  // loadPackage reports a failed download through its callback and resolves anyway. A wheel whose
  // bytes are not the SHA-256 the lock pins is refused by the browser (its fetch carries the SRI
  // hash); stop here and name it, rather than fail later as a missing module (truth session 8, F-77).
  if (!Object.hasOwn(pyodide.loadedPackages, 'numpy')) {
    const detail = failures.join('; ') || 'no detail given';
    throw new Refusal(wheel, `NumPy did not load from it; a wheel whose bytes are not the SHA-256 the lock pins is refused by the browser (${detail})`, manifest.commit);
  }
  marks.numpy = performance.now() - t0;
  for (const [path, bytes] of files) {
    const target = `/home/pyodide/repo/${path}`;
    pyodide.FS.mkdirTree(target.slice(0, target.lastIndexOf('/')));
    pyodide.FS.writeFile(target, bytes);
  }
  marks.written = performance.now() - t0;
  post({ type: 'progress', text: 'Checking the kernel in memory' });
  const environment = JSON.parse(
    await pyodide.runPythonAsync(
      [
        'import json, sys',
        'sys.path.insert(0, "/home/pyodide/repo")',
        'from synapse_web import boot',
        'json.dumps(boot.prepare(), sort_keys=True, separators=(",", ":"))',
      ].join('\n'),
    ),
  );
  marks.ready = performance.now() - t0;
  return { provenance: checked.provenance, environment, marks, heap_bytes: pyodide._module.HEAP8.buffer.byteLength };
}

async function parity(checks) {
  const reference = files.get('web/parity/native.json');
  if (!reference) throw new Refusal('web/parity/native.json', 'the native reference was not loaded');
  pyodide.globals.set('_checks', pyodide.toPy(checks));
  pyodide.globals.set('_reference', new TextDecoder().decode(reference));
  const t0 = performance.now();
  const out = await pyodide.runPythonAsync('from synapse_web import parity\nparity.run_in_browser(list(_checks), _reference)');
  return { result: JSON.parse(out), seconds: (performance.now() - t0) / 1000, heap_bytes: pyodide._module.HEAP8.buffer.byteLength };
}

// Stage C: each arm's cold and warm simulated day, and every byte this worker fetched.
async function budget() {
  const out = await pyodide.runPythonAsync(
    'import json\nfrom synapse_web import budget\njson.dumps(budget.measure(), sort_keys=True, separators=(",", ":"))',
  );
  const resources = performance.getEntriesByType('resource').map((entry) => ({
    name: new URL(entry.name).pathname,
    transfer: entry.transferSize,
    encoded: entry.encodedBodySize,
    decoded: entry.decodedBodySize,
  }));
  return { result: JSON.parse(out), heap_bytes: pyodide._module.HEAP8.buffer.byteLength, resources };
}

// Stages D and E and G: one game of Play (synapse_web/play.py), the contest's reveal
// (synapse_web/contest.py) and the confirmatory map rebuilt (synapse_web/proofmap.py), entirely in
// this worker. No fetch happens here: everything they need was loaded and checked at boot. Each
// module answers only the actions listed for it.
const ACTIONS = {
  play: new Set(['new', 'submit', 'results']),
  contest: new Set(['rehearsal', 'check']),
  proofmap: new Set(['head', 'map']),
};
async function handle(module, action, payload) {
  if (!Object.hasOwn(ACTIONS, module) || !ACTIONS[module].has(action)) {
    throw new Error(`unknown ${module} action ${action}`);
  }
  pyodide.globals.set('_call_action', action);
  pyodide.globals.set('_call_payload', JSON.stringify(payload ?? {}));
  const out = await pyodide.runPythonAsync(`from synapse_web import ${module} as _m\n_m.handle(_call_action, _call_payload)`);
  return { result: JSON.parse(out) };
}

self.onmessage = async (event) => {
  const { id, type } = event.data;
  try {
    if (type === 'boot') post({ id, type: 'ready', ...(await boot(event.data.group)) });
    else if (type === 'parity') post({ id, type: 'parity', ...(await parity(event.data.checks)) });
    else if (type === 'budget') post({ id, type: 'budget', ...(await budget()) });
    else if (Object.hasOwn(ACTIONS, type)) post({ id, type, ...(await handle(type, event.data.action, event.data.payload)) });
    else throw new Error(`unknown request ${type}`);
  } catch (err) {
    const message = String(err?.message ?? err);
    post({
      id,
      type: 'error',
      message,
      // A refusal is a check that worked: a file not the manifest's, or the frozen kernel changed.
      refusal: err instanceof Refusal || message.includes('FrozenKernelError'),
      path: err?.path ?? null,
      commit: err?.commit ?? null,
    });
  }
};
