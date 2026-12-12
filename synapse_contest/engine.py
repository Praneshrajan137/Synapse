"""The frozen engine's hourly physics, accounted day by day, for any horizon and any shocks.

``synapse_kernel.release.engine.run`` runs a replicate whose horizon the world fixes (its warm-up
and 7 measured days) and meets one shock, and it reports only the measured totals. The contest
needs 120 measured days, several shocks at once, and each day's results. So this module repeats the
frozen ``run`` line for line, with three changes and nothing else:

1. the horizon and the start of measurement are arguments, not the world's;
2. an order's landing hour comes from an ``arrival`` function, given the whole scenario (the
   contest's lands it at the latest time any of its shocks implies);
3. every measured hour's quantities are also added to their day's row.

It reuses the frozen ``observe``, ``initial_stock``, ``_batch_slots`` and ``_check_orders``, so a
store sees exactly what it would see in a replicate. ``tests/contest/test_engine.py`` runs both
engines on the release world's own scenarios (every cell, many seeds, the incumbent and SYNAPSE)
and requires every field of every outcome to be equal, and the days to add up to the totals.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Protocol

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.engine import (
    _NO_EXPIRY,
    OPEN_ORDER_SLOTS,
    Outcome,
    _batch_slots,
    _check_orders,
    initial_stock,
    observe,
)
from synapse_kernel.release.world import HOURS_PER_DAY

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from synapse_kernel.release.engine import ReleasePolicy
    from synapse_kernel.release.world import ReleaseWorld

__all__ = ["DAY_FIELDS", "Ledger", "Runnable", "run_days"]

I64 = npt.NDArray[np.int64]
#: Quantities accounted per measured day (the measured totals of ``Outcome``).
DAY_FIELDS: tuple[str, ...] = ("demanded", "sold", "lost", "wasted", "holding2", "received")


class Runnable(Protocol):
    """What the engine needs of a scenario: its demand, shelf lives and cell."""

    @property
    def demand(self) -> I64: ...

    @property
    def shelf_life(self) -> I64: ...

    @property
    def cell(self) -> str: ...


@dataclasses.dataclass(frozen=True)
class Ledger:
    """The frozen engine's ``Outcome``, and the same measured quantities day by day."""

    outcome: Outcome
    days: dict[str, I64]
    """``DAY_FIELDS`` name to an array of shape ``(replicates, measured days, items)``."""


