"""Hourly perishable-store simulator for Replenishment v2.

Mirrors ``synapse_kernel.release.engine.run`` step-for-step:

1. **Expiry.** Batches with ``expiry <= hour`` are discarded (waste ``W``).
2. **Receipts.** Orders landing at ``hour`` arrive as one new batch expiring
   ``hour + shelf_life_hours[i]``.
3. **Decision.** At any supplier's cut-off hour, the policy receives a frozen
   :class:`V2Observation` (no ``day_index``, ``horizon``, ``absolute_hour``,
   ``decision_seq``, or future demand) and returns whole non-negative orders.
4. **Sales.** Demand is served from on-hand stock: pure FIFO when
   ``non_fifo_share == 0.0``, or a deterministic LIFO/FIFO split when
   ``non_fifo_share > 0.0`` (Session 3 customer-picking stress test).
5. **Holding.** On-hand unit-hours are accumulated by trapezoid, doubled as
   ``holding2 = on_hand_start + on_hand_end`` to stay in exact integers.

Only hours ``>= measured_start_hour`` count toward measured metrics; warm-up
units still enter ``received_all``, ``wasted_all``, and ``sold_all`` so exact
mass conservation can be checked on every run.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Protocol

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.scenario import arrival_hour
from synapse_kernel.release.world import HOURS_PER_DAY, HOURS_PER_WEEK
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.tape import ScenarioTape

if TYPE_CHECKING:
    from synapse_kernel.release.scenario import Scenario
    from synapse_kernel.release.world import ReleaseWorld

__all__ = [
    "OPEN_ORDER_SLOTS",
    "DecisionRecord",
    "V2Config",
    "V2Observation",
    "V2Outcome",
    "V2Policy",
    "build_tape_from_release_scenario",
    "initial_stock_from_means",
    "run_tape",
]

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]

#: Expiry hour sentinel for an empty batch slot (later than any run).
_NO_EXPIRY: Final[int] = 1 << 40
#: Maximum concurrent open orders per item (matches release.engine).
OPEN_ORDER_SLOTS: Final[int] = 24
#: Forward day offsets exposed via relative covariate keys.
_COVARIATE_OFFSETS: Final[tuple[int, ...]] = (0, 1, 2)


def _readonly_i64(arr: npt.NDArray[Any]) -> I64:
    out: I64 = np.array(arr, dtype=np.int64, copy=True)
    out.setflags(write=False)
    return out


def _readonly_f64(arr: npt.NDArray[Any]) -> F64:
    out: F64 = np.array(arr, dtype=np.float64, copy=True)
    out.setflags(write=False)
    return out


def _readonly_bool(arr: npt.NDArray[Any]) -> BoolArr:
    out: BoolArr = np.array(arr, dtype=np.bool_, copy=True)
    out.setflags(write=False)
    return out


@dataclasses.dataclass(frozen=True)
class V2Observation:
    """Immutable decision-time view of one store (no absolute clock or horizon).

    Every array is defensively copied and marked read-only in ``__post_init__``.
    When ``covariates`` is present, keys are strictly relative to the decision
    day (``dow_p0..p2``, and ``holiday_p0..p2``, ``discount_p0..p2``,
    ``activity_p0..p2`` when non-``None`` on the tape).
    """

    hour_of_day: int
    day_of_week: int
    deciding: BoolArr
    sales: I64
    receipts: I64
    on_hand: I64
    hours_to_expiry: I64
    open_qty: I64
    open_age_hours: I64
    landed_lead_hours: I64
    case_pack: I64
    data_quality_ok: BoolArr
    covariates: Mapping[str, F64] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "deciding", _readonly_bool(self.deciding))
        object.__setattr__(self, "sales", _readonly_i64(self.sales))
        object.__setattr__(self, "receipts", _readonly_i64(self.receipts))
        object.__setattr__(self, "on_hand", _readonly_i64(self.on_hand))
        object.__setattr__(self, "hours_to_expiry", _readonly_i64(self.hours_to_expiry))
        object.__setattr__(self, "open_qty", _readonly_i64(self.open_qty))
        object.__setattr__(self, "open_age_hours", _readonly_i64(self.open_age_hours))
        object.__setattr__(self, "landed_lead_hours", _readonly_i64(self.landed_lead_hours))
        object.__setattr__(self, "case_pack", _readonly_i64(self.case_pack))
        object.__setattr__(self, "data_quality_ok", _readonly_bool(self.data_quality_ok))
        if self.covariates is not None:
            frozen = {str(k): _readonly_f64(v) for k, v in self.covariates.items()}
            object.__setattr__(self, "covariates", MappingProxyType(frozen))


@dataclasses.dataclass(frozen=True)
class V2Config:
    """Execution controls for :func:`run_tape`."""

    enforce_case_pack: bool = False
    parity_mode: bool = False
    non_fifo_share: float = 0.0
    record_decisions: bool = True

    def __post_init__(self) -> None:
        if not (math.isfinite(self.non_fifo_share) and 0.0 <= self.non_fifo_share <= 1.0):
            raise ValueError(
                f"non_fifo_share must be finite and in [0, 1], got {self.non_fifo_share!r}"
            )
        if self.parity_mode and self.non_fifo_share != 0.0:
            raise ValueError("parity_mode=True requires non_fifo_share == 0.0")


class V2Policy(Protocol):
    """Decision rule executed by :func:`run_tape` on one store tape.

    Policies may optionally expose ``last_decision_meta`` (a mapping holding
    per-item arrays ``raw_order``, ``used_fallback``, ``forecast_mu``,
    ``forecast_q``, ``expected_outdating``). The simulator reads it strictly
    after ``decide`` returns for audit logging only.
    """

    def start(self, n_items: int) -> None:
        """Reset all internal state for a new store run with ``n_items`` items."""
        ...

    def decide(self, obs: V2Observation) -> I64:
        """Return integer non-negative order quantities of shape ``(n_items,)``."""
        ...


@dataclasses.dataclass(frozen=True)
class DecisionRecord:
    """Audit record for one item at one supplier cut-off decision hour."""

    hour: int
    item_index: int
    on_hand: int
    on_order: int
    oldest_hours_to_expiry: int
    raw_order: int
    projected_order: int
    used_fallback: bool
    forecast_mu: float | None
    forecast_q: float | None
    expected_outdating: float | None


@dataclasses.dataclass(frozen=True)
class V2Outcome:
    """Measured totals and conservation fields from :func:`run_tape`.

    The first twelve array fields match ``synapse_kernel.release.engine.Outcome``
    (per item, shape ``(I,)``, dtype ``int64``). ``selling_hours`` counts
    measured hours where ``wanted > 0``; ``in_stock_selling_hours`` counts
    measured hours where ``wanted > 0`` and start-of-hour on-hand stock ``> 0``
    (availability measured prior to step 4 sales in that hour).
    """

    demanded: I64
    sold: I64
    lost: I64
    wasted: I64
    holding2: I64
    received: I64
    end_on_hand: I64
    end_on_order: I64
    received_all: I64
    wasted_all: I64
    sold_all: I64
    initial: I64
    in_stock_selling_hours: I64
    selling_hours: I64
    decisions: tuple[DecisionRecord, ...]
    conserved: bool


def initial_stock_from_means(
    suppliers: Sequence[SupplierSpec],
    item_supplier: I64,
    week_means_168: F64,
) -> I64:
    """Per-item ceiling of mean demand over lead time plus review period.

    Matches ``synapse_kernel.release.engine.initial_stock`` starting at hour 0
    (Monday 00:00) with nothing on order.
    """
    week = np.asarray(week_means_168, dtype=np.float64)
    sup = np.asarray(item_supplier, dtype=np.int64)
    if week.ndim != 2 or week.shape[0] != HOURS_PER_WEEK:
        raise ValueError(f"week_means_168 must have shape ({HOURS_PER_WEEK}, I), got {week.shape}")
    n_items = week.shape[1]
    if sup.shape != (n_items,):
        raise ValueError(f"item_supplier must have shape ({n_items},), got {sup.shape}")
    out = np.empty(n_items, dtype=np.int64)
    for i in range(n_items):
        sup_idx = int(sup[i])
        if not 0 <= sup_idx < len(suppliers):
            raise ValueError(f"item {i} supplier index {sup_idx} out of range")
        spec = suppliers[sup_idx]
        hours = spec.lead_time_hours + spec.review_hours
        total = math.fsum(float(week[h % HOURS_PER_WEEK, i]) for h in range(hours))
        out[i] = math.ceil(total)
    return out


def build_tape_from_release_scenario(world: ReleaseWorld, scenario: Scenario) -> ScenarioTape:
    """Bridge one ``ReleaseWorld`` ``Scenario`` into a single-store ``ScenarioTape``.

    Uses ``synapse_kernel.release.scenario.arrival_hour`` so delay (S2) and
    outage (S3) arrival shocks are reproduced exactly via ``arrival_override``.
    """
    horizon = world.horizon_hours
    n_items = len(world.items)
    n_days = math.ceil(horizon / HOURS_PER_DAY)
    suppliers = tuple(
        SupplierSpec(
            name=s.name,
            delivery_hours=s.delivery_hours,
            lead_time_hours=s.lead_time_hours,
        )
        for s in world.suppliers
    )
    supplier_index = {s.name: j for j, s in enumerate(world.suppliers)}
    item_supplier = np.array(
        [supplier_index[item.supplier] for item in world.items], dtype=np.int64
    )

    overrides: dict[tuple[int, int], int] = {}
    for j, spec in enumerate(suppliers):
        cutoff_set = set(spec.cutoff_hours)
        for hour in range(horizon):
            if hour % HOURS_PER_DAY in cutoff_set:
                nominal = hour + spec.lead_time_hours
                due = arrival_hour(world, scenario.shock, j, hour)
                if due != nominal:
                    overrides[(j, hour)] = due

    return ScenarioTape(
        name=f"{world.name}:{scenario.cell}:seed{scenario.seed}",
        demand=np.asarray(scenario.demand, dtype=np.int64),
        shelf_life_hours=np.asarray(scenario.shelf_life, dtype=np.int64),
        suppliers=suppliers,
        item_supplier=item_supplier,
        case_pack=np.ones(n_items, dtype=np.int64),
        item_names=tuple(item.name for item in world.items),
        store_ids=np.zeros(n_items, dtype=np.int64),
        prices=np.array([item.price for item in world.items], dtype=np.float64),
        arrival_override=overrides or None,
        data_quality_ok=np.ones((horizon, n_items), dtype=np.bool_),
        day_of_week_start=0,
        known_dow=np.arange(n_days, dtype=np.int64) % 7,
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode=f"release_{scenario.cell}",
        covariate_mode="history_only",
    )


def _batch_slots_from_tape(suppliers: Sequence[SupplierSpec], shelf_life: I64) -> int:
    """Maximum concurrent batches an item can hold over its shelf life, plus slack."""
    deliveries = max(len(s.delivery_hours) for s in suppliers)
    longest = int(shelf_life.max())
    return deliveries * (math.ceil(longest / HOURS_PER_DAY) + 1) + 4


def _validate_tape_and_initial(
    tape: ScenarioTape,
    measured_start_hour: int,
    initial_on_hand: I64,
) -> tuple[int, int]:
    if tape.demand.ndim != 2:
        raise ValueError(f"tape.demand must be 2-D (H, I), got shape {tape.demand.shape}")
    horizon, n_items = tape.demand.shape
    if horizon <= 0 or n_items <= 0:
        raise ValueError(f"tape.demand must be non-empty, got shape {tape.demand.shape}")
    if not tape.suppliers:
        raise ValueError("tape.suppliers must be non-empty")
    if not (0 <= measured_start_hour < horizon):
        raise ValueError(
            f"measured_start_hour={measured_start_hour} must satisfy 0 <= h < {horizon}"
        )
    if tape.shelf_life_hours.shape != (n_items,) or bool((tape.shelf_life_hours < 1).any()):
        raise ValueError("tape.shelf_life_hours must have shape (I,) with values >= 1")
    if tape.item_supplier.shape != (n_items,):
        raise ValueError(f"tape.item_supplier must have shape ({n_items},)")
    if bool(((tape.item_supplier < 0) | (tape.item_supplier >= len(tape.suppliers))).any()):
        raise ValueError("tape.item_supplier contains an out-of-range supplier index")
    if tape.case_pack.shape != (n_items,) or bool((tape.case_pack < 1).any()):
        raise ValueError("tape.case_pack must have shape (I,) with values >= 1")
    if tape.data_quality_ok.shape != (horizon, n_items):
        raise ValueError(f"tape.data_quality_ok must have shape ({horizon}, {n_items})")
    if bool((tape.demand < 0).any()):
        raise ValueError("tape.demand must be non-negative")
    init = np.asarray(initial_on_hand)
    if init.shape != (n_items,):
        raise ValueError(f"initial_on_hand must have shape ({n_items},), got {init.shape}")
    if not np.issubdtype(init.dtype, np.integer):
        raise ValueError("initial_on_hand must be an integer array")
    if bool((init < 0).any()):
        raise ValueError("initial_on_hand must be non-negative")
    return horizon, n_items


def _check_orders(
    orders: npt.NDArray[Any],
    deciding: BoolArr,
    n_items: int,
    case_pack: I64,
    *,
    enforce_case_pack: bool,
) -> None:
    if orders.shape != (n_items,):
        raise ValueError(f"orders have shape {orders.shape}, not ({n_items},)")
    if not np.issubdtype(orders.dtype, np.integer):
        raise ValueError("orders must be whole units (integer array)")
    if bool((orders < 0).any()):
        raise ValueError("an order is negative")
    if bool((orders[~deciding] != 0).any()):
        raise ValueError("an order for an item whose supplier is not taking orders now")
    if enforce_case_pack and bool((orders[deciding] % case_pack[deciding] != 0).any()):
        raise ValueError("an order is not an exact multiple of case_pack")


def _build_relative_covariates(tape: ScenarioTape, hour: int, n_items: int) -> dict[str, F64]:
    """Build strictly relative covariate slices for day offsets k = 0, 1, 2.

    Always emits the same keys for every offset (padding past the end of the
    tape with zeros for optional arrays and modulo-7 for weekday) so key
    presence never leaks the remaining horizon.
    """
    base_day = hour // HOURS_PER_DAY
    n_dow = tape.known_dow.shape[0]
    cov: dict[str, F64] = {}
    for k in _COVARIATE_OFFSETS:
        d = base_day + k
        dow_val = float(tape.known_dow[d]) if d < n_dow else float((tape.day_of_week_start + d) % 7)
        cov[f"dow_p{k}"] = np.full(n_items, dow_val, dtype=np.float64)
        for prefix, table in (
            ("holiday", tape.known_holiday),
            ("discount", tape.known_discount),
            ("activity", tape.known_activity),
        ):
            if table is None:
                continue
            if d < table.shape[0]:
                cov[f"{prefix}_p{k}"] = np.asarray(table[d], dtype=np.float64)
            else:
                cov[f"{prefix}_p{k}"] = np.zeros(n_items, dtype=np.float64)
    return cov


def _opt_float(arr: npt.NDArray[Any] | Sequence[Any] | None, idx: int) -> float | None:
    if arr is None:
        return None
    val = float(arr[idx])
    return val if math.isfinite(val) else None


def _record_decision_rows(
    records: list[DecisionRecord],
    policy: V2Policy,
    *,
    hour: int,
    deciding: BoolArr,
    orders: I64,
    qty_live: I64,
    expiry_live: I64,
    open_qty: I64,
    n_items: int,
) -> None:
    meta_obj = getattr(policy, "last_decision_meta", None)
    meta: Mapping[str, Any] = meta_obj if isinstance(meta_obj, Mapping) else {}
    raw_arr = meta.get("raw_order")
    fb_arr = meta.get("used_fallback")
    mu_arr = meta.get("forecast_mu")
    q_arr = meta.get("forecast_q")
    out_arr = meta.get("expected_outdating")

    for name, val in (
        ("raw_order", raw_arr),
        ("used_fallback", fb_arr),
        ("forecast_mu", mu_arr),
        ("forecast_q", q_arr),
        ("expected_outdating", out_arr),
    ):
        if val is not None and len(val) != n_items:
            raise ValueError(
                f"last_decision_meta[{name!r}] has length {len(val)}, expected {n_items}"
            )

    on_hand_tot = qty_live.sum(axis=-1)
    on_order_tot = open_qty.sum(axis=-1)
    hours_left = np.where(qty_live > 0, expiry_live - hour, _NO_EXPIRY)
    oldest_exp = hours_left.min(axis=-1)

    for i in np.nonzero(deciding)[0]:
        idx = int(i)
        proj = int(orders[idx])
        raw = int(raw_arr[idx]) if raw_arr is not None else proj
        used_fb = bool(fb_arr[idx]) if fb_arr is not None else False
        old_h = int(oldest_exp[idx]) if int(on_hand_tot[idx]) > 0 else -1
        records.append(
            DecisionRecord(
                hour=hour,
                item_index=idx,
                on_hand=int(on_hand_tot[idx]),
                on_order=int(on_order_tot[idx]),
                oldest_hours_to_expiry=old_h,
                raw_order=raw,
                projected_order=proj,
                used_fallback=used_fb,
                forecast_mu=_opt_float(mu_arr, idx),
                forecast_q=_opt_float(q_arr, idx),
                expected_outdating=_opt_float(out_arr, idx),
            )
        )


def _apply_sales(live: I64, sold: I64, non_fifo_share: float) -> I64:
    """Deduct ``sold`` from ``live`` batches using FIFO or LIFO/FIFO split."""
    if non_fifo_share == 0.0:
        before = np.cumsum(live, axis=-1) - live
        take: I64 = np.clip(sold[:, None] - before, 0, live)
        fifo_out: I64 = live - take
        return fifo_out
    lifo_target = np.clip(
        np.floor(sold.astype(np.float64) * non_fifo_share + 0.5).astype(np.int64),
        0,
        sold,
    )
    rev_live = live[:, ::-1]
    rev_before = np.cumsum(rev_live, axis=-1) - rev_live
    take_lifo = np.clip(lifo_target[:, None] - rev_before, 0, rev_live)[:, ::-1]
    rem_live = live - take_lifo
    rem_sold = sold - take_lifo.sum(axis=-1)
    before = np.cumsum(rem_live, axis=-1) - rem_live
    take_fifo = np.clip(rem_sold[:, None] - before, 0, rem_live)
    split_out: I64 = rem_live - take_fifo
    return split_out


def _resolve_due_hour(
    suppliers: Sequence[SupplierSpec],
    arrival_override: Mapping[tuple[int, int], int] | None,
    supplier_idx: int,
    hour: int,
) -> int:
    if arrival_override is not None and (supplier_idx, hour) in arrival_override:
        return int(arrival_override[(supplier_idx, hour)])
    return hour + suppliers[supplier_idx].lead_time_hours


def run_tape(
    tape: ScenarioTape,
    policy: V2Policy,
    *,
    measured_start_hour: int,
    initial_on_hand: I64,
    config: V2Config | None = None,
) -> V2Outcome:
    """Simulate ``policy`` hour-by-hour on ``tape`` and return exact integer totals.

    Raises:
        ValueError: Invalid tape/initial dimensions, invalid orders (negative,
            non-integer, wrong shape, non-deciding item, or non-pack-multiple
            when ``enforce_case_pack=True``), malformed ``last_decision_meta``,
            or batch / open-order slot overflow.
    """
    cfg = config if config is not None else V2Config()
    horizon, n_items = _validate_tape_and_initial(tape, measured_start_hour, initial_on_hand)
    demand = np.asarray(tape.demand, dtype=np.int64)
    shelf = np.asarray(tape.shelf_life_hours, dtype=np.int64)
    item_supplier = np.asarray(tape.item_supplier, dtype=np.int64)
    case_pack = np.asarray(tape.case_pack, dtype=np.int64)
    dq_ok = np.asarray(tape.data_quality_ok, dtype=np.bool_)
    init = np.array(initial_on_hand, dtype=np.int64, copy=True)

    slots = _batch_slots_from_tape(tape.suppliers, shelf)
    qty = np.zeros((n_items, slots), dtype=np.int64)
    expiry = np.full((n_items, slots), _NO_EXPIRY, dtype=np.int64)
    batches = (init > 0).astype(np.int64)
    qty[:, 0] = init
    expiry[:, 0] = np.where(init > 0, shelf, _NO_EXPIRY)

    arrivals = np.zeros((n_items, horizon), dtype=np.int64)
    open_qty = np.zeros((n_items, OPEN_ORDER_SLOTS), dtype=np.int64)
    open_placed = np.full((n_items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)
    open_due = np.full((n_items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)
    landed_lead = np.full((n_items, OPEN_ORDER_SLOTS), -1, dtype=np.int64)

    sales_log = np.zeros((horizon, n_items), dtype=np.int64)
    receipts_log = np.zeros((horizon, n_items), dtype=np.int64)
    totals: dict[str, I64] = {
        name: np.zeros(n_items, dtype=np.int64)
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
            "in_stock_selling_hours",
            "selling_hours",
        )
    }
    cutoffs = {j: set(spec.cutoff_hours) for j, spec in enumerate(tape.suppliers)}
    records: list[DecisionRecord] = []

    policy.start(n_items)
    sales_from = 0
    receipts_from = 0
    active = int(batches.max())
    non_fifo = 0.0 if cfg.parity_mode else cfg.non_fifo_share

    for hour in range(horizon):
        measured = hour >= measured_start_hour
        # 1. Expiry (receipt order == non-decreasing expiry order per item).
        while active > 0:
            front = expiry[:, 0] <= hour
            if not front.any():
                break
            waste = np.where(front, qty[:, 0], 0)
            totals["wasted_all"] += waste
            if measured:
                totals["wasted"] += waste
            expiring = front[:, None]
            live_q = qty[:, :active]
            live_x = expiry[:, :active]
            shifted_q = np.concatenate([live_q[:, 1:], np.zeros_like(live_q[:, :1])], axis=-1)
            shifted_x = np.concatenate(
                [live_x[:, 1:], np.full_like(live_x[:, :1], _NO_EXPIRY)], axis=-1
            )
            qty[:, :active] = np.where(expiring, shifted_q, live_q)
            expiry[:, :active] = np.where(expiring, shifted_x, live_x)
            batches = batches - front
            active = int(batches.max())

        # 2. Receipts: one new batch per item receiving units this hour.
        landing = arrivals[:, hour]
        if landing.any():
            items_in = np.nonzero(landing)[0]
            pos = batches[items_in]
            if int(pos.max()) >= slots:
                raise ValueError("an item holds more batches than its slots allow")
            qty[items_in, pos] = landing[items_in]
            expiry[items_in, pos] = hour + shelf[items_in]
            batches[items_in] += 1
            active = int(batches.max())
            receipts_log[hour, :] = landing
            totals["received_all"] += landing
            if measured:
                totals["received"] += landing
            due_now = open_due == hour
            landed_lead = np.where(due_now, hour - open_placed, landed_lead)
            open_qty = np.where(due_now, 0, open_qty)
            open_placed = np.where(due_now, -1, open_placed)
            open_due = np.where(due_now, -1, open_due)

        # 3. Decision at any supplier's cut-off hour.
        deciding_suppliers = [j for j, hrs in cutoffs.items() if hour % HOURS_PER_DAY in hrs]
        if deciding_suppliers:
            deciding = np.isin(item_supplier, deciding_suppliers)
            width = max(active, 1)
            qty_live = qty[:, :width]
            expiry_live = expiry[:, :width]
            cov = None if cfg.parity_mode else _build_relative_covariates(tape, hour, n_items)
            obs = V2Observation(
                hour_of_day=hour % HOURS_PER_DAY,
                day_of_week=(tape.day_of_week_start + hour // HOURS_PER_DAY) % 7,
                deciding=deciding,
                sales=sales_log[sales_from:hour, :],
                receipts=receipts_log[receipts_from : hour + 1, :],
                on_hand=qty_live,
                hours_to_expiry=np.where(qty_live > 0, expiry_live - hour, -1),
                open_qty=open_qty,
                open_age_hours=np.where(open_placed >= 0, hour - open_placed, -1),
                landed_lead_hours=landed_lead,
                case_pack=case_pack,
                data_quality_ok=dq_ok[hour, :],
                covariates=cov,
            )
            orders_raw = np.asarray(policy.decide(obs))
            _check_orders(
                orders_raw,
                deciding,
                n_items,
                case_pack,
                enforce_case_pack=cfg.enforce_case_pack,
            )
            orders: I64 = orders_raw.astype(np.int64, copy=False)
            if cfg.record_decisions:
                _record_decision_rows(
                    records,
                    policy,
                    hour=hour,
                    deciding=deciding,
                    orders=orders,
                    qty_live=qty_live,
                    expiry_live=expiry_live,
                    open_qty=open_qty,
                    n_items=n_items,
                )
            landed_lead = np.full_like(landed_lead, -1)
            sales_from, receipts_from = hour, hour + 1
            for j in deciding_suppliers:
                cols = np.nonzero(item_supplier == j)[0]
                placed = orders[cols]
                if not placed.any():
                    continue
                due = _resolve_due_hour(tape.suppliers, tape.arrival_override, j, hour)
                free = np.argmax(open_qty[cols, :] == 0, axis=-1)
                full = open_qty[cols, free] != 0
                if bool((full & (placed > 0)).any()):
                    raise ValueError("an item exceeds its open-order slots")
                put = placed > 0
                c, f = cols[put], free[put]
                open_qty[c, f] = placed[put]
                open_placed[c, f] = hour
                open_due[c, f] = due
                if due < horizon:
                    arrivals[cols, due] += placed

        # 4. Sales (FIFO or deterministic LIFO/FIFO split).
        wanted = demand[hour, :]
        live = qty[:, :active]
        on_hand_start = live.sum(axis=-1)
        sold = np.minimum(wanted, on_hand_start)
        if active > 0:
            qty[:, :active] = _apply_sales(live, sold, non_fifo)
        on_hand_end = on_hand_start - sold
        sales_log[hour, :] = sold
        totals["sold_all"] += sold

        # 5. Holding trapezoid (doubled to remain integer).
        if measured:
            totals["demanded"] += wanted
            totals["sold"] += sold
            totals["lost"] += wanted - sold
            totals["holding2"] += on_hand_start + on_hand_end
            sell_mask = wanted > 0
            totals["selling_hours"] += sell_mask.astype(np.int64)
            totals["in_stock_selling_hours"] += (sell_mask & (on_hand_start > 0)).astype(np.int64)

    end_on_hand: I64 = qty.sum(axis=-1)
    end_on_order: I64 = open_qty.sum(axis=-1)
    mass_ok = bool(
        np.array_equal(
            init + totals["received_all"],
            totals["sold_all"] + totals["wasted_all"] + end_on_hand,
        )
    )
    demand_ok = bool(np.array_equal(totals["sold"] + totals["lost"], totals["demanded"]))
    return V2Outcome(
        demanded=totals["demanded"],
        sold=totals["sold"],
        lost=totals["lost"],
        wasted=totals["wasted"],
        holding2=totals["holding2"],
        received=totals["received"],
        end_on_hand=end_on_hand,
        end_on_order=end_on_order,
        received_all=totals["received_all"],
        wasted_all=totals["wasted_all"],
        sold_all=totals["sold_all"],
        initial=init,
        in_stock_selling_hours=totals["in_stock_selling_hours"],
        selling_hours=totals["selling_hours"],
        decisions=tuple(records),
        conserved=mass_ok and demand_ok,
    )
