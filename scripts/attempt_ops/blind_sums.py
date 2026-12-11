"""docs/truth/proof/SHA256SUMS-BLIND (truth session 7, A7): the blind artifacts' digests, stamped
before the confirmatory round so the words for every outcome, the code that chooses them, the
workflow and the attempt record are anchored in Bitcoin before any result exists.

``python -I scripts/attempt_ops/blind_sums.py <commit> <nonce> <out>`` writes the file. Each line
is ``<sha256> *<path>``, freeze C's form: the sha256 of the file's bytes as git stores them at
``<commit>`` (``git cat-file blob``, so LF), sorted by path. Anyone can recompute a line with
``git show <commit>:<path> | sha256sum``, or check every line with ``sha256sum -c`` at that commit
on a checkout without line-ending conversion. It is not a freeze: it has no checker in
``docs/truth/sealed/``, and a later change to a listed file shows against it. Two listed files
change by design after the round: ``map-inputs.json``, to point at the attempt, and
``session-07.md``, the session's running record. The generated map is left out, since it is redrawn
then.

The file is written as exact bytes (ASCII, LF), never through text-mode stdout: on Windows that
writes CRLF, and an OpenTimestamps proof of CRLF bytes would not commit to the LF blob git stores.
``.gitattributes`` keeps ``docs/truth/proof/SHA256SUMS-BLIND*`` out of line-ending conversion
(``-text``, #134), so that no checkout rewrites the bytes the proof commits to.
"""

import hashlib
import subprocess
import sys

FIXED = (
    ".github/confirm/plan.py",
    ".github/confirm/relays.py",
    ".github/confirm/requirements.in",
    ".github/confirm/requirements.txt",
    ".github/confirm/shape.py",
    ".github/workflows/confirm.yml",
    ".github/workflows/proof.yml",
    "docs/adr/ADR-065-the-confirmatory-machinery.md",
    "docs/truth/log/session-07.md",
    "docs/truth/proof/PROOF.template.md",
    "docs/truth/proof/map-inputs.json",
    "docs/truth/proof/sentences.json",
    "scripts/beacon/confirm_core.mjs",
    "scripts/beacon/go/go.mod",
    "scripts/beacon/go/go.sum",
    "scripts/beacon/go/main.go",
    "scripts/beacon/package-lock.json",
    "scripts/beacon/package.json",
    "scripts/beacon/verify_confirm.mjs",
    "scripts/check_run/__init__.py",
    "scripts/check_run/__main__.py",
    "scripts/check_run/archive.py",
    "scripts/check_run/checks.py",
    "scripts/check_run/compare.py",
    "scripts/check_run/logs.py",
    "scripts/check_run/source.py",
    "scripts/proof_map/__init__.py",
    "scripts/proof_map/__main__.py",
    "scripts/proof_map/recompute.py",
    "scripts/proof_map/render.py",
    "scripts/proof_map/words.py",
    "tests/proof_map/test_recompute.py",
    "tests/proof_map/test_words.py",
)


def blob(commit: str, path: str) -> bytes:
    """The bytes git stores for ``path`` at ``commit``; a missing path fails loudly."""
    return subprocess.run(
        ["git", "cat-file", "blob", f"{commit}:{path}"], capture_output=True, check=True
    ).stdout


def main() -> int:
    commit, nonce, out = sys.argv[1], sys.argv[2], sys.argv[3]
    paths = sorted((*FIXED, f"docs/truth/confirm/attempts/{nonce}.json"))
    lines = [f"{hashlib.sha256(blob(commit, path)).hexdigest()} *{path}\n" for path in paths]
    data = "".join(lines).encode("ascii")
    with open(out, "xb") as fd:  # never overwrite a file that may already be stamped
        fd.write(data)
    digest = hashlib.sha256(data).hexdigest()
    print(f"wrote {out}: {len(lines)} lines, {len(data)} bytes, sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
