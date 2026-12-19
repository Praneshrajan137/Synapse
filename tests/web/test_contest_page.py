"""The contest rehearsal's page (truth session 8, stage E): its reference, its import map, its CSP.

The browser test (web/tests/contest.spec.mjs) shows the page's days equal the reference's; these
show the reference is the contest program's own output, chained as the protocol says, and that
the page pins exactly the verifier the blind words sealed and the vendored files the lock pins.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.web.assemble import (
    AssembleError,
    _git,
    _plant_contest_digest,
    _plant_contest_statistic,
)
from synapse_contest import protocol, statistic
from synapse_contest.run import reveal
from synapse_web import contest
from synapse_web.jsondiff import first_difference

ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / "web" / "contest" / "index.html"
IMPORT_MAP = re.compile(r'<script type="importmap">(.*?)</script>', re.DOTALL)


def _reference() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROOT / contest.REFERENCE).read_text(encoding="utf-8"))
    return data


def _served(path: Path) -> str:
    """A text file as the site serves it: git's bytes, whose line ends are LF."""
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def _sealed_sum(sums: str, name: str) -> str:
    for line in (ROOT / sums).read_text(encoding="utf-8").splitlines():
        digest, _, listed = line.partition(" ")
        if listed.lstrip("*").strip() == name:
            return digest
    raise AssertionError(f"{name} is not in {sums}")


def test_the_reference_chains_as_the_protocol_says() -> None:
    reference = _reference()
    round_document = json.loads((ROOT / contest.ROUND).read_text(encoding="utf-8"))
    signature, commit = (
        bytes.fromhex(round_document["signature"]),
        bytes.fromhex(contest.TEST_COMMIT),
    )
    assert reference["round"] == round_document["round"] == 34052212
    assert reference["commit"] == contest.TEST_COMMIT
    assert reference["seed"] == protocol.contest_seed(signature, commit)
    assert reference["genesis"] == hashlib.sha256(commit).hexdigest()
    assert len(reference["days"]) == 120
    texts = [day["json"].encode("utf-8") for day in reference["days"]]
    assert [day["digest"] for day in reference["days"]] == protocol.chain(commit, texts)
    assert [json.loads(text)["day"] for text in texts] == list(range(120))
    assert all(protocol.canonical(json.loads(text)) == text for text in texts)


def test_the_committed_reference_is_canonical_json() -> None:
    """As git stores it, which is what the site serves (see test_assemble's twin)."""
    text = _git("show", f"HEAD:{contest.REFERENCE}").decode("utf-8")
    assert "\r" not in text
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":")) + "\n"


def test_the_references_statistic_is_the_programs_statistic_of_its_days() -> None:
    """PREREG-1 section 8's statistic, recomputed from the reference's own published days with the
    round's signature, equals the one the reference carries, every field exactly."""
    reference = _reference()
    round_document = json.loads((ROOT / contest.ROUND).read_text(encoding="utf-8"))
    records = [json.loads(day["json"]) for day in reference["days"]]
    recomputed = statistic.compute(
        statistic.differences(records), bytes.fromhex(round_document["signature"])
    )
    assert recomputed == reference["statistic"]
    assert reference["statistic"]["label"] == "synapse/prereg-1/contest-bootstrap/"
    assert (reference["statistic"]["block_days"], reference["statistic"]["resamples"]) == (
        7,
        10_000,
    )


def test_the_statistic_is_compared_exactly_and_its_seeds_travel_as_strings() -> None:
    mine = dict(_reference()["statistic"])
    same = contest.statistic_check(mine, dict(mine))
    assert same["equal"] is True and same["difference"] is None
    assert same["mine"]["seed"] == str(mine["seed"]) == same["reference"]["seed"]
    planted = json.loads(_plant_contest_statistic((ROOT / contest.REFERENCE).read_bytes()))
    changed = contest.statistic_check(mine, planted["statistic"])
    assert changed["equal"] is False
    assert changed["difference"] == (
        f"/high: {mine['high']!r} here, {planted['statistic']['high']!r} in the reference"
    )
    missing = contest.statistic_check(mine, None)
    assert missing == {
        "mine": same["mine"],
        "reference": None,
        "equal": False,
        "difference": "the reference has no statistic",
    }


def test_the_statistic_plant_changes_one_unit_in_the_last_place_and_nothing_else() -> None:
    reference_bytes = (ROOT / contest.REFERENCE).read_bytes()
    original = json.loads(reference_bytes)
    planted = json.loads(_plant_contest_statistic(reference_bytes))
    assert planted["days"] == original["days"]
    high, changed = original["statistic"]["high"], planted["statistic"]["high"]
    assert changed > high and float.hex(changed) != float.hex(high)
    assert [
        k for k in original["statistic"] if planted["statistic"][k] != original["statistic"][k]
    ] == ["high"]
    # One unit in the last place: no double lies strictly between them.
    assert (high + changed) / 2 in (high, changed)


