"""Immutable scenario tapes separating exogenous demand realizations from policy covariates.

``ScenarioTape`` copies every array on construction and marks it read-only. ``covariate_mode``
strictly controls which future-facing calendar/promo flags are populated on the tape so
``history_only`` policies can never accidentally read holiday, discount, or activity arrays.
"""

from __future__ import annotations

import dataclasses
import hashlib
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np
import numpy.typing as npt

from synapse_replenishment.manifest import (
    HOURS_PER_DAY,
    CohortData,
    StoreAssumptions,
    SupplierSpec,
)

if TYPE_CHECKING:
    from synapse_replenishment.censoring import RecoveredDemand

CovariateMode = Literal["history_only", "calendar_only", "promo_known_hypothetical"]
COVARIATE_MODES: Final[tuple[CovariateMode, ...]] = (
    "history_only",
    "calendar_only",
    "promo_known_hypothetical",
)
FORBIDDEN_COVARIATES: Final[frozenset[str]] = frozenset(
    {"precpt", "avg_temperature", "avg_humidity", "avg_wind_level"}
)


def _freeze_array(array: np.ndarray[Any, Any], dtype: Any) -> np.ndarray[Any, Any]:
    frozen = np.ascontiguousarray(array, dtype=dtype).copy()
    frozen.setflags(write=False)
    return frozen


