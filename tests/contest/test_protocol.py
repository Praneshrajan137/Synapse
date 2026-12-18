"""CONTEST-PROTOCOL.md sections 3 and 4, word for word, and the reveal they make.

The rehearsal round is 34052212, the past round the beacon tests verify (tests/beacon/fixtures),
never the confirmatory round: reading R_C's signature is an attempt (PREREG-1 section 5).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from synapse_contest import protocol
from synapse_contest.run import reveal

ROOT = Path(__file__).resolve().parents[2]
ROUND = json.loads(
    (ROOT / "tests/beacon/fixtures/quicknet-round-34052212.json").read_text(encoding="utf-8")
)
SIGNATURE = bytes.fromhex(ROUND["signature"])
#: A test value standing in for the contest's commit (main when session 8 began).
COMMIT = bytes.fromhex("2bae2aa5ca24802857f9b7dd204aa1400ade731a")


def test_the_seed_is_section_3s_formula() -> None:
    digest = hashlib.sha256(b"synapse/contest-1/" + SIGNATURE + COMMIT).digest()
    assert protocol.contest_seed(SIGNATURE, COMMIT) == int.from_bytes(digest[:8], "big") >> 1
    assert 0 <= protocol.contest_seed(SIGNATURE, COMMIT) < 1 << 63
    other = bytes.fromhex("0" * 40)
    assert protocol.contest_seed(SIGNATURE, other) != protocol.contest_seed(SIGNATURE, COMMIT)


def test_a_malformed_signature_or_commit_is_refused() -> None:
    with pytest.raises(ValueError, match="48 bytes"):
        protocol.contest_seed(SIGNATURE[:-1], COMMIT)
    with pytest.raises(ValueError, match="20 raw bytes"):
        protocol.contest_seed(SIGNATURE, COMMIT.hex().encode())


def test_the_chain_is_section_4s() -> None:
    days = [b'{"day":0}', b'{"day":1}']
    d_minus_1 = hashlib.sha256(COMMIT).digest()
    d0 = hashlib.sha256(d_minus_1 + days[0]).digest()
    d1 = hashlib.sha256(d0 + days[1]).digest()
    assert protocol.genesis(COMMIT) == d_minus_1.hex()
    assert protocol.chain(COMMIT, days) == [d0.hex(), d1.hex()]
    assert protocol.canonical({"b": 1, "a": [1.5, 2]}) == b'{"a":[1.5,2],"b":1}'


def test_revealing_fewer_days_gives_the_same_first_days() -> None:
    short = reveal(SIGNATURE, COMMIT, upto=1)
    long = reveal(SIGNATURE, COMMIT, upto=3)
    assert short["seed"] == long["seed"] == protocol.contest_seed(SIGNATURE, COMMIT)
    assert short["genesis"] == protocol.genesis(COMMIT)
    assert short["days"] == long["days"][:2]
    assert [d["day"] for d in long["days"]] == [0, 1, 2, 3]
    record = json.loads(long["days"][3]["json"])
    assert set(record["stores"]) == {"rule", "synapse"}
    for store in record["stores"].values():
        assert store["demanded"] == store["sold"] + store["lost"] and store["cost"] >= 0.0


@pytest.mark.parametrize("upto", [-1, 120])
def test_a_day_outside_the_contest_is_refused_by_the_reveal(upto: int) -> None:
    """The reveal's own refusal: without it, -1 and 120 reach the scenario's check, which words
    its refusal otherwise ("0 days asked", "121 days asked")."""
    with pytest.raises(ValueError, match=f"; day {upto} asked"):
        reveal(SIGNATURE, COMMIT, upto=upto)


def test_a_changed_day_changes_its_digest_and_every_later_one() -> None:
    days = [d["json"].encode() for d in reveal(SIGNATURE, COMMIT, upto=2)["days"]]
    honest = protocol.chain(COMMIT, days)
    planted = list(days)
    planted[1] = planted[1].replace(b'"day":1', b'"day":1 ')
    changed = protocol.chain(COMMIT, planted)
    assert changed[0] == honest[0]
    assert changed[1] != honest[1] and changed[2] != honest[2]
