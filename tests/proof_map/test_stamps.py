"""Every OpenTimestamps proof commits to the bytes git stores (truth session 7, E-TP-24).

A proof commits to a file's exact bytes. A checkout with line-ending conversion
(``core.autocrlf=true``, Git for Windows' default) rewrites a text file's working copy to CRLF, so a
proof made from that copy, or a check run against it, disagrees with the LF blob every other clone
holds. Every stamped file and its proof therefore carry no conversion (``-text`` in
``.gitattributes``). That includes the blind sums, stamped before the confirmatory round, which are
held to it before they exist.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BLIND = "docs/truth/proof/SHA256SUMS-BLIND"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout


def converted(paths: list[str]) -> list[str]:
    """The paths among ``paths`` whose bytes a checkout may rewrite: ``text`` anything but unset."""
    fields = _git("check-attr", "-z", "text", "--", *paths).split("\0")
    triples = zip(fields[0::3], fields[1::3], fields[2::3], strict=False)
    return [path for path, _, value in triples if value != "unset"]


def stamped() -> list[str]:
    """Every committed proof, and the file it stamps."""
    proofs = [proof for proof in _git("ls-files", "-z", "--", "*.ots").split("\0") if proof]
    return [path for proof in proofs for path in (proof, proof.removesuffix(".ots"))]


def test_every_stamped_file_and_its_proof_keep_their_bytes() -> None:
    files = stamped()
    assert len(files) >= 8, files  # PREREG-1's, W's, D1's and C's sums, and their proofs
    assert converted(files) == []


def test_the_blind_sums_and_their_proof_keep_their_bytes_before_they_exist() -> None:
    assert converted([BLIND, f"{BLIND}.ots"]) == []


def test_a_path_with_no_such_attribute_is_named() -> None:
    planted = "docs/truth/proof/not-stamped.txt"
    assert converted([planted]) == [planted]
