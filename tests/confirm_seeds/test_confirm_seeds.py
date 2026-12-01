"""The seed fixture both independent verifiers read is the frozen runner's own (session 7, A5).

``tests/beacon/fixtures/confirm-seeds-34052212.json`` holds replicate seeds 0 to 199 and the
bootstrap seed derived from past round 34052212's signature. The JavaScript verifier
(``scripts/beacon``) and the Go one on drand's crypto libraries (``scripts/beacon/go``) each
re-derive them and must match it digit for digit. This test ties the fixture to the functions freeze
C froze: ``scripts.confirm.run.confirm_seed`` and ``synapse_kernel.proof.analysis.bootstrap_seed``.
So the three implementations agree through one file, and a change to any of them fails a test.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "beacon" / "fixtures"


def test_the_fixture_is_the_frozen_runners_seeds() -> None:
    from scripts.confirm.run import confirm_seed
    from synapse_kernel.proof.analysis import bootstrap_seed

    fixture = json.loads((FIXTURES / "confirm-seeds-34052212.json").read_text(encoding="utf-8"))
    round_record = json.loads(
        (FIXTURES / "quicknet-round-34052212.json").read_text(encoding="utf-8")
    )
    assert fixture["signature"] == round_record["signature"]
    signature = bytes.fromhex(fixture["signature"])
    assert fixture["seeds"] == [str(confirm_seed(signature, j)) for j in range(200)]
    assert fixture["bootstrap_seed"] == str(bootstrap_seed(signature))


def test_the_fixture_follows_prereg_1s_text_too() -> None:
    """The fixture, re-derived here from PREREG-1 section 5's words with nothing of the runner's."""
    fixture = json.loads((FIXTURES / "confirm-seeds-34052212.json").read_text(encoding="utf-8"))
    signature = bytes.fromhex(fixture["signature"])
    for j in (0, 1, 137, 199):
        digest = hashlib.sha256(b"synapse/prereg-1/confirm/" + signature + j.to_bytes(8, "big"))
        assert fixture["seeds"][j] == str(int.from_bytes(digest.digest()[:8], "big") >> 1)
    digest = hashlib.sha256(b"synapse/prereg-1/bootstrap/" + signature).digest()
    assert fixture["bootstrap_seed"] == str(int.from_bytes(digest[:8], "big") >> 1)
