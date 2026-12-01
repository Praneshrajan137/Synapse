// The confirmatory round of PREREG-1, verified by an implementation independent of the runner's
// py_ecc (truth session 7, gate A5): @noble/curves, the audited library drand's own JavaScript client
// verifies on. It checks a drand quicknet round's BLS signature against PREREG-1's sealed public key,
// then re-derives every replicate's seed and the bootstrap seed from that signature, exactly as
// PREREG-1 sections 5 and 7 state them, and compares each with the run's results.
//
// It reads files only; it never asks a relay for anything. The same module runs unchanged in a
// browser (session 9's proof page), so a visitor can check the round and every seed with nothing
// installed.
//
// Usage (from this folder, after `npm ci`):
//   node verify_confirm.mjs --round <r> --signature <hex>          verify one round
//   node verify_confirm.mjs --seeds <signature-hex> <n>             print n replicate seeds and the bootstrap seed
//   node verify_confirm.mjs --results <results.json> [<more.json>]  verify a confirmatory run's results
// Exit 0 only when everything verifies and agrees.
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  IMPLEMENTATION,
  bootstrapSeed,
  checkResults,
  confirmSeed,
  hexToBytes,
  parseExact,
  verifyRound,
} from './confirm_core.mjs';

function main(argv) {
  const [mode, ...rest] = argv;
  if (mode === '--round' && rest.length === 3 && rest[1] === '--signature') {
    const verified = verifyRound(BigInt(rest[0]), rest[2]);
    process.stdout.write(`${JSON.stringify({ implementation: IMPLEMENTATION, round: rest[0], verified })}\n`);
    return verified ? 0 : 1;
  }
  if (mode === '--seeds' && rest.length === 2) {
    const signature = hexToBytes(rest[0]);
    const n = Number.parseInt(rest[1], 10);
    const seeds = Array.from({ length: n }, (_, j) => String(confirmSeed(signature, j)));
    process.stdout.write(
      `${JSON.stringify({ implementation: IMPLEMENTATION, seeds, bootstrap_seed: String(bootstrapSeed(signature)) })}\n`,
    );
    return 0;
  }
  if (mode === '--results' && rest.length >= 1) {
    const documents = rest.map((path) => parseExact(readFileSync(path, 'utf8')));
    const report = checkResults(documents);
    process.stdout.write(`${JSON.stringify(report, null, 1)}\n`);
    return report.ok ? 0 : 1;
  }
  process.stderr.write('usage: --round <r> --signature <hex> | --seeds <hex> <n> | --results <file>...\n');
  return 2;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.exitCode = main(process.argv.slice(2));
}