@pytest.mark.parametrize("high", [-1.0, 0.0, float("inf"), 2])
def test_the_statistic_plant_refuses_an_upper_end_that_is_not_a_positive_float(
    high: object,
) -> None:
    """The plant's guard, planted (CodeRabbit on #167). The next bit pattern is the next larger
    double only for a positive finite one, so any other upper end is refused, not planted wrong."""
    reference = json.loads((ROOT / contest.REFERENCE).read_bytes())
    reference["statistic"]["high"] = high
    data = json.dumps(reference, sort_keys=True, separators=(",", ":")).encode()
    with pytest.raises(AssembleError, match="is not a positive float"):
        _plant_contest_statistic(data)


def test_an_early_reveal_carries_no_statistic() -> None:
    assert contest.check(1)["statistic"] is None


def test_the_references_first_days_are_a_fresh_reveal() -> None:
    reference = _reference()
    round_document = json.loads((ROOT / contest.ROUND).read_text(encoding="utf-8"))
    fresh = reveal(
        bytes.fromhex(round_document["signature"]), bytes.fromhex(contest.TEST_COMMIT), 1
    )
    assert fresh["days"] == reference["days"][:2]
    assert fresh["shocks"] == reference["shocks"] == 19
    checked = contest.check(1)
    assert checked["equal"] is True
    assert all(checked["header"].values())


def test_a_changed_digest_is_named_with_its_day() -> None:
    reference_bytes = (ROOT / contest.REFERENCE).read_bytes()
    planted = json.loads(_plant_contest_digest(reference_bytes))
    original = json.loads(reference_bytes)
    changed = [
        k for k in range(120) if planted["days"][k]["digest"] != original["days"][k]["digest"]
    ]
    assert changed == [3]
    assert planted["days"][3]["json"] == original["days"][3]["json"]


def test_the_first_difference_names_the_path_and_both_values() -> None:
    mine = {"day": 2, "stores": {"rule": {"cost": 1.5, "sold": 4}}, "shocks": []}
    theirs = {"day": 2, "stores": {"rule": {"cost": 1.5, "sold": 5}}, "shocks": []}
    assert first_difference(mine, theirs) == "/stores/rule/sold: 4 here, 5 in the reference"
    assert first_difference(mine, mine) is None
    assert first_difference([1, 2], [1]) == ": 2 items here, 1 in the reference"
    assert first_difference({"a": 1}, {"b": 1}) == "/a: present on one side only"
    assert first_difference({"x": 1}, {"x": 1.0}) == "/x: 1 here, 1.0 in the reference"


def test_the_worker_entry_point_refuses_what_it_does_not_know() -> None:
    shown = json.loads(contest.handle("rehearsal", "{}"))
    assert shown["round"] == 34052212 and shown["days"] == 120
    assert shown["seed"] == str(_reference()["seed"])
    with pytest.raises(ValueError, match="unknown action"):
        contest.handle("reveal-everything", "{}")
    with pytest.raises(ValueError, match="whole number"):
        contest.handle("check", json.dumps({"upto": "6"}, sort_keys=True, separators=(",", ":")))
    with pytest.raises(ValueError, match="reveals days 0 to 119"):
        contest.check(120)


def test_the_import_map_pins_the_sealed_verifier_and_the_locked_files() -> None:
    found = IMPORT_MAP.findall(_served(PAGE))
    assert len(found) == 1, "the page has one import map"
    importmap = json.loads(found[0])
    assert importmap["imports"] == {
        "@noble/curves/": "../vendor/noble-curves/",
        "@noble/hashes/": "../vendor/noble-hashes/",
    }
    verifier = "scripts/beacon/confirm_core.mjs"
    sealed = _sealed_sum("docs/truth/proof/SHA256SUMS-BLIND", verifier)
    expected = {f"../repo/{verifier}": "sha256-" + base64.b64encode(bytes.fromhex(sealed)).decode()}
    lock = json.loads((ROOT / "web" / "vendor.lock.json").read_text(encoding="utf-8"))
    for source in lock["sources"]:
        if source["name"] in ("@noble/curves", "@noble/hashes"):
            for served, spec in source["files"].items():
                if served.endswith(".js"):
                    digest = bytes.fromhex(spec["sha256"])
                    expected[f"../{served}"] = "sha256-" + base64.b64encode(digest).decode()
    assert importmap["integrity"] == expected
    assert len(expected) == 16  # the verifier, 9 files of @noble/curves, 6 of @noble/hashes


def test_the_csp_allows_exactly_the_served_import_map() -> None:
    (text,) = IMPORT_MAP.findall(_served(PAGE))
    digest = base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode()
    headers = _served(ROOT / "web" / "_headers")
    policies = [line for line in headers.splitlines() if "Content-Security-Policy:" in line]
    assert len(policies) == 1
    sources = re.search(r"script-src ([^;]*);", policies[0])
    assert sources is not None
    assert sources.group(1).split() == ["'self'", "'wasm-unsafe-eval'", f"'sha256-{digest}'"]
