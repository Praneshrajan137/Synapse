"""The contest's scenario: cell N's frozen world for 120 measured days, with Poisson shocks.

PREREG-1 section 8: "in cell N's world with shocks arriving as a Poisson process of rate one per 14
simulated days for each of the three types (parameters drawn as in S1 to S3), for 120 simulated
days". Like a replicate's (``synapse_kernel.release.scenario``), the scenario is a pure function of
(world, seed), drawn entirely before either store acts, from counter-based draws only, so neither
store can move a draw and both meet the same demand and shocks.

The implementation choices the sealed text leaves open (PREREG-1 section 9), recorded with the
session's record and fixed when the contest's commit is published:

1. **The horizon.** The world's own warm-up (``ReleaseWorld.warmup_days``: 6 days) precedes day 0,
   unpriced and unrevealed, as for every replicate (PREREG-1 section 1); days 0 to 119 are revealed.
2. **Demand.** The frozen construction (:func:`hourly_means`, :func:`units`), extended to any
   horizon: every draw is keyed by its hour and item, so the first 13 days equal a 13-day replicate
   of cell N at the same seed (``tests/contest/test_world.py`` holds both equal to the frozen
   code's).
3. **Shock counts.** Per type, ``Poisson(120 / 14)`` by the kernel's exact sampler, one uniform from
   purpose :data:`SHOCK_COUNT` (a number no frozen stream uses) at entity = the type's code.
4. **Onsets.** Given the count, each onset uniform over the 120 revealed days (a Poisson process's
   onsets given their number are independent uniforms), at purpose ``SHOCK_ONSET``, entity = the
   type's code, slot = the shock's number. Unlike a replicate's single shock, an onset is not held
   back so that the shock fits: a shock may run past day 119, and the run simply ends.
5. **Parameters.** As S1 to S3 (``synapse_kernel.release.cells.draw_shock``): a surge lasts
   ``U(1, 3)`` days, multiplies demand by ``U(1.5, 3)`` on 30% of items (rounded up) drawn by
   count; a delay picks one supplier and multiplies its lead time by ``U(2, 4)`` for ``U(2, 4)``
   days; an outage picks one supplier and delivers nothing for ``U(1, 3)`` days. Each draw is at
   the frozen purpose, entity = the type's code (the surge's items: entity = the item), slot = the
   shock's number, so every shock has draws of its own.
6. **Overlaps.** Surges add: each adds its own extra demand, from the frozen surge streams at index
   = the surge's number (surge 0 is the frozen construction). An order lands at the latest of the
   times every shock implies for it (:func:`arrival_hour`), each by the frozen rule, so one shock
   alone lands every order exactly where a replicate's would.
"""

from __future__ import annotations

import dataclasses
import hashlib
import math
from typing import TYPE_CHECKING, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.cells import Shock, shelf_lives
from synapse_kernel.release.rng import Purpose, uniforms
from synapse_kernel.release.sampling import poisson_inverse
from synapse_kernel.release.scenario import arrival_hour as frozen_arrival_hour
from synapse_kernel.release.scenario import demand_means
from synapse_kernel.release.world import HOURS_PER_DAY, HOURS_PER_WEEK

if TYPE_CHECKING:
    from collections.abc import Sequence

    from synapse_kernel.release.world import ReleaseWorld

__all__ = [
    "DAYS",
    "SHOCK_COUNT",
    "TYPES",
    "ContestScenario",
    "arrival_hour",
    "build",
    "draw_shocks",
    "hourly_means",
    "units",
]

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

#: The contest's revealed days (PREREG-1 section 8).
DAYS: Final[int] = 120
#: One shock of each type per 14 simulated days, on average (PREREG-1 section 8).
DAYS_PER_SHOCK: Final[int] = 14
#: The shock types in the order of their codes (the entity of their draws).
TYPES: Final[tuple[str, ...]] = ("surge", "delay", "outage")
#: The purpose of each type's shock count: a number no frozen stream uses (the frozen ones are 1
#: to 14, ``synapse_kernel.release.rng.Purpose``).
SHOCK_COUNT: Final[int] = 20
#: A shock's number is a draw's index field or slot; 8 bits hold the index (``rng.INDEX_BITS``).
MAX_SHOCKS_PER_TYPE: Final[int] = 255


