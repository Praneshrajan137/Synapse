// What the engine checks before it runs anything (truth session 8, stage B).
//
// For every repository file a page loads, from the build's manifest (scripts/web/assemble.py):
//   1. its size, git blob id and SHA-256 equal the manifest's;
//   2. it is listed in its folder's git tree, and every folder up to the root is listed in its
//      parent, each tree's id recomputed from its entries;
//   3. the root tree is the one the commit object names, and the commit id is recomputed from it;
//   4. every loaded file a sealed sums file lists (freeze W, freeze C, deviation 1, the blind
//      words) has that file's SHA-256, read as the sealed checkers read it (a CR LF pair as LF):
//      those lists are stamped in Bitcoin. The blind words' list alone is not a freeze, and two
//      files it lists change by design after the round (CHANGED_BY_DESIGN): a loaded one that
//      differs is shown with both digests, not refused (truth session 8, F-86).
// Any other failure refuses, naming the file.
//
// What this cannot do: a host that rewrites a file and the manifest together passes 1 to 3, and
// then the page computes a different commit id. Check 4 binds each loaded file to the sums files
// as served; the list of those files is pinned here, not taken from the manifest, and freeze W's
// and freeze C's sums must be loaded. A host that also rewrites a sums file passes check 4 too,
// so the page shows the commit id, the kernel's tree id and each sums file's own SHA-256: a
// visitor compares them with GitHub, Software Heritage and the sums' Bitcoin timestamps. A host
// that rewrites this file can fake everything; the check against that is outside the page
// (python -m scripts.web.verify_served, or running the site from your own clone).
import { blobId, canonicalSha256Hex, commitId, fromBase64, sha256Hex, treeId } from './hash.mjs';

// The sealed sums files, pinned here (scripts/web/assemble.py's SEALED; tests/web holds the two
// equal). Freeze W's and freeze C's list the kernel's files, so every page loads them.
const SEALED = [
  'docs/truth/sealed/SHA256SUMS-W',
  'docs/truth/sealed/SHA256SUMS-C',
  'docs/truth/sealed/SHA256SUMS-D1',
  'docs/truth/proof/SHA256SUMS-BLIND',
];
const REQUIRED_SUMS = ['docs/truth/sealed/SHA256SUMS-W', 'docs/truth/sealed/SHA256SUMS-C'];
// SHA256SUMS-BLIND is "not a freeze" (scripts/attempt_ops/blind_sums.py): of the files it lists,
// "Two listed files change by design after the round": map-inputs.json, to point at the attempt,
// and session-07.md, the session's running record. Every other file it lists must still equal its
// line, and the freezes have no such files. The proof page binds the changed map-inputs.json to
// the attempt record the same list sealed before the round (synapse_web/proofmap.py, head).
const CHANGED_BY_DESIGN = {
  'docs/truth/proof/SHA256SUMS-BLIND': ['docs/truth/proof/map-inputs.json', 'docs/truth/log/session-07.md'],
};
// The pages that run the beacon verifier (the contest's rehearsal, and the proof page, which
// verifies the confirmatory round's signature), which the blind words' sums seal (stamped in Bitcoin
// before the confirmatory run). There the verifier must be loaded and compared with those sums,
// which must be loaded too, whatever the manifest's groups say: the manifest is the host's to
// serve, and one that left either out would still pass checks 1 to 3 (CodeRabbit on #167, F-99).
// The worker sweeps the same pages' noble modules.
export const VERIFYING = new Set(['contest', 'proof']);
const VERIFIER = 'scripts/beacon/confirm_core.mjs';
const BLIND = 'docs/truth/proof/SHA256SUMS-BLIND';

export class Refusal extends Error {
  constructor(path, reason, commit = null) {
    super(`${path}: ${reason}`);
    this.name = 'Refusal';
    this.path = path;
    this.reason = reason;
    // The commit id the page computed before refusing, when it got that far: a file and its
    // manifest changed together pass the blob and tree checks and change this id.
    this.commit = commit;
  }
}

const decoder = new TextDecoder();
const TREE = '40000';

function parentOf(path) {
  const slash = path.lastIndexOf('/');
  return slash < 0 ? ['', path] : [path.slice(0, slash), path.slice(slash + 1)];
}

function depth(path) {
  return path === '' ? 0 : path.split('/').length;
}

function parseSums(text) {
  const out = new Map();
  for (const line of text.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const gap = trimmed.search(/\s/);
    out.set(trimmed.slice(gap).trim().replace(/^\*/, ''), trimmed.slice(0, gap));
  }
  return out;
}

async function fetchAll(paths, fetchBytes, onProgress, width = 8) {
  const out = new Map();
  let next = 0;
  let done = 0;
  async function lane() {
    while (next < paths.length) {
      const path = paths[next];
      next += 1;
      out.set(path, await fetchBytes(path));
      done += 1;
      onProgress(done, paths.length);
    }
  }
  await Promise.all(Array.from({ length: Math.min(width, paths.length) }, lane));
  return out;
}

