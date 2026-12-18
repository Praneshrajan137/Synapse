// The contest's reveal, rehearsed (truth session 8, stage E): the page side. The engine's worker
// checks every file against the commit and the sealed sums, the beacon verifier among them (sealed
// in SHA256SUMS-BLIND); only then does this page import the verifier. The page's import map pins
// the SHA-256 of the verifier and of each module it imports; Chromium and Firefox enforce that,
// WebKit does not (measured, truth session 8), so there the worker's check is the one that holds.
// The days are run in the worker (synapse_web/contest.py).
import { startEngine } from '../engine/client.mjs';
import { sha256 } from '../vendor/noble-hashes/sha2.js';

const VERIFIER = '../repo/scripts/beacon/confirm_core.mjs';
const DEFAULT_LAST_DAY = 6;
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

function cell(text, tag = 'td') {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

// CONTEST-PROTOCOL.md section 3, independently of the simulator's Python.
function contestSeed(signature, commit) {
  const label = new TextEncoder().encode('synapse/contest-1/');
  const data = new Uint8Array(label.length + signature.length + commit.length);
  data.set(label, 0);
  data.set(signature, label.length);
  data.set(commit, label.length + signature.length);
  const digest = sha256(data);
  return new DataView(digest.buffer, digest.byteOffset, 8).getBigUint64(0) >> 1n;
}

function renderDays(result) {
  const rows = $('day-rows');
  rows.replaceChildren();
  for (const day of result.days) {
    const tr = document.createElement('tr');
    tr.dataset.equal = String(day.equal);
    tr.append(cell(String(day.day), 'th'));
    tr.firstChild.scope = 'row';
    tr.append(cell(day.digest), cell(day.reference), cell(day.equal ? 'Yes' : `No: ${day.difference}`));
    rows.append(tr);
  }
  const different = result.days.filter((day) => !day.equal);
  const header = Object.entries(result.header).filter(([, same]) => !same).map(([name]) => name);
  const last = result.days.length - 1;
  if (result.equal) {
    $('verdict').textContent =
      `All ${result.days.length} days, 0 to ${last}, have exactly the authors' fingerprints (${result.seconds.toFixed(1)} s, including the 6 warm-up days the stores run first).`;
  } else {
    const named = different.map((day) => day.day).join(', ');
    $('verdict').textContent =
      `Mismatch. ${header.length ? `Differs in: ${header.join(', ')}. ` : ''}${different.length ? `Days with a different fingerprint: ${named}.` : ''}`;
  }
  body.dataset.days = String(result.days.length);
  body.dataset.mismatched = different.map((day) => day.day).join(',');
}

async function reveal(engine, lastDay) {
  status(`Running days 0 to ${lastDay} in your browser.`);
  body.dataset.state = 'running';
  const { result } = await engine.contest('check', { upto: lastDay });
  renderDays(result);
  $('days').hidden = false;
  body.dataset.state = result.equal ? 'verified' : 'mismatch';
  status(result.equal ? 'Every check passed.' : 'A check failed: see the days below.');
  return result;
}

const engine = startEngine({
  group: 'contest',
  onProgress: status,
  // The commit this page's files were checked against, for a visitor to look up elsewhere: the
  // page cannot vouch for itself (F-72, P7). It is not the stand-in commit inside the seed.
  onProvenance: (p) => {
    body.dataset.buildCommit = p.commit;
    const line = $('build-commit');
    line.textContent = `This page's files were checked against commit ${p.commit}; look it up on GitHub or Software Heritage. (The commit in the seed below is a separate stand-in.)`;
    line.hidden = false;
  },
});
let verifier;
try {
  await engine.boot();
} catch (error) {
  fail(error.refusal ? 'refused' : 'error', error.message);
  throw error;
}
try {
  verifier = await import(VERIFIER);
} catch (error) {
  fail('refused', `the beacon verifier did not load: ${error.message}`);
  throw error;
}
try {
  const { result: shown } = await engine.contest('rehearsal', {});
  const signature = verifier.hexToBytes(shown.signature);
  const commit = verifier.hexToBytes(shown.commit);
  const verified = verifier.verifyRound(shown.round, shown.signature);
  const seedJs = contestSeed(signature, commit).toString();
  const genesisJs = verifier.bytesToHex(sha256(commit));
  $('round').textContent = `${shown.round}, emitted ${new Date(verifier.emittedAt(shown.round) * 1000).toISOString()}`;
  $('signature').textContent = shown.signature;
  $('verified').textContent = verified ? 'Yes, by the beacon\'s public key' : 'No';
  $('commit').textContent = shown.commit;
  $('seed-js').textContent = seedJs;
  $('seed-py').textContent = shown.seed;
  $('genesis').textContent = genesisJs;
  $('checks').hidden = false;
  body.dataset.verified = String(verified);
  body.dataset.seed = seedJs === shown.seed ? 'agree' : 'disagree';
  if (!verified) throw new Error('the round\'s signature does not verify');
  if (seedJs !== shown.seed || genesisJs !== shown.genesis) {
    throw new Error('JavaScript and the simulator derive different seeds');
  }
  const first = await reveal(engine, DEFAULT_LAST_DAY);
  if (first.seed !== seedJs) throw new Error('the reveal ran on a different seed');
  const button = $('all-days');
  button.disabled = false;
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      await reveal(engine, shown.days - 1);
    } catch (error) {
      fail('error', error.message);
    }
  });
} catch (error) {
  fail('error', error.message);
}