def _require_whole_int(value: object, name: str, low: int, high: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise ValueError(f"{name} = {value!r} must be an integer >= {low}")
    if high is not None and value > high:
        raise ValueError(f"{name} = {value!r} must be an integer <= {high}")
    return value


@dataclasses.dataclass(frozen=True)
class ScenarioTape:
    """Immutable hourly replay tape for a multi-item, multi-store cohort window."""

    name: str
    demand: npt.NDArray[np.int64]
    shelf_life_hours: npt.NDArray[np.int64]
    suppliers: tuple[SupplierSpec, ...]
    item_supplier: npt.NDArray[np.int64]
    case_pack: npt.NDArray[np.int64]
    item_names: tuple[str, ...]
    store_ids: npt.NDArray[np.int64]
    prices: npt.NDArray[np.float64]
    arrival_override: dict[tuple[int, int], int] | None
    data_quality_ok: npt.NDArray[np.bool_]
    day_of_week_start: int
    known_dow: npt.NDArray[np.int64]
    known_holiday: npt.NDArray[np.int64] | None
    known_discount: npt.NDArray[np.float64] | None
    known_activity: npt.NDArray[np.int64] | None
    censoring_mode: str
    covariate_mode: CovariateMode

    def __post_init__(self) -> None:
        if self.covariate_mode not in COVARIATE_MODES:
            raise ValueError(f"covariate_mode {self.covariate_mode!r} not in {COVARIATE_MODES}")
        demand = _freeze_array(self.demand, np.int64)
        if demand.ndim != 2:
            raise ValueError(f"demand must be 2D (H, I), got {demand.shape}")
        n_hours, n_items = demand.shape
        if n_hours <= 0 or n_hours % HOURS_PER_DAY != 0 or n_items <= 0:
            raise ValueError(f"demand shape must be (D*24, I) with D>=1, I>=1; got {demand.shape}")
        if np.any(demand < 0):
            raise ValueError("demand must be non-negative")
        n_days = n_hours // HOURS_PER_DAY

        suppliers = tuple(self.suppliers)
        if not suppliers:
            raise ValueError("suppliers must be non-empty")
        shelf_life = _freeze_array(self.shelf_life_hours, np.int64)
        item_supplier = _freeze_array(self.item_supplier, np.int64)
        case_pack = _freeze_array(self.case_pack, np.int64)
        store_ids = _freeze_array(self.store_ids, np.int64)
        prices = _freeze_array(self.prices, np.float64)
        dq = _freeze_array(self.data_quality_ok, np.bool_)
        known_dow = _freeze_array(self.known_dow, np.int64)
        item_names = tuple(str(n) for n in self.item_names)

        for label, arr in (
            ("shelf_life_hours", shelf_life),
            ("item_supplier", item_supplier),
            ("case_pack", case_pack),
            ("store_ids", store_ids),
            ("prices", prices),
        ):
            if arr.shape != (n_items,):
                raise ValueError(f"{label} shape {arr.shape} != {(n_items,)}")
        if len(item_names) != n_items:
            raise ValueError(f"item_names length {len(item_names)} != {n_items}")
        if np.any(shelf_life < 1):
            raise ValueError("shelf_life_hours must be >= 1")
        if np.any((item_supplier < 0) | (item_supplier >= len(suppliers))):
            raise ValueError("item_supplier indices out of range")
        if np.any(case_pack < 1):
            raise ValueError("case_pack must be >= 1")
        if not np.all(np.isfinite(prices)) or np.any(prices <= 0.0):
            raise ValueError("prices must be finite and > 0")
        if dq.shape != (n_hours, n_items):
            raise ValueError(f"data_quality_ok shape {dq.shape} != {(n_hours, n_items)}")
        _require_whole_int(self.day_of_week_start, "day_of_week_start", 0, 6)
        if known_dow.shape != (n_days,) or np.any((known_dow < 0) | (known_dow > 6)):
            raise ValueError(f"known_dow must have shape ({n_days},) with values in [0, 6]")

        known_holiday = (
            _freeze_array(self.known_holiday, np.int64) if self.known_holiday is not None else None
        )
        known_discount = (
            _freeze_array(self.known_discount, np.float64)
            if self.known_discount is not None
            else None
        )
        known_activity = (
            _freeze_array(self.known_activity, np.int64)
            if self.known_activity is not None
            else None
        )
        for label, mat in (
            ("known_holiday", known_holiday),
            ("known_discount", known_discount),
            ("known_activity", known_activity),
        ):
            if mat is not None and mat.shape != (n_days, n_items):
                raise ValueError(f"{label} shape {mat.shape} != {(n_days, n_items)}")

        if self.covariate_mode == "history_only" and any(
            x is not None for x in (known_holiday, known_discount, known_activity)
        ):
            raise ValueError("history_only tape must not carry holiday, discount, or activity")
        if self.covariate_mode == "calendar_only" and any(
            x is not None for x in (known_discount, known_activity)
        ):
            raise ValueError("calendar_only tape must not carry discount or activity")

        override_copy = (
            {(int(sup), int(hr)): int(arr) for (sup, hr), arr in self.arrival_override.items()}
            if self.arrival_override is not None
            else None
        )

        object.__setattr__(self, "demand", demand)
        object.__setattr__(self, "shelf_life_hours", shelf_life)
        object.__setattr__(self, "suppliers", suppliers)
        object.__setattr__(self, "item_supplier", item_supplier)
        object.__setattr__(self, "case_pack", case_pack)
        object.__setattr__(self, "item_names", item_names)
        object.__setattr__(self, "store_ids", store_ids)
        object.__setattr__(self, "prices", prices)
        object.__setattr__(self, "arrival_override", override_copy)
        object.__setattr__(self, "data_quality_ok", dq)
        object.__setattr__(self, "known_dow", known_dow)
        object.__setattr__(self, "known_holiday", known_holiday)
        object.__setattr__(self, "known_discount", known_discount)
        object.__setattr__(self, "known_activity", known_activity)

    def demand_digest(self) -> str:
        """Return SHA-256 hex digest of contiguous int64 demand bytes."""
        raw = np.ascontiguousarray(self.demand, dtype=np.int64).tobytes()
        return hashlib.sha256(raw).hexdigest()


def _assign_suppliers_and_shelf_lives(
    cohort: CohortData,
    assumptions: StoreAssumptions,
    seed: int,
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.int64]]:
    """Assign suppliers and shelf lives deterministically using train-only volume.

    Independent of ``start_day``, ``end_day``, censoring mode, and val/eval demand so every arm
    and censoring sensitivity run evaluates identical item-supplier and shelf-life assignments.
    """
    _ = seed  # Assignment is strictly deterministic from train-only category volume.
    val_start = cohort.splits.val_start
    train_vol_by_series = cohort.hours_sale_units[:, :val_start, :].sum(axis=(1, 2))
    unique_cats = sorted(int(c) for c in np.unique(cohort.category_ids))
    cat_volume = {
        c: float(train_vol_by_series[cohort.category_ids == c].sum()) for c in unique_cats
    }

    suppliers = assumptions.suppliers
    load_by_sup = [0.0 for _ in suppliers]
    cat_to_sup: dict[int, int] = {}
    for c in sorted(unique_cats, key=lambda cat: (-cat_volume[cat], cat)):
        target = min(range(len(suppliers)), key=lambda idx: (load_by_sup[idx], suppliers[idx].name))
        cat_to_sup[c] = target
        load_by_sup[target] += cat_volume[c]

    item_supplier = np.array([cat_to_sup[int(c)] for c in cohort.category_ids], dtype=np.int64)

    grid = assumptions.shelf_life_hours_grid
    n_grid = len(grid)
    shelf_life = np.empty(cohort.n_series, dtype=np.int64)
    cat_rank = {c: r for r, c in enumerate(unique_cats)}
    within_counts: dict[int, int] = dict.fromkeys(unique_cats, 0)
    for i in range(cohort.n_series):
        c = int(cohort.category_ids[i])
        k = within_counts[c]
        within_counts[c] = k + 1
        shelf_life[i] = int(grid[(k * 7 + cat_rank[c]) % n_grid])
    return item_supplier, shelf_life


