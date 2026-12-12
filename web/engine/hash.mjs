// Git's object ids and SHA-256, in plain JavaScript (truth session 8, stage B).
//
// The hashes come from @noble/hashes 2.3.0, vendored and pinned by SHA-256 (web/vendor.lock.json).
// WebCrypto is not used: crypto.subtle exists only in a secure context, so a page reached over
// plain http on a local network (a phone, stage C) would lose it. One code path everywhere.
//
// git hashes an object as SHA-1 of "<type> <size>\0" followed by its body. SHA-1 has known
// collision attacks and this SHA-1 has no collision detection (git's own uses SHA-1DC), so every
// file is also checked by SHA-256; the commit and tree ids are what GitHub and Software Heritage
// show, which is why they are computed at all.
import { sha1 } from '../vendor/noble-hashes/legacy.js';
import { sha256 } from '../vendor/noble-hashes/sha2.js';

const encoder = new TextEncoder();

export function hex(bytes) {
  let out = '';
  for (const byte of bytes) out += byte.toString(16).padStart(2, '0');
  return out;
}

export function fromHex(text) {
  if (typeof text !== 'string' || text.length % 2 !== 0 || !/^[0-9a-f]*$/.test(text)) {
    throw new Error(`not lowercase hex: ${String(text).slice(0, 80)}`);
  }
  const out = new Uint8Array(text.length / 2);
  for (let i = 0; i < out.length; i += 1) out[i] = Number.parseInt(text.slice(2 * i, 2 * i + 2), 16);
  return out;
}

export function fromBase64(text) {
  const binary = atob(text);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

export function concat(...parts) {
  let size = 0;
  for (const part of parts) size += part.length;
  const out = new Uint8Array(size);
  let at = 0;
  for (const part of parts) {
    out.set(part, at);
    at += part.length;
  }
  return out;
}

export function sha256Hex(bytes) {
  return hex(sha256(bytes));
}

/**
 * SHA-256 as the sealed checkers read a file: each CR LF pair read as LF, left to right
 * (synapse_kernel.release.integrity.canonical_sha256). The sealed sums are of these bytes. One
 * sealed file, docs/truth/sealed/deviation-1.json, holds CR LF in git itself (193 of them; truth
 * session 8, F-74), so its raw SHA-256 is not its sealed one.
 */
export function canonicalSha256Hex(bytes) {
  if (!bytes.includes(13)) return sha256Hex(bytes);
  const out = new Uint8Array(bytes.length);
  let n = 0;
  for (let i = 0; i < bytes.length; i += 1) {
    if (bytes[i] === 13 && bytes[i + 1] === 10) continue;
    out[n] = bytes[i];
    n += 1;
  }
  return sha256Hex(out.subarray(0, n));
}

function gitObjectId(type, body) {
  return hex(sha1(concat(encoder.encode(`${type} ${body.length}\x00`), body)));
}

/** git's id of a file's bytes. */
export function blobId(bytes) {
  return gitObjectId('blob', bytes);
}

/** git's id of a tree from its [mode, name, id] entries, in git's stored order. */
export function treeId(entries) {
  const parts = [];
  for (const [mode, name, id] of entries) {
    parts.push(encoder.encode(`${mode} ${name}\x00`), fromHex(id));
  }
  return gitObjectId('tree', concat(...parts));
}

/** git's id of a commit from the commit object's bytes. */
export function commitId(objectBytes) {
  return gitObjectId('commit', objectBytes);
}
