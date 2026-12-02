// Tests of the confirmatory round's JavaScript verifier (truth session 7, gate A5): `node --test`.
// Every rejection is a planted fault that must fail, and the seeds must equal the frozen Python
// runner's, digit for digit, through a fixture both languages read.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { test } from 'node:test';
import {
  DST,
  PREREG,
  bootstrapSeed,
  bytesToHex,
  checkResults,
  confirmSeed,
  emittedAt,
  hexToBytes,
  parseExact,
  verifyRound,
} from './confirm_core.mjs';
import { sha256 } from '@noble/hashes/sha2.js';

const root = new URL('../../', import.meta.url);
const read = (rel) => readFileSync(fileURLToPath(new URL(rel, root)), 'utf8');
const ROUNDS = [
  JSON.parse(read('tests/beacon/fixtures/quicknet-round-34052212.json')),
  JSON.parse(read('tests/beacon/fixtures/quicknet-round-34000000.json')),
];
const SEEDS = JSON.parse(read('tests/beacon/fixtures/confirm-seeds-34052212.json'));

function flipped(hex, index = 47) {
  const bytes = hexToBytes(hex);
  bytes[index] ^= 1;
  return bytesToHex(bytes);
}

test('the constants are PREREG-1 section 5 as sealed', () => {
  const sealed = JSON.parse(read('docs/truth/sealed/prereg-1.json')).seeds.confirm;
  assert.equal(PREREG.chainHash, sealed.beacon.chain_hash);
  assert.equal(PREREG.publicKey, sealed.beacon.public_key);
  assert.equal(PREREG.scheme, sealed.beacon.scheme);
  assert.equal(PREREG.genesis, sealed.beacon.genesis_time);
  assert.equal(PREREG.period, sealed.beacon.period_s);
  assert.equal(PREREG.roundC, sealed.round);
  assert.equal(PREREG.confirmLabel, sealed.label);
  assert.equal(new Date(emittedAt(PREREG.roundC) * 1000).toISOString(), '2026-12-11T00:00:00.000Z');
});

test('past rounds verify, and their randomness is sha256 of the signature', () => {
  for (const round of ROUNDS) {
    assert.equal(verifyRound(BigInt(round.round), round.signature), true, `round ${round.round}`);
    assert.equal(bytesToHex(sha256(hexToBytes(round.signature))), round.randomness);
  }
});

test('a flipped bit, another round, another key and another DST are each rejected', () => {
  for (const round of ROUNDS) {
    const r = BigInt(round.round);
    assert.equal(verifyRound(r, flipped(round.signature)), false, 'flipped bit');
    assert.equal(verifyRound(r, flipped(round.signature, 0)), false, 'flipped first byte');
    assert.equal(verifyRound(r + 1n, round.signature), false, 'another round');
    assert.equal(verifyRound(r, round.signature, { publicKey: flipped(PREREG.publicKey, 95) }), false, 'another key');
    const g2Dst = 'BLS_SIG_BLS12381G2_XMD:SHA-256_SSWU_RO_NUL_';
    assert.equal(verifyRound(r, round.signature, { dst: g2Dst }), false, 'another DST');
    assert.equal(verifyRound(r, round.signature, { dst: DST }), true, 'the sealed DST');
  }
});

test('malformed input is false, never an exception', () => {
  assert.equal(verifyRound(1n, 'zz'), false);
  assert.equal(verifyRound(1n, ''), false);
  assert.equal(verifyRound(1n, '00'.repeat(48)), false);
  assert.equal(verifyRound(1n, ROUNDS[0].signature.toUpperCase()), false);
});

test('every replicate seed and the bootstrap seed equal the frozen Python runner, digit for digit', () => {
  const signature = hexToBytes(SEEDS.signature);
  assert.equal(SEEDS.seeds.length, 200);
  SEEDS.seeds.forEach((expected, j) => {
    assert.equal(String(confirmSeed(signature, j)), expected, `seed ${j}`);
  });
  assert.equal(String(bootstrapSeed(signature)), SEEDS.bootstrap_seed);
  // A seed is 63 bits: no float could hold it.
  assert.ok(SEEDS.seeds.some((s) => BigInt(s) > 2n ** 53n));
});

test('JSON integers past 2^53 are read exactly', () => {
  const doc = parseExact('{"seed": 7076702250348176731, "j": 199, "x": 1.5}');
  assert.equal(doc.seed, 7076702250348176731n);
  assert.equal(doc.j, 199n);
  assert.equal(doc.x, 1.5);
  // Plain JSON.parse rounds it: the reason parseExact exists.
  assert.notEqual(BigInt(JSON.parse('{"seed": 7076702250348176731}').seed), 7076702250348176731n);
});

function results(round, signature, { seed = (j) => confirmSeed(hexToBytes(signature), j), boot } = {}) {
  const sig = hexToBytes(signature);
  const rows = Object.fromEntries(
    ['N', 'L', 'S1', 'S2', 'S3'].map((cell) => [
      cell,
      Array.from({ length: 200 }, (_, j) => ({ j: BigInt(j), seed: seed(BigInt(j)) })),
    ]),
  );
  return { world: 'W', round: BigInt(round), signature, rows, analysis: { seed: boot ?? bootstrapSeed(sig) } };
}

test('a results document whose round, signature and seeds agree passes', () => {
  const round = ROUNDS[0];
  const report = checkResults([results(round.round, round.signature)], { round: BigInt(round.round) });
  assert.equal(report.ok, true, JSON.stringify(report.problems));
  assert.equal(report.rows_checked, 1000);
});

test('each planted fault in a results document fails the check', () => {
  const { round, signature } = ROUNDS[0];
  const at = { round: BigInt(round) };
  const wrongSeed = results(round, signature, {
    seed: (j) => (j === 137n ? confirmSeed(hexToBytes(signature), j) + 1n : confirmSeed(hexToBytes(signature), j)),
  });
  assert.deepEqual(checkResults([wrongSeed], at).seed_mismatches.length, 5);
  assert.equal(checkResults([results(round, signature, { boot: 1n })], at).bootstrap_ok, false);
  assert.equal(checkResults([results(round, flipped(signature))], at).verified, false);
  assert.equal(checkResults([results(round, signature)]).ok, false, 'another round than R_C');
  const other = ROUNDS[1];
  assert.equal(checkResults([results(round, signature), results(other.round, other.signature)], at).ok, false);
  for (const report of [checkResults([wrongSeed], at), checkResults([], at)]) assert.equal(report.ok, false);
});
