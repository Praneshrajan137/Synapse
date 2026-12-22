// The proof page (truth session 8, G): the confirmatory attempt's map, rebuilt in the browser,
// byte for byte. The engine's worker checks every file against the commit and the sealed sums, the
// beacon verifier among them (sealed in SHA256SUMS-BLIND, which this page requires: F-99), and
// fetches each noble module with the SRI hash the lock pins; only then does this page import the
// verifier or noble's SHA-256, by import(), through the contest page's own import map (one hash in
// the CSP covers both pages). It imports nothing third-party statically: a static import is loaded
// before the worker's check, and a changed one would stop the whole page with no refusal by name
// (F-98; tests/web/test_page_imports.py holds every page to this).
// The map is rebuilt in the worker by synapse_web/proofmap.py, which mirrors
// `python -m scripts.proof_map --check` with two substitutions, both named on the page (S8-D-07):
// numpy's version is recorded rather than refused, and the round's signature is verified here,
// with noble, rather than by py_ecc. The signature is read from the committed results: the
// attempt boundary's one sanctioned exception, the map's own recompute.
import { startEngine } from '../engine/client.mjs';

// noble's SHA-256, imported after the engine's check (F-98).
let sha256;

const $ = (id) => document.getElementById(id);
const body = document.body;

function status(text) {
  $('status').textContent = text;
}

function fail(state, message) {
  body.dataset.state = state;
  body.dataset.error = message;
  status(state === 'refused' ? `Refused: ${message}` : `The check could not run: ${message}`);
}

// One of this page's own checks failing: a refusal, named as the engine's refusals are. Each is
// shown on its plant (proof-signature, proof-seed, proof-substituted; F-119).
function refusal(message) {
  return Object.assign(new Error(message), { refusal: true });
}

