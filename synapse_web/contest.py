"""The contest's reveal, rehearsed in the browser (truth session 8, stage E).

The page verifies a past beacon round, quicknet round 34052212 from ``tests/beacon/fixtures`` (never
the confirmatory round), with the stamped verifier ``scripts/beacon/confirm_core.mjs``. Then it
asks this module to reveal days ``0..upto`` with the contest program,
``synapse_contest.run.reveal``, the very code that wrote the native reference. Each day is
compared with that reference: its canonical JSON byte for byte, and its chained digest ``d_k`` as
a string. Seeds travel as decimal strings, since they exceed the integers JavaScript holds
exactly.

Once day 119 is revealed, the program adds PREREG-1 section 8's one statistic
(``synapse_contest.statistic``), and it is compared with the reference's too, every field exactly:
the estimate and both ends of the interval bit for bit, since JSON carries each double's shortest
round-trip form. Its generator's seed also travels as a decimal string.

The commit in the seed is a stand-in, labelled as one: this repository's main at the start of truth
session 8. The contest's own commit is fixed at launch (CONTEST-PROTOCOL.md section 2).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Final

from synapse_contest import protocol
from synapse_contest.run import reveal
from synapse_contest.world import DAYS

__all__ = ["REFERENCE", "ROUND", "TEST_COMMIT", "check", "handle", "rehearsal", "statistic_check"]

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
ROUND: Final[str] = "tests/beacon/fixtures/quicknet-round-34052212.json"
REFERENCE: Final[str] = "web/contest/native.json"
#: A stand-in for the contest's commit: this repository's main at the start of session 8 (S8-M-01).
TEST_COMMIT: Final[str] = "2bae2aa5ca24802857f9b7dd204aa1400ade731a"


def rehearsal(root: Path = ROOT) -> dict[str, Any]:
    """The round and the stand-in commit the rehearsal uses, with the seed and ``d_{-1}``."""
    document = json.loads((root / ROUND).read_text(encoding="utf-8"))
    signature, commit = bytes.fromhex(document["signature"]), bytes.fromhex(TEST_COMMIT)
    return {
        "round": int(document["round"]),
        "signature": str(document["signature"]),
        "commit": TEST_COMMIT,
        "seed": str(protocol.contest_seed(signature, commit)),
        "genesis": protocol.genesis(commit),
        "days": DAYS,
    }


def first_difference(mine: Any, theirs: Any, path: str = "") -> str | None:
    """Where two JSON values first differ (a ``/``-separated path, with both values); ``None`` when
    they are equal. Keys are visited in sorted order, list items in order."""
    if isinstance(mine, dict) and isinstance(theirs, dict):
        for key in sorted(set(mine) | set(theirs)):
            if key not in mine or key not in theirs:
                return f"{path}/{key}: present on one side only"
            found = first_difference(mine[key], theirs[key], f"{path}/{key}")
            if found is not None:
                return found
        return None
    if isinstance(mine, list) and isinstance(theirs, list):
        if len(mine) != len(theirs):
            return f"{path}: {len(mine)} items here, {len(theirs)} in the reference"
        for index, (a, b) in enumerate(zip(mine, theirs, strict=True)):
            found = first_difference(a, b, f"{path}/{index}")
            if found is not None:
                return found
        return None
    if type(mine) is not type(theirs) or mine != theirs:
        return f"{path}: {mine!r} here, {theirs!r} in the reference"
    return None


def statistic_check(mine: dict[str, Any], theirs: dict[str, Any] | None) -> dict[str, Any]:
    """The statistic revealed after the last day against the reference's, every field exactly.

    Both seeds are returned as decimal strings, for JavaScript (see the module's docstring).
    """
    if theirs is None:
        difference: str | None = "the reference has no statistic"
    else:
        difference = first_difference(mine, theirs)
    return {
        "mine": {**mine, "seed": str(mine["seed"])},
        "reference": None if theirs is None else {**theirs, "seed": str(theirs["seed"])},
        "equal": difference is None,
        "difference": difference,
    }


def check(upto: int, root: Path = ROOT) -> dict[str, Any]:
    """Reveal days ``0..upto`` and compare each with the native reference, exactly.

    Raises:
        ValueError: ``upto`` outside ``0 .. 119``.
    """
    shown = rehearsal(root)
    reference = json.loads((root / REFERENCE).read_text(encoding="utf-8"))
    signature, commit = bytes.fromhex(shown["signature"]), bytes.fromhex(TEST_COMMIT)
    started = time.perf_counter()
    result = reveal(signature, commit, upto, root)
    seconds = time.perf_counter() - started
    days: list[dict[str, Any]] = []
    for mine, theirs in zip(result["days"], reference["days"][: upto + 1], strict=True):
        equal = mine["digest"] == theirs["digest"] and mine["json"] == theirs["json"]
        difference = None
        if not equal:
            difference = first_difference(json.loads(mine["json"]), json.loads(theirs["json"]))
            if difference is None:
                difference = "the day's results are equal; the digest is not"
        days.append(
            {
                "day": mine["day"],
                "digest": mine["digest"],
                "reference": theirs["digest"],
                "equal": equal,
                "difference": difference,
            }
        )
    header = {
        "round": int(reference["round"]) == shown["round"],
        "commit": reference["commit"] == TEST_COMMIT,
        "seed": str(result["seed"]) == str(reference["seed"]),
        "genesis": result["genesis"] == reference["genesis"],
    }
    # Only the last day's reveal carries the statistic (PREREG-1 section 8: "computed once after
    # the last day"); an earlier reveal has none to compare.
    statistic = None
    if "statistic" in result:
        statistic = statistic_check(result["statistic"], reference.get("statistic"))
    return {
        "seed": str(result["seed"]),
        "genesis": result["genesis"],
        "shocks": result["shocks"],
        "header": header,
        "days": days,
        "statistic": statistic,
        "equal": all(header.values())
        and all(day["equal"] for day in days)
        and (statistic is None or statistic["equal"]),
        "seconds": seconds,
    }


def handle(action: str, payload_json: str) -> str:
    """The worker's entry point: ``rehearsal`` or ``check`` (``{"upto": k}``), as canonical JSON."""
    payload = json.loads(payload_json)
    if action == "rehearsal":
        out = rehearsal()
    elif action == "check":
        upto = payload["upto"]
        if not isinstance(upto, int) or isinstance(upto, bool):
            raise ValueError("upto is a whole number of days")
        out = check(upto)
    else:
        raise ValueError(f"unknown action {action!r}")
    return json.dumps(out, sort_keys=True, separators=(",", ":"))
