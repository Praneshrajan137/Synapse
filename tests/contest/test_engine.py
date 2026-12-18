"""The contest's engine computes exactly what the frozen engine computes (truth session 8, P4).

``synapse_contest.engine.run_days`` repeats ``synapse_kernel.release.engine.run`` with a horizon,
a measurement start and an arrival rule as arguments, and day-by-day accounting. On the release
world's own scenarios, with the frozen arrival rule, every field of every outcome must equal the
frozen engine's, for every cell, for the incumbent and for SYNAPSE; and the days must add up to
the measured totals. The multi-shock arrival rule must equal the frozen one for a single shock.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from synapse_contest.engine import DAY_FIELDS, run_days
from synapse_contest.world import arrival_hour
from synapse_kernel.challengers.registry import build
from synapse_kernel.release import seeds
from synapse_kernel.release.cells import CELLS
from synapse_kernel.release.engine import run
from synapse_kernel.release.incumbent import Incumbent, load_incumbent_tables
from synapse_kernel.release.scenario import arrival_hour as frozen_arrival_hour
from synapse_kernel.release.scenario import build_scenario
from synapse_kernel.release.world import load_release_world

ROOT = Path(__file__).resolve().parents[2]
WORLD = load_release_world()
TABLES = load_incumbent_tables()
SELECTION = json.loads((ROOT / "docs/truth/world/incumbent-report.json").read_text("utf-8"))[
    "selection"
]
PARAMS = json.loads((ROOT / "docs/truth/composition/params-W.json").read_text("utf-8"))
#: Development seeds (k >= 64, PREREG-1 section 5): never tuning, validation or confirmatory.
INCUMBENT_SEEDS = [seeds.explore_seed(k) for k in range(64, 84)]
SYNAPSE_SEEDS = [seeds.explore_seed(k) for k in range(84, 88)]


def _frozen_arrival(world: Any, scenario: Any, supplier: int, placed: int) -> int:
    return frozen_arrival_hour(world, scenario.shock, supplier, placed)


def _both(scenario: Any, make: Any) -> None:
    frozen = run(WORLD, [scenario], make())
    ledger = run_days(
        WORLD, [scenario], make(), WORLD.horizon_hours, WORLD.measured_start_hour, _frozen_arrival
    )
    for field in dataclasses.fields(frozen):
        assert np.array_equal(getattr(frozen, field.name), getattr(ledger.outcome, field.name)), (
            scenario.cell,
            scenario.seed,
            field.name,
        )
    for name in DAY_FIELDS:
        assert ledger.days[name].shape == (1, 7, len(WORLD.items))
        assert np.array_equal(ledger.days[name].sum(axis=1), getattr(frozen, name)), name


@pytest.mark.parametrize("cell", CELLS)
def test_the_incumbent_runs_identically_in_both_engines(cell: str) -> None:
    version = SELECTION[cell]["selected"]
    for seed in INCUMBENT_SEEDS:
        _both(build_scenario(WORLD, cell, seed), lambda v=version: Incumbent(WORLD, TABLES[v]))


@pytest.mark.parametrize("cell", CELLS)
def test_synapse_runs_identically_in_both_engines(cell: str) -> None:
    for seed in SYNAPSE_SEEDS:
        _both(build_scenario(WORLD, cell, seed), lambda: build("synapse", WORLD, TABLES, PARAMS))


def test_one_shock_lands_every_order_where_the_frozen_rule_does() -> None:
    hours = range(WORLD.measured_start_hour, WORLD.horizon_hours)
    checked = 0
    for cell in ("S2", "S3"):
        for seed in INCUMBENT_SEEDS:
            shock = build_scenario(WORLD, cell, seed).shock
            for supplier in range(len(WORLD.suppliers)):
                for placed in hours:
                    want = frozen_arrival_hour(WORLD, shock, supplier, placed)
                    assert arrival_hour(WORLD, [shock], supplier, placed) == want
                    checked += 1
    assert checked == 2 * len(INCUMBENT_SEEDS) * len(WORLD.suppliers) * len(hours)


def test_no_shock_is_the_nominal_lead_time_and_several_take_the_latest() -> None:
    from synapse_kernel.release.cells import Shock

    for supplier, spec in enumerate(WORLD.suppliers):
        assert arrival_hour(WORLD, [], supplier, 200) == 200 + spec.lead_time_hours
    delay = Shock("delay", 190.0, 48.0, (), 3.0, 0)
    outage = Shock("outage", 195.0, 30.0, (), 1.0, 0)
    times = [frozen_arrival_hour(WORLD, s, 0, 200) for s in (delay, outage)]
    assert arrival_hour(WORLD, [delay, outage], 0, 200) == max(times)
    assert arrival_hour(WORLD, [outage, delay], 0, 200) == max(times)


def test_a_horizon_that_is_not_whole_days_is_refused() -> None:
    scenario = build_scenario(WORLD, "N", INCUMBENT_SEEDS[0])
    with pytest.raises(ValueError, match="whole days"):
        run_days(WORLD, [scenario], Incumbent(WORLD, TABLES["I2-N"]), 311, 144, _frozen_arrival)


@pytest.mark.parametrize("start", [-24, 312])
def test_a_start_of_measurement_outside_the_horizon_is_refused(start: int) -> None:
    """Whole days both, and the scenario's own horizon, so only the range check can refuse: a
    negative start, or one at the horizon, which would measure no day at all."""
    scenario = build_scenario(WORLD, "N", INCUMBENT_SEEDS[0])
    assert WORLD.horizon_hours == 312 and start % 24 == 0
    with pytest.raises(ValueError, match="whole days, start first"):
        run_days(WORLD, [scenario], Incumbent(WORLD, TABLES["I2-N"]), 312, start, _frozen_arrival)
