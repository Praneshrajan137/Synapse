"""The contest's rehearsal, revealed once for every test that reads all 120 days (truth session 8).

The round is 34052212, the past round the beacon tests verify (``tests/beacon/fixtures``), never
the confirmatory round: reading R_C's signature is an attempt (PREREG-1 section 5). The commit is
a stand-in for the contest's: ``main`` when session 8 began.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from synapse_contest.run import reveal

ROOT = Path(__file__).resolve().parents[2]
ROUND_FILE = ROOT / "tests" / "beacon" / "fixtures" / "quicknet-round-34052212.json"
ROUND = json.loads(ROUND_FILE.read_text(encoding="utf-8"))
SIGNATURE = bytes.fromhex(ROUND["signature"])
COMMIT = bytes.fromhex("2bae2aa5ca24802857f9b7dd204aa1400ade731a")


@pytest.fixture(scope="session")
def rehearsal() -> dict[str, Any]:
    """All 120 days of the rehearsal, and its statistic (about a minute on the laptop)."""
    return reveal(SIGNATURE, COMMIT, upto=119)
