// The core of the confirmatory round's independent verification (truth session 7, gate A5): pure
// functions over bytes, importing only @noble/curves and @noble/hashes, so the same file runs in Node
// and, unchanged, in a browser (session 9's proof page). verify_confirm.mjs is its command line.
// See that file for what is checked and why.
import { bls12_381 as bls } from '@noble/curves/bls12-381.js';
import { sha256 } from '@noble/hashes/sha2.js';

/** PREREG-1 section 5, as sealed (docs/truth/sealed/prereg-1.json, seeds.confirm). */
export const PREREG = Object.freeze({
  chainHash: '52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971',
  publicKey:
    '83cf0f2896adee7eb8b5f01fcad3912212c437e0073e911fb90022d3e760183c' +
    '8c4b450b6a0a6c3ac6a5776a2d1064510d1fec758c921cc22b0e17e63aaf4bcb' +
    '5ed66304de9cf809bd274ca73bab4af5a6e9c76a4bc09e76eae8991ef5ece45a',
  scheme: 'bls-unchained-g1-rfc9380',
  genesis: 1692803367,
  period: 3,
  roundC: 34714612,
  confirmLabel: 'synapse/prereg-1/confirm/',
  bootstrapLabel: 'synapse/prereg-1/bootstrap/',
});

/** RFC 9380's G1 suite under drand's domain-separation tag, passed explicitly: drand-client's
 * helper falls back to fastnet's tag when none is given (truth session 7, R2). */
export const DST = 'BLS_SIG_BLS12381G1_XMD:SHA-256_SSWU_RO_NUL_';

export const IMPLEMENTATION = '@noble/curves 2.3.0 with @noble/hashes 2.3.0';

const encoder = new TextEncoder();

export function hexToBytes(hex) {
  if (typeof hex !== 'string' || hex.length % 2 !== 0 || !/^[0-9a-f]*$/.test(hex)) {
    throw new Error('expected lowercase hex of even length');
  }
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i += 1) out[i] = Number.parseInt(hex.slice(2 * i, 2 * i + 2), 16);
  return out;
}

export function bytesToHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

function concat(...parts) {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

function u64(value) {
  const out = new Uint8Array(8);
  new DataView(out.buffer).setBigUint64(0, BigInt(value));
  return out;
}

/** What round `round` signs: sha256 of the round as 8 bytes, big-endian. */
export function roundMessage(round) {
  return sha256(u64(round));
}

/** When round `round` is emitted, in Unix seconds: genesis + (round - 1) * period. */
export function emittedAt(round) {
  return PREREG.genesis + (Number(round) - 1) * PREREG.period;
}

/** Whether `signatureHex` is the beacon's signature of `round` under `publicKey` and `dst`.
 * Malformed input is false. */
export function verifyRound(round, signatureHex, { publicKey = PREREG.publicKey, dst = DST } = {}) {
  try {
    const signature = hexToBytes(signatureHex);
    const key = hexToBytes(publicKey);
    if (signature.length !== 48 || key.length !== 96) return false;
    const point = bls.shortSignatures.hash(roundMessage(round), dst);
    return bls.shortSignatures.verify(signature, point, key) === true;
  } catch {
    return false;
  }
}

function firstEightShifted(digest) {
  return new DataView(digest.buffer, digest.byteOffset, 8).getBigUint64(0) >> 1n;
}

/** PREREG-1 section 5: replicate j's seed, the first 8 bytes of
 * SHA-256("synapse/prereg-1/confirm/" || sig || j), big-endian, shifted right by one. */
export function confirmSeed(signature, j) {
  return firstEightShifted(sha256(concat(encoder.encode(PREREG.confirmLabel), signature, u64(j))));
}

/** PREREG-1 section 7: the bootstrap generator's seed from SHA-256("synapse/prereg-1/bootstrap/" || sig). */
export function bootstrapSeed(signature) {
  return firstEightShifted(sha256(concat(encoder.encode(PREREG.bootstrapLabel), signature)));
}

/** JSON with every integer read exactly, as a BigInt: seeds exceed 2^53. */
export function parseExact(text) {
  return JSON.parse(text, (_key, value, context) =>
    typeof value === 'number' && context && /^-?\d+$/.test(context.source)
      ? BigInt(context.source)
      : value,
  );
}

/** Check one or more results documents of an attempt: the round is `round`, every document names
 * the same signature, it verifies, every row's seed is the one the signature gives its replicate,
 * and the analysis's bootstrap seed is the signature's. Returns a report; `ok` only when all hold. */
export function checkResults(documents, { round = PREREG.roundC } = {}) {
  const report = {
    implementation: IMPLEMENTATION,
    round: String(round),
    documents: documents.length,
    verified: false,
    rows_checked: 0,
    seed_mismatches: [],
    bootstrap_ok: false,
    problems: [],
  };
  const signatures = new Set(documents.map((d) => d.signature));
  if (documents.length === 0 || signatures.size !== 1) {
    report.problems.push('the documents do not name one signature');
    return { ...report, ok: false };
  }
  const signatureHex = documents[0].signature;
  for (const document of documents) {
    if (BigInt(document.round ?? -1) !== BigInt(round)) {
      report.problems.push(`a document names round ${document.round}, not ${round}`);
    }
  }
  report.verified = verifyRound(round, signatureHex);
  if (!report.verified) report.problems.push('the signature does not verify against the sealed key');
  const signature = hexToBytes(signatureHex);
  const bootstrap = bootstrapSeed(signature);
  report.bootstrap_ok = documents.every((d) => BigInt(d.analysis?.seed ?? -1) === bootstrap);
  if (!report.bootstrap_ok) report.problems.push('an analysis seed is not the signature bootstrap seed');
  for (const document of documents) {
    for (const [cell, rows] of Object.entries(document.rows ?? {})) {
      for (const row of rows) {
        report.rows_checked += 1;
        if (BigInt(row.seed) !== confirmSeed(signature, row.j)) {
          report.seed_mismatches.push(`${document.world ?? '?'} ${cell} j=${row.j}`);
        }
      }
    }
  }
  if (report.rows_checked === 0) report.problems.push('no replicate rows to check');
  if (report.seed_mismatches.length > 0) report.problems.push('replicate seeds differ');
  return { ...report, ok: report.problems.length === 0 };
}
