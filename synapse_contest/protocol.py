"""The contest's seed and its reveal: CONTEST-PROTOCOL.md sections 3 and 4, word for word.

* Seed (section 3): ``int(SHA-256("synapse/contest-1/" || sig(R_L) || C)[:8], big) >> 1``, with
  ``sig`` the launch round's 48-byte signature and ``C`` the contest commit's 20 raw bytes.
* Reveal (section 4): day ``k``'s results as canonical JSON (sorted keys, compact separators) and
  the chained digest ``d_k = SHA-256(d_{k-1} || day_k_json)``, from ``d_{-1} = SHA-256(C)``.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

__all__ = ["LABEL", "canonical", "chain", "contest_seed", "genesis"]

LABEL: Final[bytes] = b"synapse/contest-1/"
SIGNATURE_BYTES: Final[int] = 48
COMMIT_BYTES: Final[int] = 20


def contest_seed(signature: bytes, commit: bytes) -> int:
    """The contest's seed from the launch round's signature and the commit's raw bytes.

    Raises:
        ValueError: A signature that is not 48 bytes or a commit that is not 20.
    """
    if len(signature) != SIGNATURE_BYTES:
        raise ValueError(f"a quicknet signature is {SIGNATURE_BYTES} bytes, not {len(signature)}")
    if len(commit) != COMMIT_BYTES:
        raise ValueError(f"a commit is {COMMIT_BYTES} raw bytes, not {len(commit)}")
    digest = hashlib.sha256(LABEL + signature + commit).digest()
    return int.from_bytes(digest[:8], "big") >> 1


def canonical(record: Mapping[str, Any]) -> bytes:
    """A day's results as the protocol publishes them: canonical JSON, UTF-8."""
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode("utf-8")


def genesis(commit: bytes) -> str:
    """``d_{-1} = SHA-256(C)``, hexadecimal."""
    return hashlib.sha256(commit).hexdigest()


def chain(commit: bytes, days: Iterable[bytes]) -> list[str]:
    """``d_0 .. d_k`` for the given days' canonical JSON, each ``SHA-256(d_{k-1} || day_k)``."""
    digest = hashlib.sha256(commit).digest()
    out: list[str] = []
    for day in days:
        digest = hashlib.sha256(digest + day).digest()
        out.append(digest.hex())
    return out