def build_store_tape(
    cohort: CohortData,
    recovered: RecoveredDemand,
    assumptions: StoreAssumptions,
    *,
    start_day: int,
    end_day: int,
    covariate_mode: CovariateMode,
    seed: int,
    name: str = "eval",
) -> ScenarioTape:
    """Slice a cohort window ``[start_day, end_day)`` into an immutable ``ScenarioTape``."""
    _require_whole_int(start_day, "start_day", 0, cohort.splits.total_days - 1)
    _require_whole_int(end_day, "end_day", start_day + 1, cohort.splits.total_days)
    if covariate_mode not in COVARIATE_MODES:
        raise ValueError(f"covariate_mode {covariate_mode!r} not in {COVARIATE_MODES}")
    if recovered.hourly_units.shape != cohort.hours_sale_units.shape:
        raise ValueError(
            f"recovered shape {recovered.hourly_units.shape} != {cohort.hours_sale_units.shape}"
        )

    n_days = end_day - start_day
    n_hours = n_days * HOURS_PER_DAY
    n_items = cohort.n_series

    # (S, D, 24) -> (D, 24, S) -> (D*24, S)
    demand = (
        recovered.hourly_units[:, start_day:end_day, :]
        .transpose(1, 2, 0)
        .reshape(n_hours, n_items)
        .astype(np.int64)
    )
    item_supplier, shelf_life = _assign_suppliers_and_shelf_lives(cohort, assumptions, seed)
    case_pack = np.full(n_items, assumptions.case_pack, dtype=np.int64)
    prices = np.full(n_items, assumptions.price, dtype=np.float64)
    item_names = tuple(
        f"s{int(s)}-p{int(p)}" for s, p in zip(cohort.store_ids, cohort.product_ids, strict=True)
    )
    data_quality_ok = np.ones((n_hours, n_items), dtype=bool)
    known_dow = cohort.dow[start_day:end_day].astype(np.int64)

    known_holiday: npt.NDArray[np.int64] | None = None
    known_discount: npt.NDArray[np.float64] | None = None
    known_activity: npt.NDArray[np.int64] | None = None
    if covariate_mode in ("calendar_only", "promo_known_hypothetical"):
        known_holiday = cohort.holiday_flag[:, start_day:end_day].T.astype(np.int64)
    if covariate_mode == "promo_known_hypothetical":
        known_discount = cohort.discount[:, start_day:end_day].T.astype(np.float64)
        known_activity = cohort.activity_flag[:, start_day:end_day].T.astype(np.int64)

    return ScenarioTape(
        name=name,
        demand=demand,
        shelf_life_hours=shelf_life,
        suppliers=assumptions.suppliers,
        item_supplier=item_supplier,
        case_pack=case_pack,
        item_names=item_names,
        store_ids=cohort.store_ids,
        prices=prices,
        arrival_override=None,
        data_quality_ok=data_quality_ok,
        day_of_week_start=int(cohort.dow[start_day]),
        known_dow=known_dow,
        known_holiday=known_holiday,
        known_discount=known_discount,
        known_activity=known_activity,
        censoring_mode=recovered.mode,
        covariate_mode=covariate_mode,
    )


def corrupt_after(tape: ScenarioTape, cutoff_hour: int, seed: int = 999) -> ScenarioTape:
    """Return a copy of ``tape`` with ``demand[cutoff_hour:]`` and covariates at/after
    ``cutoff_hour // 24`` scrambled, for causal non-anticipation tests.
    """
    n_hours, n_items = tape.demand.shape
    _require_whole_int(cutoff_hour, "cutoff_hour", 0, n_hours)
    rng = np.random.default_rng(seed)

    demand = tape.demand.copy()
    if cutoff_hour < n_hours:
        high = max(20, int(demand.max()) + 10)
        noise = rng.integers(0, high, size=demand[cutoff_hour:].shape, dtype=np.int64)
        # Ensure corrupted values differ visibly even on zero entries.
        demand[cutoff_hour:] = np.where(noise == demand[cutoff_hour:], noise + 1, noise)

    cutoff_day = cutoff_hour // HOURS_PER_DAY
    n_days = n_hours // HOURS_PER_DAY

    known_holiday = tape.known_holiday.copy() if tape.known_holiday is not None else None
    known_discount = tape.known_discount.copy() if tape.known_discount is not None else None
    known_activity = tape.known_activity.copy() if tape.known_activity is not None else None

    if cutoff_day < n_days:
        if known_holiday is not None:
            known_holiday[cutoff_day:] = 1 - known_holiday[cutoff_day:]
        if known_discount is not None:
            known_discount[cutoff_day:] = rng.uniform(
                0.05, 0.85, size=known_discount[cutoff_day:].shape
            )
        if known_activity is not None:
            known_activity[cutoff_day:] = 1 - known_activity[cutoff_day:]

    return ScenarioTape(
        name=tape.name,
        demand=demand,
        shelf_life_hours=tape.shelf_life_hours,
        suppliers=tape.suppliers,
        item_supplier=tape.item_supplier,
        case_pack=tape.case_pack,
        item_names=tape.item_names,
        store_ids=tape.store_ids,
        prices=tape.prices,
        arrival_override=tape.arrival_override,
        data_quality_ok=tape.data_quality_ok,
        day_of_week_start=tape.day_of_week_start,
        known_dow=tape.known_dow,
        known_holiday=known_holiday,
        known_discount=known_discount,
        known_activity=known_activity,
        censoring_mode=tape.censoring_mode,
        covariate_mode=tape.covariate_mode,
    )