export async function verify(manifest, group, fetchBytes, onProgress = () => {}) {
  const paths = manifest.groups?.[group];
  if (!Array.isArray(paths)) throw new Refusal(group, 'the manifest names no such page');
  const fetched = await fetchAll(paths, fetchBytes, onProgress);
  const files = new Map();
  for (const path of paths) {
    const entry = manifest.files[path];
    const bytes = fetched.get(path);
    if (!entry) throw new Refusal(path, 'not in the manifest');
    if (bytes.length !== entry.size) throw new Refusal(path, `${bytes.length} bytes, the manifest says ${entry.size}`);
    const blob = blobId(bytes);
    if (blob !== entry.blob) throw new Refusal(path, `git blob id ${blob}, the manifest says ${entry.blob}`);
    const digest = sha256Hex(bytes);
    if (digest !== entry.sha256) throw new Refusal(path, `SHA-256 ${digest}, the manifest says ${entry.sha256}`);
    files.set(path, bytes);
  }

  const trees = manifest.trees;
  const computed = new Map();
  for (const dir of Object.keys(trees).sort((a, b) => depth(b) - depth(a) || (a < b ? -1 : 1))) {
    const prefix = dir ? `${dir}/` : '';
    for (const [mode, name, id] of trees[dir]) {
      const child = prefix + name;
      if (files.has(child) && manifest.files[child].blob !== id) {
        throw new Refusal(child, `the tree ${dir || '/'} lists ${id}, the file's id is ${manifest.files[child].blob}`);
      }
      if (computed.has(child) && (mode !== TREE || computed.get(child) !== id)) {
        throw new Refusal(child, `the tree ${dir || '/'} lists ${mode} ${id}, its own entries give ${computed.get(child)}`);
      }
    }
    computed.set(dir, treeId(trees[dir]));
  }
  for (const path of files.keys()) {
    const [dir, name] = parentOf(path);
    if (!trees[dir]?.some(([mode, n]) => n === name && mode !== TREE)) {
      throw new Refusal(path, `not listed in the tree ${dir || '/'}`);
    }
  }
  for (const dir of Object.keys(trees)) {
    if (!dir) continue;
    const [parent, name] = parentOf(dir);
    if (!trees[parent]?.some(([mode, n]) => n === name && mode === TREE)) {
      throw new Refusal(dir, `not listed in the tree ${parent || '/'}`);
    }
  }

  const commitObject = fromBase64(manifest.commit_object);
  const firstLine = decoder.decode(commitObject.subarray(0, commitObject.indexOf(10)));
  const rootTree = computed.get('');
  if (firstLine !== `tree ${rootTree}`) {
    throw new Refusal('the commit', `its object names "${firstLine}", the trees give ${rootTree}`);
  }
  const commit = commitId(commitObject);
  if (commit !== manifest.commit) throw new Refusal('the commit', `its object hashes to ${commit}, the manifest says ${manifest.commit}`);

  if (JSON.stringify(manifest.anchors?.sealed) !== JSON.stringify(SEALED)) {
    throw new Refusal('the manifest', 'its sealed anchors are not the four sealed sums files', commit);
  }
  for (const required of REQUIRED_SUMS) {
    if (!files.has(required)) throw new Refusal(required, 'not loaded: the kernel is checked against it', commit);
  }
  if (VERIFYING.has(group) && !files.has(BLIND)) {
    throw new Refusal(BLIND, 'not loaded: it seals the beacon verifier this page runs', commit);
  }
  const sealed = {};
  const compared = new Map();
  for (const sumsPath of SEALED) {
    if (!files.has(sumsPath)) continue;
    let equal = 0;
    const changed = [];
    const sums = parseSums(decoder.decode(files.get(sumsPath)));
    for (const [name, digest] of sums) {
      if (!files.has(name)) continue;
      // As the sealed checkers read a file: a CR LF pair read as LF (canonical_sha256).
      const mine = canonicalSha256Hex(files.get(name));
      if (mine !== digest) {
        if ((CHANGED_BY_DESIGN[sumsPath] ?? []).includes(name)) {
          changed.push({ file: name, sealed: digest, now: mine });
          continue;
        }
        throw new Refusal(name, `SHA-256 ${mine} is not the ${digest} that ${sumsPath} seals`, commit);
      }
      equal += 1;
      if (!compared.has(sumsPath)) compared.set(sumsPath, new Set());
      compared.get(sumsPath).add(name);
    }
    sealed[sumsPath] = {
      listed: sums.size,
      loaded_and_equal: equal,
      changed_by_design: changed,
      sha256: sha256Hex(files.get(sumsPath)),
    };
  }

  if (VERIFYING.has(group) && !compared.get(BLIND)?.has(VERIFIER)) {
    throw new Refusal(VERIFIER, `not loaded and compared with ${BLIND}, which seals it: this page runs it`, commit);
  }

  const kernel = manifest.anchors.kernel;
  let kernelComplete = Boolean(trees[kernel]);
  const stack = kernelComplete ? [kernel] : [];
  let kernelFiles = 0;
  while (stack.length) {
    const dir = stack.pop();
    for (const [mode, name] of trees[dir]) {
      const child = `${dir}/${name}`;
      if (mode === TREE) {
        if (trees[child]) stack.push(child);
        else kernelComplete = false;
      } else if (files.has(child)) {
        kernelFiles += 1;
      } else {
        kernelComplete = false;
      }
    }
  }
  const kernelTree = computed.get(kernel) ?? null;
  return {
    files,
    provenance: {
      commit,
      swh_revision: `swh:1:rev:${commit}`,
      kernel,
      kernel_tree: kernelTree,
      swh_kernel: kernelTree ? `swh:1:dir:${kernelTree}` : null,
      kernel_checked_by_content: kernelComplete,
      kernel_files: kernelFiles,
      files_checked: files.size,
      sealed,
      confirmatory_commit: manifest.anchors.confirmatory_commit,
      plant: manifest.plant ?? null,
    },
  };
}
