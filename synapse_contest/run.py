"""Both stores, day by day, and the reveal (PREREG-1 section 8; CONTEST-PROTOCOL.md sections 3, 4).

``python -I synapse_contest/launch.py --round FILE --commit HEX --upto K --out FILE`` verifies the
round's signature against quicknet's public key (CONTEST-PROTOCOL.md section 5), then writes the
seed, ``d_{-1}`` and, for each revealed day ``0..K``, its canonical JSON and ``d_k``. Once day 119
is revealed it writes the contest's one statistic too (:mod:`synapse_contest.statistic`). The
round file is downloaded from a relay, so the command runs isolated, through its launcher
(:mod:`synapse_contest.launch`).

The stores (PREREG-1 section 8): ``rule``, the incumbent tuned on pooled shocks that freeze W
selected for the contest (``incumbent-report.json``'s ``contest_incumbent``: I2-P); ``synapse``,
freeze C's composition with W's parameters (``docs/truth/composition/params-W.json``). Each runs
the same scenario in a process of its own state; a store's day ``k`` depends only on what happened
before it, so running days ``0..K`` gives the same days as running all 120 and reading the first.

A day's record (an implementation choice, fixed with the contest's commit, protocol section 2):

* ``day``: its number, 0 to 119;
* ``shocks``: every shock active at any hour of that day: kind, onset and end hour, and its size,
  supplier or item count;
* ``stores``: for each store, the day's totals over items of units demanded, sold, lost, wasted
  and received, doubled unit-hours held, and ``cost``: the sealed objective's money for that
  store-day (PREREG-1 section 2's per-item sum, without the division by 7 measured days, since a
  contest day is one day), summed over items with ``math.fsum`` in item order.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from synapse_contest import protocol, statistic
from synapse_contest.engine import DAY_FIELDS, Ledger, run_days
from synapse_contest.world import DAYS, ContestScenario, arrival_hour, build
from synapse_kernel.release.objective import PRIMARY
from synapse_kernel.release.world import HOURS_PER_DAY

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_kernel.release.cells import Shock
    from synapse_kernel.release.engine import ReleasePolicy
    from synapse_kernel.release.world import ReleaseWorld

__all__ = ["STORES", "checked_round", "day_records", "main", "reveal", "run_store"]

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
STORES: Final[tuple[str, ...]] = ("rule", "synapse")
REPORT: Final[str] = "docs/truth/world/incumbent-report.json"
PARAMS: Final[str] = "docs/truth/composition/params-W.json"


def _arrival(world: ReleaseWorld, scenario: ContestScenario, supplier: int, placed: int) -> int:
    return arrival_hour(world, scenario.shocks, supplier, placed)


def run_store(world: ReleaseWorld, scenario: ContestScenario, policy: ReleasePolicy) -> Ledger:
    """One store over the scenario's warm-up and revealed days."""
    return run_days(
        world,
        [scenario],
        policy,
        scenario.horizon_hours,
        scenario.measured_start_hour,
        _arrival,
    )


def store_policies(
    root: Path = ROOT,
) -> tuple[ReleaseWorld, dict[str, Callable[[], ReleasePolicy]]]:
    """The frozen world, checked, and a fresh policy for each store."""
    from synapse_kernel.challengers.registry import build as build_component
    from synapse_kernel.release import integrity
    from synapse_kernel.release.incumbent import Incumbent, load_incumbent_tables
    from synapse_kernel.release.world import load_release_world

    world, tables = load_release_world(), load_incumbent_tables()
    integrity.assert_world_frozen(world)
    integrity.assert_tables_frozen(tables)
    version = json.loads((root / REPORT).read_text(encoding="utf-8"))["contest_incumbent"]
    params = json.loads((root / PARAMS).read_text(encoding="utf-8"))
    return world, {
        "rule": lambda: Incumbent(world, tables[version]),
        "synapse": lambda: build_component("synapse", world, tables, params),
    }


def _shock_record(shock: Shock) -> dict[str, Any]:
    out: dict[str, Any] = {
        "kind": shock.kind,
        "onset_hour": shock.onset_hour,
        "end_hour": shock.end_hour,
    }
    if shock.kind == "surge":
        out["size"] = shock.size
        out["items"] = len(shock.items)
    else:
        out["supplier"] = shock.supplier
        if shock.kind == "delay":
            out["size"] = shock.size
    return out


def _day_cost(world: ReleaseWorld, ledger: Ledger, day: int) -> float:
    """The objective's money for one store-day: ``item_costs``' formula, without ``/ 7``."""
    weights = PRIMARY
    prices = np.array([item.price for item in world.items], dtype=np.float64)
    lost = ledger.days["lost"][0, day].astype(np.float64)
    wasted = ledger.days["wasted"][0, day].astype(np.float64)
    held = ledger.days["holding2"][0, day].astype(np.float64)
    per_item = prices * (
        weights.lost_sale * lost + weights.waste * wasted + weights.holding_per_h2 * held
    )
    return math.fsum(float(v) for v in per_item)


