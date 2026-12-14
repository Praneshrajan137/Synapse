"""Stage C: how long a simulated day takes, for the rule and for SYNAPSE, cold and warm.

Truth session 8 measures PLAN 9.1 row 8's budget (a simulated day under 3 s on a mid laptop) in
each browser's worker, with this one entry point:

* a simulated day is the bench's unit (``scripts/kernel/bench.py``): one replicate's time over its
  days (13, warm-up included), cell N, the bench's scenario (tuning seed 0);
* **cold**: the arm's first replicate in this worker, once the engine is ready (Python, NumPy and
  the kernel loaded and checked) and the world, tables and scenario are built. What the arm
  imports or builds on first use is inside it: for SYNAPSE, the composition's modules, which the
  registry imports when it first builds one. The rule runs first, then SYNAPSE, in one worker,
  so neither is a fresh worker's; the page's first load, timed apart, is the rest of a visitor's
  first day;
* **warm**: a second replicate of the same arm, a fresh policy, the same scenario.

The two arms are the stores the release compares: ``rule``, cell N's selected incumbent (I2-N), and
``synapse``, freeze C's composition with W's parameters. Times come from ``time.perf_counter``,
which measures the machine, not the computation: they are reported, never compared bit for bit.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from synapse_kernel.release.engine import ReleasePolicy

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
ARMS: Final[tuple[str, ...]] = ("rule", "synapse")


def measure(root: Path = ROOT) -> dict[str, Any]:
    """Each arm's cold and warm simulated day, and what preparing them took."""
    started = time.perf_counter()
    from synapse_kernel.challengers.registry import build
    from synapse_kernel.release import seeds
    from synapse_kernel.release.engine import run
    from synapse_kernel.release.incumbent import Incumbent, load_incumbent_tables
    from synapse_kernel.release.scenario import build_scenario
    from synapse_kernel.release.world import HOURS_PER_DAY, load_release_world

    imported = time.perf_counter()
    world, tables = load_release_world(), load_incumbent_tables()
    params = json.loads((root / "docs/truth/composition/params-W.json").read_text(encoding="utf-8"))
    report = json.loads((root / "docs/truth/world/incumbent-report.json").read_text("utf-8"))
    version = report["selection"]["N"]["selected"]
    loaded = time.perf_counter()
    scenario = build_scenario(world, "N", seeds.explore_seeds(seeds.TUNING)[0])
    drawn = time.perf_counter()
    days = world.horizon_hours // HOURS_PER_DAY

    def make(name: str) -> ReleasePolicy:
        if name == "rule":
            return Incumbent(world, tables[version])
        return build("synapse", world, tables, params)

    arms: dict[str, Any] = {}
    for name in ARMS:
        replicate_seconds: list[float] = []
        for _ in range(2):
            t0 = time.perf_counter()
            run(world, [scenario], make(name))
            replicate_seconds.append(time.perf_counter() - t0)
        arms[name] = {
            "cold_day_seconds": replicate_seconds[0] / days,
            "warm_day_seconds": replicate_seconds[1] / days,
            "replicate_seconds": replicate_seconds,
        }
    return {
        "arms": arms,
        "days_per_replicate": days,
        "rule_version": version,
        "scenario_digest": scenario.demand_digest()[:16],
        "seconds": {
            "imports": imported - started,
            "world_and_tables": loaded - imported,
            "scenario": drawn - loaded,
        },
    }


def main() -> int:
    print(json.dumps(measure(), sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
