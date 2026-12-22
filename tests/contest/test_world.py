"""The contest's scenario: the frozen demand construction, extended, and its Poisson shocks.

Every draw is keyed by its hour and item, so the contest's first 13 days at a seed must equal a
13-day replicate of cell N at that seed, and a single surge drawn the contest's way must add the
demand the frozen S1 construction adds. The shocks must follow PREREG-1 section 8's parameters.
"""

from __future__ import annotations

import numpy as np
import pytest

from synapse_contest import world as contest
from synapse_kernel.release import seeds
from synapse_kernel.release.cells import Shock
from synapse_kernel.release.rng import Purpose
from synapse_kernel.release.scenario import build_scenario
from synapse_kernel.release.scenario import hourly_means as frozen_hourly_means
from synapse_kernel.release.world import HOURS_PER_DAY, load_release_world

WORLD = load_release_world()
SEEDS = [seeds.explore_seed(k) for k in range(64, 72)]


def test_hourly_means_equal_the_frozen_ones_over_a_replicates_horizon() -> None:
    for seed in SEEDS:
        mine = contest.hourly_means(WORLD, seed, WORLD.horizon_hours)
        assert np.array_equal(mine, frozen_hourly_means(WORLD, seed))


def test_the_contests_demand_begins_as_a_cell_n_replicate_at_the_same_seed() -> None:
    for seed in SEEDS[:3]:
        scenario = contest.build(WORLD, seed, days=7)
        surge_free = scenario.shocks == () or all(s.kind != "surge" for s in scenario.shocks)
        replicate = build_scenario(WORLD, "N", seed)
        assert scenario.horizon_hours == WORLD.horizon_hours
        if surge_free:
            assert np.array_equal(scenario.demand, replicate.demand)
        base = contest.units(
            seed,
            contest.hourly_means(WORLD, seed, WORLD.horizon_hours),
            np.arange(WORLD.horizon_hours, dtype=np.int64),
            np.arange(len(WORLD.items), dtype=np.int64),
            (Purpose.DEMAND, Purpose.DEMAND_PAIRS),
            WORLD.pair_share,
        )
        assert np.array_equal(base, replicate.demand)


def test_a_longer_run_extends_a_shorter_one() -> None:
    seed = SEEDS[0]
    short, long = contest.build(WORLD, seed, days=5), contest.build(WORLD, seed, days=40)
    assert short.shocks == long.shocks
    assert np.array_equal(short.demand, long.demand[: short.horizon_hours])


def test_surge_zero_adds_exactly_the_frozen_surge() -> None:
    """The frozen S1 construction for one surge, against the contest's sub-grid at index 0."""
    for seed in SEEDS:
        replicate = build_scenario(WORLD, "S1", seed)
        shock = replicate.shock
        means = frozen_hourly_means(WORLD, seed)
        hours = np.arange(WORLD.horizon_hours, dtype=np.int64)
        rows = np.nonzero((hours >= shock.onset_hour) & (hours < shock.end_hour))[0].astype(
            np.int64
        )
        cols = np.asarray(shock.items, dtype=np.int64)
        extra = contest.units(
            seed,
            means[np.ix_(rows, cols)] * (shock.size - 1.0),
            rows,
            cols,
            (Purpose.SURGE_DEMAND, Purpose.SURGE_PAIRS),
            WORLD.pair_share,
            index=0,
        )
        base = build_scenario(WORLD, "N", seed).demand.copy()
        base[np.ix_(rows, cols)] += extra
        assert np.array_equal(base, replicate.demand)


def test_the_shocks_follow_the_sealed_parameters() -> None:
    start = WORLD.warmup_days * HOURS_PER_DAY
    window = contest.DAYS * HOURS_PER_DAY
    counts = {kind: 0 for kind in contest.TYPES}
    for k in range(64, 104):
        for shock in contest.draw_shocks(WORLD, seeds.explore_seed(k), start):
            assert isinstance(shock, Shock)
            counts[shock.kind] += 1
            assert start <= shock.onset_hour < start + window
            days = shock.duration_hours / HOURS_PER_DAY
            if shock.kind == "surge":
                assert 1.0 <= days < 3.0 and 1.5 <= shock.size < 3.0
                assert len(shock.items) == 90 and list(shock.items) == sorted(set(shock.items))
            elif shock.kind == "delay":
                assert 2.0 <= days < 4.0 and 2.0 <= shock.size < 4.0
                assert 0 <= shock.supplier < len(WORLD.suppliers)
            else:
                assert 1.0 <= days < 3.0 and shock.size == 1.0
                assert 0 <= shock.supplier < len(WORLD.suppliers)
    # 40 seeds, Poisson(120 / 14 = 8.57) per type: about 343 each; far outside 250..450 is a bug.
    for kind, count in counts.items():
        assert 250 <= count <= 450, (kind, count)


def test_the_scenario_is_a_pure_function_of_its_seed() -> None:
    a = contest.build(WORLD, SEEDS[1], days=3)
    b = contest.build(WORLD, SEEDS[1], days=3)
    assert a.demand_digest() == b.demand_digest() and a.shocks == b.shocks
    c = contest.build(WORLD, SEEDS[2], days=3)
    assert c.demand_digest() != a.demand_digest()


@pytest.mark.parametrize("days", [0, 121])
def test_a_day_count_outside_the_contest_is_refused(days: int) -> None:
    """Without the check, 0 days would build the warm-up alone, and 121 a day past the window the
    shocks are drawn for; nothing after it refuses either."""
    with pytest.raises(ValueError, match=f"; {days} days asked"):
        contest.build(WORLD, SEEDS[0], days=days)


def test_more_shocks_of_a_type_than_a_draw_can_number_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A planted count of 256, one past the cap. ``draw_shocks`` draws each shock at a slot of 24
    bits, so without the cap nothing in it refuses (a surge's 8-bit index is checked only later,
    when the scenario is built)."""
    monkeypatch.setattr(contest, "poisson_inverse", lambda uniform, mean: 256)
    with pytest.raises(ValueError, match="256 surge shocks: more than a draw's index can number"):
        contest.draw_shocks(WORLD, SEEDS[0], 0)