def day_records(
    world: ReleaseWorld, scenario: ContestScenario, ledgers: dict[str, Ledger]
) -> list[dict[str, Any]]:
    """Every revealed day's record, both stores."""
    start = scenario.measured_start_hour
    records: list[dict[str, Any]] = []
    for day in range(scenario.days):
        lo, hi = start + day * HOURS_PER_DAY, start + (day + 1) * HOURS_PER_DAY
        active = [
            _shock_record(s)
            for s in sorted(scenario.shocks, key=lambda s: (s.onset_hour, s.kind))
            if s.onset_hour < hi and s.end_hour > lo
        ]
        stores: dict[str, Any] = {}
        for name in STORES:
            ledger = ledgers[name]
            totals = {field: int(ledger.days[field][0, day].sum()) for field in DAY_FIELDS}
            stores[name] = {**totals, "cost": _day_cost(world, ledger, day)}
        records.append({"day": day, "shocks": active, "stores": stores})
    return records


def reveal(signature: bytes, commit: bytes, upto: int, root: Path = ROOT) -> dict[str, Any]:
    """The contest's seed, ``d_{-1}``, and days ``0..upto`` with their JSON and chained digests;
    with day 119, the last, the contest's one statistic too (PREREG-1 section 8).

    Raises:
        ValueError: ``upto`` outside ``0 .. 119``, or a malformed signature or commit.
    """
    if not 0 <= upto < DAYS:
        raise ValueError(f"the contest reveals days 0 to {DAYS - 1}; day {upto} asked")
    seed = protocol.contest_seed(signature, commit)
    world, policies = store_policies(root)
    scenario = build(world, seed, upto + 1)
    ledgers = {name: run_store(world, scenario, make()) for name, make in policies.items()}
    records = day_records(world, scenario, ledgers)
    texts = [protocol.canonical(record) for record in records]
    digests = protocol.chain(commit, texts)
    result: dict[str, Any] = {
        "seed": seed,
        "genesis": protocol.genesis(commit),
        "shocks": len(scenario.shocks),
        "days": [
            {"day": r["day"], "json": t.decode("utf-8"), "digest": d}
            for r, t, d in zip(records, texts, digests, strict=True)
        ],
    }
    if upto == DAYS - 1:
        result["statistic"] = statistic.compute(statistic.differences(records), signature)
    return result


def checked_round(round_doc: Mapping[str, Any]) -> tuple[int, bytes]:
    """A drand round's number and signature, once the signature verifies against quicknet's
    public key (CONTEST-PROTOCOL.md section 5: "verify its signature, derive the seed").

    Raises:
        ValueError: A malformed round, or a signature that does not verify.
    """
    # py_ecc, the verifier's one dependency, is the native command's only one beyond the kernel's.
    from synapse_beacon import verify

    try:
        number, signature = round_doc["round"], str(round_doc["signature"])
    except (KeyError, TypeError) as error:
        raise ValueError(f"not a drand round: {error!r}") from error
    # A round is a JSON integer. int() would truncate 34052212.5 to a round it is not, raise
    # OverflowError on 1e309 (infinity), and read "34052212" or true as numbers (CodeRabbit on
    # #164).
    if type(number) is not int:
        raise ValueError(f"not a drand round: round {number!r} is not an integer")
    # A round signs its number as 8 unsigned bytes, and quicknet's first is 1: outside that range
    # the verifier's encoding would raise OverflowError, past this function's contract and the
    # command's refusal (CodeRabbit on #164).
    if not 1 <= number < 2**64:
        raise ValueError(f"not a drand round: round {number} is not between 1 and 2**64 - 1")
    if not verify(number, signature):
        raise ValueError(f"round {number}'s signature does not verify against quicknet's key")
    return number, bytes.fromhex(signature)


def main(argv: Sequence[str] | None = None) -> int:
    """The contest's command (:mod:`synapse_contest.launch` starts it isolated)."""
    parser = argparse.ArgumentParser(prog="python -I synapse_contest/launch.py")
    parser.add_argument("--round", type=Path, required=True, help="a drand round's JSON")
    parser.add_argument("--commit", required=True, help="the contest commit, 40 hex digits")
    parser.add_argument("--upto", type=int, required=True, help="the last day to reveal")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    round_doc = json.loads(args.round.read_text(encoding="utf-8"))
    try:
        number, signature = checked_round(round_doc)
    except ValueError as error:
        raise SystemExit(f"refused: {error}") from error
    result = reveal(signature, bytes.fromhex(args.commit), args.upto)
    result["round"] = number
    result["commit"] = args.commit
    text = json.dumps(result, sort_keys=True, separators=(",", ":"))
    args.out.write_bytes(text.encode("utf-8") + b"\n")
    summary: dict[str, Any] = {
        "seed": result["seed"],
        "days": len(result["days"]),
        "out": str(args.out),
    }
    if "statistic" in result:
        summary["statistic"] = {k: result["statistic"][k] for k in ("estimate", "low", "high")}
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(
        "start the contest isolated, through its launcher: python -I synapse_contest/launch.py "
        "--round FILE --commit HEX --upto K --out FILE"
    )