function cell(text, tag = 'td') {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function addTerm(list, term, value) {
  const dt = document.createElement('dt');
  dt.textContent = term;
  const dd = document.createElement('dd');
  dd.textContent = value;
  list.append(dt, dd);
}

// The first 8 bytes, big-endian, of SHA-256(label || parts), shifted right by one bit.
function seedFrom(text, ...parts) {
  const label = new TextEncoder().encode(text);
  const data = new Uint8Array(label.length + parts.reduce((total, part) => total + part.length, 0));
  data.set(label, 0);
  let offset = label.length;
  for (const part of parts) {
    data.set(part, offset);
    offset += part.length;
  }
  const digest = sha256(data);
  return new DataView(digest.buffer, digest.byteOffset, 8).getBigUint64(0) >> 1n;
}

// PREREG-1 section 5: replicate j's seed, from "synapse/prereg-1/confirm/" || sig || j as 8
// bytes, big-endian; independently of the runner's Python (scripts/confirm/run.py, confirm_seed).
function replicateSeed(signature, j) {
  const index = new Uint8Array(8);
  new DataView(index.buffer).setBigUint64(0, BigInt(j));
  return seedFrom('synapse/prereg-1/confirm/', signature, index);
}

// PREREG-1 section 7: the bootstrap's generator, from "synapse/prereg-1/bootstrap/" || sig;
// independently of the analysis's Python (synapse_kernel/proof/analysis.py, bootstrap_seed).
function bootstrapSeed(signature) {
  return seedFrom('synapse/prereg-1/bootstrap/', signature);
}

// The commit these files were checked against, for a visitor to look up elsewhere: the page
// cannot vouch for itself (F-72).
function showProvenance(p) {
  body.dataset.buildCommit = p.commit;
  const line = $('build-commit');
  line.textContent = `This page's files were checked against commit ${p.commit}; look it up on GitHub or Software Heritage.`;
  line.hidden = false;
  const list = $('provenance');
  addTerm(list, 'Commit', p.commit);
  addTerm(list, 'Look it up on Software Heritage', p.swh_revision);
  addTerm(list, "The simulator's folder (synapse_kernel)", p.kernel_tree ?? 'not loaded');
  addTerm(list, 'Every file of that folder checked by content', p.kernel_checked_by_content ? `yes, all ${p.kernel_files}` : 'no: some of its files were not loaded');
  addTerm(list, 'The confirmatory run ran on commit', p.confirmatory_commit);
  addTerm(list, 'Files checked against the published list', String(p.files_checked));
  const changed = [];
  for (const [path, s] of Object.entries(p.sealed)) {
    addTerm(list, `Equal to the sealed list ${path}`, `${s.loaded_and_equal} of the files it lists`);
    for (const c of s.changed_by_design ?? []) {
      changed.push(c.file);
      addTerm(list, `Changed by design after the round, as ${path} says it would be`, `${c.file}: sealed SHA-256 ${c.sealed}, now ${c.now}`);
    }
  }
  body.dataset.changedByDesign = changed.join(',');
}

function renderHead(head, verified, seedJs, bootstrapJs, verifier) {
  $('attempt').textContent = `${head.attempt}, whose record (${head.attempt_record.path}, created ${head.attempt_record.created_utc}) is sealed in SHA256SUMS-BLIND`;
  $('round').textContent = `${head.round}, emitted ${new Date(verifier.emittedAt(head.round) * 1000).toISOString()}`;
  $('signature').textContent = head.signature;
  $('verified').textContent = verified ? "Yes, by the beacon's public key" : 'No';
  $('seed-js').textContent = seedJs;
  $('seed-run').textContent = head.worlds.W.replicate_0_seed;
  $('bootstrap-js').textContent = bootstrapJs;
  $('bootstrap-run').textContent = head.worlds.W.bootstrap_seed;
  $('checks').hidden = false;
}

// True when every file is the published one and no published file is left unmade.
function renderMap(result) {
  const rows = $('file-rows');
  rows.replaceChildren();
  $('map').hidden = false;
  if (result.refused) {
    const { results, problems, first } = result.refused;
    body.dataset.refused = results;
    body.dataset.problems = problems.join(',');
    $('verdict').textContent = `Mismatch. The published results ${results} are not what the 100 files give, in: ${problems.join(', ')}. ${first ? `First difference: ${first}.` : ''} No file of the map was rebuilt from them.`.trim();
    return false;
  }
  for (const file of result.files) {
    const tr = document.createElement('tr');
    tr.dataset.equal = String(file.equal);
    tr.dataset.file = file.file;
    tr.append(cell(file.file, 'th'));
    tr.firstChild.scope = 'row';
    const same = file.equal ? 'Yes, byte for byte' : `No: the first differing byte is at offset ${file.first_byte}`;
    tr.append(cell(same), cell(file.sha256), cell(file.committed_sha256 ?? 'not published'));
    rows.append(tr);
  }
  const different = result.files.filter((file) => !file.equal).map((file) => file.file);
  body.dataset.files = String(result.files.length - different.length);
  body.dataset.mismatched = different.join(',');
  const numpy = Object.values(result.substituted.numpy);
  $('numpy-recorded').textContent = [...new Set(numpy.map((n) => n.recorded))].join(', ');
  $('numpy-here').textContent = [...new Set(numpy.map((n) => n.here))].join(', ');
  $('seconds').textContent = `${result.seconds.toFixed(1)} s`;
  if (result.equal) {
    $('verdict').textContent = `All ${result.files.length} files of the map are exactly the published ones, byte for byte.`;
  } else {
    const extra = result.extra.length ? ` Published but not made by the build: ${result.extra.join(', ')}.` : '';
    $('verdict').textContent = `Mismatch. ${different.length ? `Files that differ: ${different.join(', ')}.` : ''}${extra}`.trim();
  }
  return result.equal;
}

function renderClaims(result) {
  $('headline').textContent = result.headline;
  const list = $('claim-list');
  list.replaceChildren();
  for (const claim of ['C1', 'C2', 'C3']) {
    const item = document.createElement('li');
    item.textContent = result.claims.W[claim];
    list.append(item);
  }
  const compare = document.createElement('li');
  compare.textContent = result.world_compare;
  list.append(compare);
  $('claims').hidden = false;
}

const engine = startEngine({ group: 'proof', onProgress: status, onProvenance: showProvenance });
let verifier;
try {
  await engine.boot();
} catch (error) {
  fail(error.refusal ? 'refused' : 'error', error.message);
  throw error;
}
try {
  ({ sha256 } = await import('../vendor/noble-hashes/sha2.js'));
  // A literal path, so tests/web/test_page_imports.py reads what is imported, and when.
  verifier = await import('../repo/scripts/beacon/confirm_core.mjs');
} catch (error) {
  fail('refused', `the beacon verifier did not load: ${error.message}`);
  throw error;
}
try {
  const { result: head } = await engine.proofmap('head', {});
  // A signature that is not hexadecimal bytes cannot be checked at all: a refusal of what was
  // published, not a failure to run (F-122, shown on the plant proof-signature-hex).
  let signature;
  try {
    signature = verifier.hexToBytes(head.signature);
  } catch {
    throw refusal('the published signature is not lowercase hex of even length');
  }
  const verified = verifier.verifyRound(head.round, head.signature);
  const seedJs = replicateSeed(signature, 0).toString();
  const bootstrapJs = bootstrapSeed(signature).toString();
  renderHead(head, verified, seedJs, bootstrapJs, verifier);
  const worlds = Object.values(head.worlds);
  const seedsAgree = worlds.every((w) => w.round === head.round && w.replicate_0_seed === seedJs && w.bootstrap_seed === bootstrapJs);
  body.dataset.verified = String(verified);
  body.dataset.seeds = seedsAgree ? 'agree' : 'disagree';
  if (!verified) throw refusal("the round's signature does not verify");
  if (!seedsAgree) throw refusal('JavaScript and the run derive different seeds');
  body.dataset.state = 'running';
  status('Recomputing both worlds from the 100 files and rebuilding the map: about a minute.');
  const { result } = await engine.proofmap('map', {});
  if (!result.refused && result.substituted.signature !== head.signature) {
    throw refusal('the map was recomputed from a signature other than the one verified here');
  }
  const equal = renderMap(result);
  if (!result.refused) renderClaims(result);
  body.dataset.state = equal ? 'verified' : 'mismatch';
  status(equal ? 'Every check passed.' : 'A check failed: see below.');
} catch (error) {
  fail(error.refusal ? 'refused' : 'error', error.message);
}