def run_days(
    world: ReleaseWorld,
    scenarios: Sequence[Any],
    policy: ReleasePolicy,
    horizon: int,
    start_measure: int,
    arrival: Callable[[ReleaseWorld, Any, int, int], int],
) -> Ledger:
    """Run ``policy`` on every scenario for ``horizon`` hours, measuring from ``start_measure``.

    ``arrival(world, scenario, supplier, placed)`` gives the hour an order placed at cut-off
    ``placed`` lands. The body is ``synapse_kernel.release.engine.run``'s, changed only as the
    module's docstring says.

    Raises:
        ValueError: As the frozen ``run``: scenarios of different cells, a bad order, an item
            exceeding its slots; and a horizon or start that is not whole days.
    """
    if not scenarios:
        raise ValueError("no scenario to run")
    if horizon % HOURS_PER_DAY or start_measure % HOURS_PER_DAY or not 0 <= start_measure < horizon:
        raise ValueError("the horizon and the start of measurement are whole days, start first")
    cells = {s.cell for s in scenarios}
    if len(cells) != 1:
        raise ValueError(f"a batch runs one cell, got {sorted(cells)}")
    reps = len(scenarios)
    items = len(world.items)
    shelf = scenarios[0].shelf_life
    demand = np.stack([s.demand for s in scenarios])  # (R, H, I)
    if demand.shape != (reps, horizon, items):
        raise ValueError(f"scenario demand has shape {demand.shape[1:]}, not {(horizon, items)}")
    measured_days = (horizon - start_measure) // HOURS_PER_DAY

    slots = _batch_slots(world, shelf)
    qty = np.zeros((reps, items, slots), dtype=np.int64)
    expiry = np.full((reps, items, slots), _NO_EXPIRY, dtype=np.int64)
    batches = np.zeros((reps, items), dtype=np.int64)
    initial = initial_stock(world)
    qty[:, :, 0] = initial
    expiry[:, :, 0] = shelf
    batches[:, :] = (initial > 0).astype(np.int64)
    expiry[:, :, 0] = np.where(initial > 0, shelf, _NO_EXPIRY)

    arrivals = np.zeros((reps, items, horizon), dtype=np.int64)
    open_qty = np.zeros((reps, items, OPEN_ORDER_SLOTS), dtype=np.int64)
    open_placed = np.full((reps, items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)
    open_due = np.full((reps, items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)
    landed_lead = np.full((reps, items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)

    sales_log = np.zeros((reps, horizon, items), dtype=np.int32)
    receipts_log = np.zeros((reps, horizon, items), dtype=np.int32)
    totals = {
        name: np.zeros((reps, items), dtype=np.int64)
        for name in (
            "demanded",
            "sold",
            "lost",
            "wasted",
            "holding2",
            "received",
            "received_all",
            "wasted_all",
            "sold_all",
        )
    }
    by_day = {name: np.zeros((reps, measured_days, items), dtype=np.int64) for name in DAY_FIELDS}
    supplier_index = {s.name: j for j, s in enumerate(world.suppliers)}
    item_supplier = np.array([supplier_index[item.supplier] for item in world.items])
    cutoffs = {j: set(s.cutoff_hours) for j, s in enumerate(world.suppliers)}
    policy.start(reps)
    sales_from = 0  # sales of the decision hour come after it: shown at the next call
    receipts_from = 0  # receipts of the decision hour come before it: shown at that call
    # Slots past ``active`` are empty in every row: the hourly work runs on live slots only.
    active = int(batches.max())

    for hour in range(horizon):
        measured = hour >= start_measure
        day = (hour - start_measure) // HOURS_PER_DAY
        # 1. expiry: a row's batches are in receipt order, which is expiry order (one shelf life
        # per item), so only the front batch can be due; drop it, as often as one is.
        while active > 0:
            front = expiry[:, :, 0] <= hour
            if not front.any():
                break
            waste = np.where(front, qty[:, :, 0], 0)
            totals["wasted_all"] += waste
            if measured:
                totals["wasted"] += waste
                by_day["wasted"][:, day] += waste
            expiring = front[:, :, None]
            live_q = qty[:, :, :active]
            live_x = expiry[:, :, :active]
            shifted_q = np.concatenate([live_q[:, :, 1:], np.zeros_like(live_q[:, :, :1])], axis=-1)
            shifted_x = np.concatenate(
                [live_x[:, :, 1:], np.full_like(live_x[:, :, :1], _NO_EXPIRY)], axis=-1
            )
            qty[:, :, :active] = np.where(expiring, shifted_q, live_q)
            expiry[:, :, :active] = np.where(expiring, shifted_x, live_x)
            batches = batches - front
            active = int(batches.max())
        # 2. receipts: one new batch per item that receives units this hour.
        landing = arrivals[:, :, hour]
        if landing.any():
            rr, ii = np.nonzero(landing)
            pos = batches[rr, ii]
            if int(pos.max()) >= slots:
                raise ValueError("an item holds more batches than its slots allow")
            qty[rr, ii, pos] = landing[rr, ii]
            expiry[rr, ii, pos] = hour + shelf[ii]
            batches[rr, ii] += 1
            active = int(batches.max())
            receipts_log[:, hour, :] = landing
            totals["received_all"] += landing
            if measured:
                totals["received"] += landing
                by_day["received"][:, day] += landing
            due_now = open_due == hour
            landed_lead = np.where(due_now, hour - open_placed, landed_lead)
            open_qty = np.where(due_now, 0, open_qty)
            open_placed = np.where(due_now, -1, open_placed)
            open_due = np.where(due_now, -1, open_due)
        # 3. decision at any supplier's cut-off.
        deciding_suppliers = [j for j, hours in cutoffs.items() if hour % HOURS_PER_DAY in hours]
        if deciding_suppliers:
            deciding = np.isin(item_supplier, deciding_suppliers)
            obs = observe(
                hour,
                deciding,
                sales_log[:, sales_from:hour, :],
                receipts_log[:, receipts_from : hour + 1, :],
                qty[:, :, : max(active, 1)],
                expiry[:, :, : max(active, 1)],
                open_qty,
                open_placed,
                landed_lead,
            )
            orders = np.asarray(policy.decide(obs))
            _check_orders(orders, deciding, reps, items)
            landed_lead = np.full_like(landed_lead, -1)
            sales_from, receipts_from = hour, hour + 1
            for j in deciding_suppliers:
                cols = np.nonzero(item_supplier == j)[0]
                for r, scenario in enumerate(scenarios):
                    due = arrival(world, scenario, j, hour)
                    placed = orders[r, cols]
                    if not placed.any():
                        continue
                    free = np.argmax(open_qty[r, cols, :] == 0, axis=-1)
                    full = open_qty[r, cols, free] != 0
                    if bool((full & (placed > 0)).any()):
                        raise ValueError("an item exceeds its open-order slots")
                    put = placed > 0
                    c, f = cols[put], free[put]
                    open_qty[r, c, f] = placed[put]
                    open_placed[r, c, f] = hour
                    open_due[r, c, f] = due
                    if due < horizon:
                        arrivals[r, cols, due] += placed
        # 4. sales, oldest batch first.
        wanted = demand[:, hour, :]
        live = qty[:, :, :active]
        on_hand_start = live.sum(axis=-1)
        sold = np.minimum(wanted, on_hand_start)
        before = np.cumsum(live, axis=-1) - live
        take = np.clip(sold[:, :, None] - before, 0, live)
        qty[:, :, :active] = live - take
        on_hand_end = on_hand_start - sold
        sales_log[:, hour, :] = sold
        totals["sold_all"] += sold
        if measured:
            totals["demanded"] += wanted
            totals["sold"] += sold
            totals["lost"] += wanted - sold
            totals["holding2"] += on_hand_start + on_hand_end
            by_day["demanded"][:, day] += wanted
            by_day["sold"][:, day] += sold
            by_day["lost"][:, day] += wanted - sold
            by_day["holding2"][:, day] += on_hand_start + on_hand_end

    outcome = Outcome(
        demanded=totals["demanded"],
        sold=totals["sold"],
        lost=totals["lost"],
        wasted=totals["wasted"],
        holding2=totals["holding2"],
        received=totals["received"],
        end_on_hand=qty.sum(axis=-1),
        end_on_order=open_qty.sum(axis=-1),
        received_all=totals["received_all"],
        wasted_all=totals["wasted_all"],
        sold_all=totals["sold_all"],
        initial=np.broadcast_to(initial, (reps, items)).copy(),
    )
    return Ledger(outcome=outcome, days=by_day)
