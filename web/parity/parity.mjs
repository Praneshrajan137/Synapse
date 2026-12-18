// The parity page: boot the engine, run the checks, show what matched and what did not.
import { startEngine } from '../engine/client.mjs';

const ALL = ['constants', 'bootstrap_stream', 'phi', 'golden_decisions', 'bench', 'dry_run_analysis', 'dry_run_replicates'];
const LABELS = {
  constants: 'Four constants the exactness rules allow, bit for bit',
  bootstrap_stream: "The analysis's random resampling stream",
  phi: 'The exact normal distribution, on 1,200 fixed points',
  golden_decisions: "SYNAPSE's 52 recorded orders on one test day",
  bench: "The speed test's seven fingerprints",
  dry_run_analysis: "The dry run's full statistical analysis, both worlds (1,000 replicates each)",
  dry_run_replicates: 'Ten dry-run replicates, re-run from scratch here',
};

const body = document.body;
const engineStatus = document.getElementById('engine-status');
const status = document.getElementById('status');
const provenanceList = document.getElementById('provenance');
const environmentList = document.getElementById('environment');
const rows = document.querySelector('#results tbody');

const requested = new URLSearchParams(location.search).get('checks');
const checks = requested ? requested.split(',').filter((name) => ALL.includes(name)) : ALL;
// A selection that names no known check runs nothing, and says so: no comparison failed, so it
// must not read as a mismatch (truth session 8, #163's review).
const noneSelected = checks.length === 0;

function addTerm(list, term, value) {
  const dt = document.createElement('dt');
  dt.textContent = term;
  const dd = document.createElement('dd');
  dd.textContent = value;
  list.append(dt, dd);
  return dd;
}

function showProvenance(p) {
  body.dataset.commit = p.commit;
  body.dataset.kernelTree = p.kernel_tree ?? '';
  addTerm(provenanceList, 'Commit', p.commit);
  addTerm(provenanceList, 'Look it up on Software Heritage', p.swh_revision);
  addTerm(provenanceList, "The simulator's folder (synapse_kernel)", p.kernel_tree ?? 'not loaded');
  addTerm(provenanceList, 'The same folder on Software Heritage', p.swh_kernel ?? 'not loaded');
  addTerm(
    provenanceList,
    'Every file of that folder checked by content',
    p.kernel_checked_by_content ? `yes, all ${p.kernel_files}` : 'no: some of its files were not loaded',
  );
  addTerm(
    provenanceList,
    'The confirmatory run ran on commit',
    `${p.confirmatory_commit} (its simulator folder should have the id above: check it on GitHub or Software Heritage)`,
  );
  addTerm(provenanceList, 'Files checked against the published list', String(p.files_checked));
  for (const [path, s] of Object.entries(p.sealed)) {
    addTerm(provenanceList, `Equal to the sealed list ${path}`, `${s.loaded_and_equal} of the files it lists`);
    addTerm(
      provenanceList,
      `SHA-256 of ${path} itself`,
      `${s.sha256} (compare with its Bitcoin timestamp, ${path}.ots: a host that rewrote the list would change this)`,
    );
  }
  if (p.plant) addTerm(provenanceList, 'Test build', `planted fault "${p.plant}" (never in a real build)`);
}

function addRow(name, cells) {
  const tr = document.createElement('tr');
  tr.dataset.check = name;
  const th = document.createElement('th');
  th.scope = 'row';
  th.textContent = LABELS[name] ?? name;
  tr.append(th);
  for (const text of cells) {
    const td = document.createElement('td');
    td.textContent = text;
    tr.append(td);
  }
  rows.append(tr);
  return tr;
}

const engine = startEngine({
  group: 'parity',
  onProgress: (text) => {
    engineStatus.textContent = text;
  },
  onProvenance: showProvenance,
});

try {
  if (noneSelected) {
    const error = new Error(`no known check was selected (${requested}); the checks are ${ALL.join(', ')}`);
    error.unselected = true;
    throw error;
  }
  body.dataset.state = 'verifying';
  const ready = await engine.boot();
  engineStatus.textContent = `Every file matched. Python ${ready.environment.python} with NumPy ${ready.environment.numpy} is running in this browser (${ready.environment.platform}).`;
  for (const [term, value] of Object.entries(ready.environment)) addTerm(environmentList, term, String(value));
  addTerm(environmentList, 'Seconds to get ready', (ready.marks.ready / 1000).toFixed(1));
  body.dataset.state = 'running';
  status.textContent = `Running ${checks.length} checks. The longest take a minute or two.`;
  const run = await engine.parity(checks);
  const comparison = run.result.comparison;
  let allEqual = checks.length > 0;
  for (const name of checks) {
    const c = comparison[name];
    const equal = Boolean(c?.equal);
    allEqual = allEqual && equal;
    const detail = equal ? 'Identical to the laptop, to the last bit' : `Different: ${(c?.first_differences ?? []).join('; ') || 'missing'}`;
    const tr = addRow(name, [detail, String(run.result.seconds[name] ?? '')]);
    tr.dataset.equal = String(equal);
  }
  addTerm(environmentList, 'Kernel re-checked in memory after the run', `${run.result.recheck_files} frozen files, unchanged`);
  const labels = run.result.labels ?? {};
  if (labels.here) {
    const committed = labels['committed W']?.numpy ?? 'unknown';
    addTerm(
      environmentList,
      'The analysis records which NumPy ran it',
      `${labels.here.numpy} here, ${committed} in the committed results. This label is the one field allowed to differ; every number is compared.`,
    );
  }
  body.dataset.verdict = allEqual ? 'equal' : 'mismatch';
  status.textContent = allEqual
    ? 'Every check is identical to the laptop and Linux reference, bit for bit.'
    : 'At least one check differs from the reference. That would be evidence against the published results; the differences are listed below.';
  body.dataset.state = 'done';
} catch (error) {
  body.dataset.state = error.refusal ? 'refused' : 'error';
  body.dataset.error = error.message;
  if (error.commit) {
    body.dataset.commit = error.commit;
    addTerm(provenanceList, 'Commit these files would come from', error.commit);
  }
  const where = error.refusal
    ? 'The engine refused to run: '
    : error.unselected
      ? 'No checks selected: '
      : 'Something went wrong: ';
  engineStatus.textContent = where + error.message;
  status.textContent = 'No check was run.';
}
