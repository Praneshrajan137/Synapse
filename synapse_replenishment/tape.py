"""Immutable scenario tapes separating exogenous demand realizations from policy covariates.

``ScenarioTape`` copies every array on construction and marks it read-only. ``covariate_mode``
strictly controls which future-facing calendar/promo flags are populated on the tape so
``history_only`` policies can never accidentally read holiday, discount, or activity arrays.
"""

from __future__ import annotations

import dataclasses
import hashlib
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.integrity import canonical_sha256
from synapse_replenishment.manifest import (
    HOURS_PER_DAY,
    CohortData,
    StoreAssumptions,
    SupplierSpec,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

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


def _canonical_json_bytes(obj: Any) -> bytes:
    import json

    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return text.encode("utf-8").replace(b"\r\n", b"\n")


def _to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return {"path": value.as_posix(), "sha256": canonical_sha256(value)}
    if isinstance(value, np.ndarray):
        arr = np.ascontiguousarray(value)
        return {
            "dtype": str(arr.dtype),
            "shape": list(arr.shape),
            "sha256": hashlib.sha256(arr.tobytes()).hexdigest(),
        }
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            f.name: _to_jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)
        }
    if isinstance(value, (dict, MappingProxyType)):
        items = sorted(value.items(), key=lambda kv: str(kv[0]))
        return {str(k): _to_jsonable(v) for k, v in items}
    if isinstance(value, (list, tuple)):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    return str(value)