@dataclasses.dataclass(frozen=True)
class ContestScenario:
    """Everything random about the contest, fixed before it runs."""

    seed: int
    days: int
    """Revealed days run (day 0 to ``days - 1``); the shocks are drawn for all of :data:`DAYS`."""
    warmup_days: int
    demand: I64
    """Units demanded per hour per item, shape ``(horizon_hours, items)``."""
    shocks: tuple[Shock, ...]
    shelf_life: I64
    cell: str = "N"

    @property
    def horizon_hours(self) -> int:
        return (self.warmup_days + self.days) * HOURS_PER_DAY

    @property
    def measured_start_hour(self) -> int:
        return self.warmup_days * HOURS_PER_DAY

    def demand_digest(self) -> str:
        return hashlib.sha256(np.ascontiguousarray(self.demand).tobytes()).hexdigest()


def hourly_means(world: ReleaseWorld, seed: int, horizon_hours: int) -> F64:
    """``scenario.hourly_means`` for any horizon: cell N's hourly means, day factors included."""
    days = horizon_hours // HOURS_PER_DAY
    week = demand_means(world)
    base = week[np.arange(horizon_hours) % HOURS_PER_WEEK]
    store_draws = uniforms(seed, Purpose.DAY_STORE, 0, np.arange(days))
    store = np.asarray(world.day_store_factors, dtype=np.float64)[
        np.floor(store_draws * len(world.day_store_factors)).astype(np.int64)
    ]
    item_draws = uniforms(
        seed, Purpose.DAY_ITEM, np.arange(len(world.items))[None, :], np.arange(days)[:, None]
    )
    item_day = np.asarray(world.day_item_factors, dtype=np.float64)[
        np.floor(item_draws * len(world.day_item_factors)).astype(np.int64)
    ]
    day_of_hour = np.arange(horizon_hours) // HOURS_PER_DAY
    out: F64 = base * store[day_of_hour][:, None] * item_day[day_of_hour]
    return out


def units(
    seed: int,
    means: F64,
    rows: npt.NDArray[np.int64],
    cols: npt.NDArray[np.int64],
    purposes: tuple[int, int],
    q: float,
    index: int = 0,
) -> I64:
    """``scenario._units`` on a sub-grid: the units at hours ``rows`` and items ``cols``.

    Every draw is keyed by (purpose, item, hour, index), so the sub-grid's units are exactly the
    full grid's at those hours and items; ``means`` has shape ``(len(rows), len(cols))``.
    """
    singles, pairs = purposes
    entity = cols[None, :]
    slot = rows[:, None]
    events = means / (1.0 + q)
    one = poisson_inverse(uniforms(seed, singles, entity, slot, index), events * (1.0 - q))
    two = poisson_inverse(uniforms(seed, pairs, entity, slot, index), events * q)
    out: I64 = one + 2 * two
    return out


def _u(seed: int, purpose: int, entity: int, slot: int) -> float:
    return float(uniforms(seed, purpose, entity, slot)[0])


