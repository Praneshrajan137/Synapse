// The contest's reveal, rehearsed (truth session 8, stage E): the page side. The engine's worker
// checks every file against the commit and the sealed sums, the beacon verifier among them (sealed
// in SHA256SUMS-BLIND), and fetches each noble module with the SRI hash the lock pins; only then
// does this page import the verifier or noble's SHA-256, by import(). The page's import map pins
// the SHA-256 of the verifier and of each module it imports. Chromium and Firefox enforce that on
// every import; WebKit as Playwright ships it enforces it on a static import but not on import()
// (measured, truth session 8, F-76 and F-98; Safari is unmeasured), so there the worker's check is
// the one that holds. The page imports nothing third-party statically: a static import is loaded
// before the worker's check, and a changed one stopped the whole page with no refusal by name
// (CodeRabbit on #167, F-98; tests/web/test_page_imports.py holds every page to this).
// The days are run in the worker (synapse_web/contest.py). After the last day the worker also
// returns PREREG-1 section 8's one statistic, compared with the authors' exactly; this page derives
// its generator's seed a second time, from the sealed text's label, independently of the Python.
import { startEngine } from '../engine/client.mjs';

// noble's SHA-256, imported after the engine's check (F-98).
let sha256;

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

// CONTEST-PROTOCOL.md section 3, independently of the simulator's Python.
function contestSeed(signature, commit) {
  return seedFrom('synapse/contest-1/', signature, commit);
}

// PREREG-1 section 8: the bootstrap's generator is seeded "as in section 7 from
// "synapse/prereg-1/contest-bootstrap/" || sig", independently of the simulator's Python.
function bootstrapSeed(signature) {
  return seedFrom('synapse/prereg-1/contest-bootstrap/', signature);
}

// The one statistic, shown once the last day is in. True when there is none yet, or when it equals
// the authors' exactly and both seeds agree.
function renderStatistic(result, seedJs) {
  const section = $('statistic');
  if (!result.statistic) {
    section.hidden = true;
    delete body.dataset.statistic;
    return true;
  }
  const { mine, equal, difference } = result.statistic;
  const seedsAgree = mine.seed === seedJs;
  $('stat-estimate').textContent = `${mine.estimate.toFixed(4)} (exactly ${mine.estimate})`;
  $('stat-interval').textContent = `${mine.low.toFixed(4)} to ${mine.high.toFixed(4)} (exactly ${mine.low} to ${mine.high})`;
  $('stat-seed-js').textContent = seedJs;
  $('stat-seed-py').textContent = mine.seed;
  const problems = [];
  if (!equal) problems.push(difference);
  if (!seedsAgree) problems.push('JavaScript and the simulator derive different bootstrap seeds');
  $('stat-same').textContent = problems.length ? `No: ${problems.join('; ')}` : 'Yes, every field, bit for bit';
  body.dataset.statistic = problems.length ? 'different' : 'equal';
  section.hidden = false;
  return problems.length === 0;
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
    const statistic = result.statistic && !result.statistic.equal ? 'The statistic after the last day differs: see below.' : '';
    $('verdict').textContent =
      `Mismatch. ${header.length ? `Differs in: ${header.join(', ')}. ` : ''}${different.length ? `Days with a different fingerprint: ${named}. ` : ''}${statistic}`.trim();
  }
  body.dataset.days = String(result.days.length);
  body.dataset.mismatched = different.map((day) => day.day).join(',');
}

async function reveal(engine, lastDay, bootstrapJs) {
  status(`Running days 0 to ${lastDay} in your browser.`);
  body.dataset.state = 'running';
  const { result } = await engine.contest('check', { upto: lastDay });
  renderDays(result);
  const statisticAgrees = renderStatistic(result, bootstrapJs);
  $('days').hidden = false;
  const equal = result.equal && statisticAgrees;
  body.dataset.state = equal ? 'verified' : 'mismatch';
  status(equal ? 'Every check passed.' : 'A check failed: see below.');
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
  ({ sha256 } = await import('../vendor/noble-hashes/sha2.js'));
  // A literal path, so tests/web/test_page_imports.py reads what is imported, and when.
  verifier = await import('../repo/scripts/beacon/confirm_core.mjs');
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
  const bootstrapJs = bootstrapSeed(signature).toString();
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
  const first = await reveal(engine, DEFAULT_LAST_DAY, bootstrapJs);
  if (first.seed !== seedJs) throw new Error('the reveal ran on a different seed');
  const button = $('all-days');
  button.disabled = false;
  button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      await reveal(engine, shown.days - 1, bootstrapJs);
    } catch (error) {
      fail('error', error.message);
    }
  });
} catch (error) {
  fail('error', error.message);
}