def _freeze_metadata(meta: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    if meta is None:
        return None
    out: dict[str, Any] = {}
    for k, v in meta.items():
        if isinstance(v, np.ndarray):
            out[str(k)] = _freeze_array(v, v.dtype)
        elif isinstance(v, list):
            out[str(k)] = tuple(v)
        elif isinstance(v, dict):
            out[str(k)] = MappingProxyType(dict(v))
        else:
            out[str(k)] = v
    return MappingProxyType(out)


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
    stockout_flags: npt.NDArray[np.bool_] | None = None
    censored_mask: npt.NDArray[np.bool_] | None = None
    use_by_metadata: Mapping[str, Any] | None = None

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

        stockout_flags = (
            _freeze_array(self.stockout_flags, np.bool_)
            if self.stockout_flags is not None
            else None
        )
        censored_mask = (
            _freeze_array(self.censored_mask, np.bool_)
            if self.censored_mask is not None
            else None
        )
        for label, bmat in (
            ("stockout_flags", stockout_flags),
            ("censored_mask", censored_mask),
        ):
            if bmat is not None and bmat.shape != (n_hours, n_items):
                raise ValueError(f"{label} shape {bmat.shape} != {(n_hours, n_items)}")
        use_by_meta = _freeze_metadata(self.use_by_metadata)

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
        object.__setattr__(self, "stockout_flags", stockout_flags)
        object.__setattr__(self, "censored_mask", censored_mask)
        object.__setattr__(self, "use_by_metadata", use_by_meta)

    def demand_digest(self) -> str:
        """Return SHA-256 hex digest of contiguous int64 demand bytes."""
        raw = np.ascontiguousarray(self.demand, dtype=np.int64).tobytes()
        return hashlib.sha256(raw).hexdigest()

    def replay_digest(
        self,
        *,
        initial_on_hand: npt.NDArray[np.int64] | None = None,
        config: Any | None = None,
        policy_sha: str | Path | None = None,
        rng_seed: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> str:
        """Return canonical LF-normalized SHA-256 digest of full replay inputs.

        Matches ``synapse_kernel.release.integrity.canonical_sha256`` normalization
        and calls it directly when ``policy_sha`` is a filesystem ``Path``.
        """
        resolved_policy_sha: str | None
        if isinstance(policy_sha, Path):
            resolved_policy_sha = canonical_sha256(policy_sha)
        else:
            resolved_policy_sha = None if policy_sha is None else str(policy_sha)

        override_items = (
            [
                [int(sup), int(hr), int(arr)]
                for (sup, hr), arr in sorted(self.arrival_override.items())
            ]
            if self.arrival_override is not None
            else None
        )
        payload: dict[str, Any] = {
            "name": self.name,
            "censoring_mode": self.censoring_mode,
            "covariate_mode": self.covariate_mode,
            "day_of_week_start": self.day_of_week_start,
            "item_names": list(self.item_names),
            "suppliers": _to_jsonable(self.suppliers),
            "demand_sha256": self.demand_digest(),
            "demand_shape": list(self.demand.shape),
            "shelf_life_hours": _to_jsonable(self.shelf_life_hours),
            "item_supplier": _to_jsonable(self.item_supplier),
            "case_pack": _to_jsonable(self.case_pack),
            "store_ids": _to_jsonable(self.store_ids),
            "prices": _to_jsonable(self.prices),
            "arrival_override": override_items,
            "data_quality_ok": _to_jsonable(self.data_quality_ok),
            "known_dow": _to_jsonable(self.known_dow),
            "known_holiday": _to_jsonable(self.known_holiday),
            "known_discount": _to_jsonable(self.known_discount),
            "known_activity": _to_jsonable(self.known_activity),
            "stockout_flags": _to_jsonable(self.stockout_flags),
            "censored_mask": _to_jsonable(self.censored_mask),
            "use_by_metadata": _to_jsonable(self.use_by_metadata),
            "initial_on_hand": _to_jsonable(initial_on_hand),
            "config": _to_jsonable(config),
            "policy_sha": resolved_policy_sha,
            "rng_seed": None if rng_seed is None else int(rng_seed),
            "extra": _to_jsonable(extra),
        }
        return hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()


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
    data_quality_ok: npt.NDArray[np.bool_] | None = None,
    prices: npt.NDArray[np.float64] | float | None = None,
    stockout_flags: npt.NDArray[np.bool_] | None = None,
    censored_mask: npt.NDArray[np.bool_] | None = None,
    use_by_metadata: Mapping[str, Any] | None = None,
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
    if prices is None:
        prices_arr = np.full(n_items, assumptions.price, dtype=np.float64)
    elif isinstance(prices, (int, float)):
        prices_arr = np.full(n_items, float(prices), dtype=np.float64)
    else:
        prices_arr = np.asarray(prices, dtype=np.float64)
    item_names = tuple(
        f"s{int(s)}-p{int(p)}" for s, p in zip(cohort.store_ids, cohort.product_ids, strict=True)
    )
    dq_arr = (
        np.ones((n_hours, n_items), dtype=bool)
        if data_quality_ok is None
        else np.asarray(data_quality_ok, dtype=bool)
    )
    raw_oos = (
        cohort.oos[:, start_day:end_day, :]
        .transpose(1, 2, 0)
        .reshape(n_hours, n_items)
        .astype(np.bool_)
        if stockout_flags is None
        else np.asarray(stockout_flags, dtype=np.bool_)
    )
    cens_arr = raw_oos if censored_mask is None else np.asarray(censored_mask, dtype=np.bool_)
    shelf_sha = hashlib.sha256(
        np.ascontiguousarray(shelf_life, dtype=np.int64).tobytes()
    ).hexdigest()
    use_by_meta: Mapping[str, Any] = (
        {
            "immutable_use_by": True,
            "shelf_life_hours_sha256": shelf_sha,
            "censoring_mode": recovered.mode,
        }
        if use_by_metadata is None
        else use_by_metadata
    )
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
        prices=prices_arr,
        arrival_override=None,
        data_quality_ok=dq_arr,
        day_of_week_start=int(cohort.dow[start_day]),
        known_dow=known_dow,
        known_holiday=known_holiday,
        known_discount=known_discount,
        known_activity=known_activity,
        censoring_mode=recovered.mode,
        covariate_mode=covariate_mode,
        stockout_flags=raw_oos,
        censored_mask=cens_arr,
        use_by_metadata=use_by_meta,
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

    stockout_flags = tape.stockout_flags.copy() if tape.stockout_flags is not None else None
    censored_mask = tape.censored_mask.copy() if tape.censored_mask is not None else None
    if cutoff_hour < n_hours:
        if stockout_flags is not None:
            stockout_flags[cutoff_hour:] = ~stockout_flags[cutoff_hour:]
        if censored_mask is not None:
            censored_mask[cutoff_hour:] = ~censored_mask[cutoff_hour:]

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
        stockout_flags=stockout_flags,
        censored_mask=censored_mask,
        use_by_metadata=tape.use_by_metadata,
    )