def draw_shocks(world: ReleaseWorld, seed: int, start_hour: int) -> tuple[Shock, ...]:
    """Every shock of the contest, by type then number: counts, onsets and parameters.

    Raises:
        ValueError: A type drew more shocks than a draw's index field can number.
    """
    window = DAYS * HOURS_PER_DAY
    mean = DAYS / DAYS_PER_SHOCK
    shocks: list[Shock] = []
    for code, kind in enumerate(TYPES):
        count = int(poisson_inverse(_u(seed, SHOCK_COUNT, code, 0), mean))
        if count > MAX_SHOCKS_PER_TYPE:
            raise ValueError(f"{count} {kind} shocks: more than a draw's index can number")
        for k in range(count):
            onset = start_hour + _u(seed, Purpose.SHOCK_ONSET, code, k) * window
            if kind == "surge":
                duration = (1.0 + 2.0 * _u(seed, Purpose.SHOCK_DURATION, code, k)) * HOURS_PER_DAY
                size = 1.5 + 1.5 * _u(seed, Purpose.SHOCK_SIZE, code, k)
                chosen_count = math.ceil(3 * len(world.items) / 10)
                draws = uniforms(seed, Purpose.SHOCK_ITEMS, np.arange(len(world.items)), k)
                chosen = np.argsort(draws, kind="stable")[:chosen_count]
                items = tuple(sorted(int(i) for i in chosen))
                shocks.append(Shock("surge", onset, duration, items, size))
                continue
            supplier = int(
                math.floor(_u(seed, Purpose.SHOCK_SUPPLIER, code, k) * len(world.suppliers))
            )
            if kind == "delay":
                duration = (2.0 + 2.0 * _u(seed, Purpose.SHOCK_DURATION, code, k)) * HOURS_PER_DAY
                size = 2.0 + 2.0 * _u(seed, Purpose.SHOCK_SIZE, code, k)
                shocks.append(Shock("delay", onset, duration, (), size, supplier))
            else:
                duration = (1.0 + 2.0 * _u(seed, Purpose.SHOCK_DURATION, code, k)) * HOURS_PER_DAY
                shocks.append(Shock("outage", onset, duration, (), 1.0, supplier))
    return tuple(shocks)


def build(world: ReleaseWorld, seed: int, days: int = DAYS) -> ContestScenario:
    """The contest's scenario at ``seed``, run for ``days`` revealed days (shocks drawn for all).

    Raises:
        ValueError: ``days`` outside ``1 .. DAYS``.
    """
    if not 1 <= days <= DAYS:
        raise ValueError(f"the contest reveals days 0 to {DAYS - 1}; {days} days asked")
    warmup = world.warmup_days
    horizon = (warmup + days) * HOURS_PER_DAY
    shocks = draw_shocks(world, seed, warmup * HOURS_PER_DAY)
    means = hourly_means(world, seed, horizon)
    q = world.pair_share
    hours = np.arange(horizon, dtype=np.int64)
    items = np.arange(len(world.items), dtype=np.int64)
    demand = units(seed, means, hours, items, (Purpose.DEMAND, Purpose.DEMAND_PAIRS), q)
    surge_number = 0
    for shock in shocks:
        if shock.kind != "surge":
            continue
        rows = np.nonzero((hours >= shock.onset_hour) & (hours < shock.end_hour))[0].astype(
            np.int64
        )
        cols = np.asarray(shock.items, dtype=np.int64)
        if rows.size:
            extra_means = means[np.ix_(rows, cols)] * (shock.size - 1.0)
            extra = units(
                seed,
                extra_means,
                rows,
                cols,
                (Purpose.SURGE_DEMAND, Purpose.SURGE_PAIRS),
                q,
                index=surge_number,
            )
            demand[np.ix_(rows, cols)] += extra
        surge_number += 1
    return ContestScenario(
        seed=seed,
        days=days,
        warmup_days=warmup,
        demand=demand,
        shocks=shocks,
        shelf_life=shelf_lives(world, "N"),
    )


def arrival_hour(world: ReleaseWorld, shocks: Sequence[Shock], supplier: int, placed: int) -> int:
    """When an order placed at cut-off ``placed`` with ``supplier`` lands: the latest of the times
    each shock's frozen rule gives it, and the nominal time if no shock applies."""
    nominal = placed + world.suppliers[supplier].lead_time_hours
    latest = nominal
    for shock in shocks:
        latest = max(latest, frozen_arrival_hour(world, shock, supplier, placed))
    return latest
