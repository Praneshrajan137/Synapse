"""Replenishment policies and validation-only tuning for Synapse Replenishment v2.

Implements:
* :func:`project_to_case_pack` (non-negative integer multiples of ``case_pack``).
* :func:`protection_hours_table` (exact port of
  ``synapse_kernel.release.incumbent.protection_hours``).
* :func:`expected_outdating_from_cum` (exact port of Broekmeulen-van Donselaar 2009 FIFO batch
  outdating from ``synapse_kernel.release.incumbent.Incumbent.expected_outdating``).
* :class:`WasteAwareStaticPolicy` (exact port of I1/I2 static baseline).
* :class:`WasteAwareForecastPolicy` (B1 history-only, B2 promo-known hypothetical, O-Oracle).
* :class:`WasteAwareQuantilePolicy` (B1-Q with validation-selected quantile level).
* :func:`tune_factors_on_validation` and :func:`select_quantile_on_validation`.

Note on decision hour tracking for forecast-backed policies:
:class:`~synapse_replenishment.env.V2Observation` deliberately hides ``day_index`` and
``absolute_hour``. Forecast-backed policies therefore maintain an internal ``_elapsed_hours``
counter incremented strictly by ``obs.sales.shape[0]`` on each ``decide()`` call (matching
``sales_log[:, sales_from:hour, :]`` in ``synapse_kernel.release.engine``), starting from
``sim_start_offset``. This indexes only the pre-issued causal forecast prepared for that cutoff
and never reads ground-truth future demand.
"""

from __future__ import annotations

import dataclasses
import logging
import math
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import PRIMARY, Weights

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_replenishment.env import V2Observation, V2Policy
    from synapse_replenishment.forecast import ForecastBundle
    from synapse_replenishment.manifest import SupplierSpec
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "HOURS_PER_DAY",
    "HOURS_PER_WEEK",
    "PARTS",
    "WasteAwareForecastPolicy",
    "WasteAwareQuantilePolicy",
    "WasteAwareStaticPolicy",
    "expected_outdating_from_cum",
    "project_to_case_pack",
    "protection_hours_table",
    "select_quantile_on_validation",
    "tune_factors_on_validation",
]

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]

HOURS_PER_DAY: Final[int] = 24
HOURS_PER_WEEK: Final[int] = 168
PARTS: Final[int] = 6
DEFAULT_FACTOR_GRID: Final[tuple[float, ...]] = (
    0.5,
    0.75,
    1.0,
    1.125,
    1.25,
    1.375,
    1.5,
    1.625,
    1.75,
    1.875,
    2.0,
    2.25,
    2.5,
    2.75,
    3.0,
    3.5,
    4.0,
)


def project_to_case_pack(raw: I64, case_pack: I64, mode: str = "nearest") -> I64:
    """Project order quantities to non-negative integer multiples of ``case_pack``.

    Args:
        raw: Raw order quantities, shape ``(I,)``. Negative values clamp to 0 before rounding.
        case_pack: Positive integer pack sizes, shape ``(I,)``.
        mode: ``"nearest"`` (ties round up), ``"ceil"``, or ``"floor"``.
    """
    raw_arr = np.maximum(np.asarray(raw, dtype=np.int64), 0)
    cp = np.asarray(case_pack, dtype=np.int64)
    if raw_arr.shape != cp.shape:
        raise ValueError(f"raw shape {raw_arr.shape} != case_pack shape {cp.shape}")
    if bool((cp < 1).any()):
        raise ValueError("case_pack entries must be >= 1")
    if mode == "floor":
        out: I64 = (raw_arr // cp) * cp
        return out
    if mode == "ceil":
        out = ((raw_arr + cp - 1) // cp) * cp
        return out
    if mode == "nearest":
        quot = raw_arr // cp
        rem = raw_arr % cp
        out = np.where(2 * rem >= cp, (quot + 1) * cp, quot * cp).astype(np.int64)
        return out
    raise ValueError(f"unknown case-pack rounding mode {mode!r}; use nearest|ceil|floor")


def protection_hours_table(suppliers: Sequence[SupplierSpec], item_supplier: I64) -> I64:
    """Per item and hour of day: hours from order cutoff to the delivery after the one it rides.

    Exact port of ``synapse_kernel.release.incumbent.protection_hours``. Non-cutoff hours hold -1.
    """
    sup_idx = np.asarray(item_supplier, dtype=np.int64)
    n_items = int(sup_idx.shape[0])
    out = np.full((n_items, HOURS_PER_DAY), -1, dtype=np.int64)
    for i in range(n_items):
        idx = int(sup_idx[i])
        if idx < 0 or idx >= len(suppliers):
            raise ValueError(f"item {i} has invalid supplier index {idx}")
        spec = suppliers[idx]
        for cutoff in spec.cutoff_hours:
            arrives = cutoff + spec.lead_time_hours  # may pass midnight
            later = [h for h in spec.delivery_hours if h > arrives % HOURS_PER_DAY]
            gap = (later[0] if later else spec.delivery_hours[0] + HOURS_PER_DAY) - (
                arrives % HOURS_PER_DAY
            )
            out[i, cutoff] = spec.lead_time_hours + gap
    return out


def expected_outdating_from_cum(
    cum_hourly: F64,
    start_hour: int,
    on_hand: I64,
    hours_to_expiry: I64,
) -> F64:
    """Expected units outdating per item, depleting batches oldest first (BvD 2009).

    Exact port of ``synapse_kernel.release.incumbent.Incumbent.expected_outdating`` for a single
    store ``(I, slots)``. Horizon lookups past ``cum_hourly.shape[0] - 1`` clamp to the tail.
    """
    cum = np.asarray(cum_hourly, dtype=np.float64)
    qty = np.asarray(on_hand, dtype=np.float64)
    until = np.maximum(np.asarray(hours_to_expiry, dtype=np.int64), 0)
    if cum.ndim != 2 or cum.shape[1] != qty.shape[0]:
        raise ValueError(f"cum_hourly shape {cum.shape} incompatible with on_hand {qty.shape}")

    max_t = cum.shape[0] - 1
    start = min(max(int(start_hour), 0), max_t)
    n_items = qty.shape[0]
    items = np.arange(n_items)
    consumed = np.zeros(n_items, dtype=np.float64)
    outdating = np.zeros(n_items, dtype=np.float64)
    for b in range(qty.shape[1]):
        end_idx = np.minimum(start + until[:, b], max_t)
        demand = cum[end_idx, items] - cum[start, items]
        used = np.minimum(qty[:, b], np.maximum(0.0, demand - consumed))
        consumed = consumed + used
        outdating = outdating + (qty[:, b] - used)
    return outdating


def _normalize_factors(factors: F64, n_items: int) -> F64:
    arr = np.asarray(factors, dtype=np.float64)
    if arr.shape == (n_items,):
        arr = np.broadcast_to(arr[:, None], (n_items, PARTS)).copy()
    elif arr.shape == (n_items, PARTS):
        arr = arr.copy()
    else:
        raise ValueError(
            f"factors must have shape {(n_items,)} or {(n_items, PARTS)}, got {arr.shape}"
        )
    if bool((arr < 0.0).any()) or not bool(np.isfinite(arr).all()):
        raise ValueError("factors must be finite and >= 0")
    return arr


def _build_weekly_cumulative(mean_table_168: F64) -> F64:
    """Cumulative mean demand over four weeks from Monday 00:00 (exact Incumbent layout)."""
    weeks = np.concatenate([mean_table_168] * 4, axis=0)
    zeros = np.zeros((1, mean_table_168.shape[1]), dtype=np.float64)
    out: F64 = np.concatenate([zeros, np.cumsum(weeks, axis=0)], axis=0)
    return out


def _finalize_order(
    *,
    deciding: BoolArr,
    target_order_up_to: I64,
    position: I64,
    outdating: F64,
    waste_aware: bool,
    data_quality_ok: BoolArr,
    case_pack: I64,
    pack_mode: str,
    forecast_mu: F64,
    forecast_q: F64,
) -> tuple[I64, dict[str, npt.NDArray[Any]]]:
    if waste_aware:
        raw_float = np.ceil(target_order_up_to - position + outdating)
        raw_order = np.maximum(0, raw_float).astype(np.int64)
    else:
        raw_order = np.maximum(0, target_order_up_to - position).astype(np.int64)
    raw_order = np.where(deciding, raw_order, 0).astype(np.int64)

    used_fallback = deciding & (~data_quality_ok)
    if bool(used_fallback.any()):
        logger.warning(
            "Policy safe fallback triggered: data_quality_ok=False for %d deciding item(s)",
            int(used_fallback.sum()),
        )
    safe_raw = np.where(used_fallback, 0, raw_order).astype(np.int64)
    projected = np.where(
        deciding,
        project_to_case_pack(safe_raw, case_pack, mode=pack_mode),
        0,
    ).astype(np.int64)

    meta: dict[str, npt.NDArray[Any]] = {
        "raw_order": raw_order.copy(),
        "used_fallback": used_fallback.copy(),
        "forecast_mu": np.where(deciding, forecast_mu, 0.0).astype(np.float64),
        "forecast_q": np.where(deciding, forecast_q, 0.0).astype(np.float64),
        "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
    }
    return projected, meta


class WasteAwareStaticPolicy:
    """Exact single-store port of sealed Incumbent I1/I2 with case-pack and safe fallback."""

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        mean_table_168: F64,
        factors: F64,
        *,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
    ) -> None:
        mean_arr = np.asarray(mean_table_168, dtype=np.float64)
        if mean_arr.ndim != 2 or mean_arr.shape[0] != HOURS_PER_WEEK:
            raise ValueError(f"mean_table_168 must have shape (168, I), got {mean_arr.shape}")
        n_items = mean_arr.shape[1]
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        if sup_idx.shape != (n_items,):
            raise ValueError(f"item_supplier must have shape {(n_items,)}, got {sup_idx.shape}")
        self._n_items = n_items
        self._items = np.arange(n_items)
        self.mean_table_168 = mean_arr.copy()
        self.factors = _normalize_factors(factors, n_items)
        self.waste_aware = bool(waste_aware)
        self.pack_mode = pack_mode
        self.protection = protection_hours_table(suppliers, sup_idx)
        self.cumulative = _build_weekly_cumulative(self.mean_table_168)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self.last_decision_meta = None

    def decide(self, obs: V2Observation) -> I64:
        deciding = np.asarray(obs.deciding, dtype=bool)
        hours = np.where(deciding, self.protection[:, obs.hour_of_day], 0)
        if bool((hours[deciding] < 0).any()):
            raise ValueError("a deciding item has no protection interval at this hour")
        week_hour = obs.day_of_week * HOURS_PER_DAY + obs.hour_of_day
        mu: F64 = (
            self.cumulative[week_hour + hours, self._items]
            - self.cumulative[week_hour, self._items]
        )
        factor = self.factors[:, obs.hour_of_day // 4]
        target = np.where(deciding, np.ceil(factor * mu).astype(np.int64), 0)
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        outdating = (
            expected_outdating_from_cum(
                self.cumulative,
                week_hour,
                obs.on_hand,
                obs.hours_to_expiry,
            )
            if self.waste_aware
            else np.zeros(self._n_items, dtype=np.float64)
        )
        projected, meta = _finalize_order(
            deciding=deciding,
            target_order_up_to=target,
            position=position,
            outdating=outdating,
            waste_aware=self.waste_aware,
            data_quality_ok=np.asarray(obs.data_quality_ok, dtype=bool),
            case_pack=np.asarray(obs.case_pack, dtype=np.int64),
            pack_mode=self.pack_mode,
            forecast_mu=mu,
            forecast_q=factor * mu,
        )
        self.last_decision_meta = meta
        return projected


class WasteAwareForecastPolicy:
    """Waste-aware base-stock policy driven by causal hourly forecasts (B1, B2, O-Oracle).

    Decision-time indexing uses an internal ``_elapsed_hours`` counter incremented solely by
    ``obs.sales.shape[0]`` on each ``decide()`` call (starting at ``sim_start_offset``). This
    recovers the decision hour relative to the pre-issued causal forecast table without exposing
    ``day_index`` in :class:`~synapse_replenishment.env.V2Observation` or reading future sales.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64 | None = None,
        hourly_by_decision: Mapping[int, F64] | Callable[[int, V2Observation], F64] | None = None,
        factors: F64 | float = 1.0,
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
    ) -> None:
        if (hourly_forecast is None) == (hourly_by_decision is None):
            raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        self._n_items = n_items
        self._items = np.arange(n_items)
        self.protection = protection_hours_table(suppliers, sup_idx)
        self.waste_aware = bool(waste_aware)
        self.pack_mode = pack_mode
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self._hourly_by_decision = hourly_by_decision
        self._cum: F64 | None = None

        if isinstance(factors, (int, float)):
            factor_arr = np.full(n_items, float(factors), dtype=np.float64)
        else:
            factor_arr = np.asarray(factors, dtype=np.float64)
        self.factors = _normalize_factors(factor_arr, n_items)

        if hourly_forecast is not None:
            hf = np.asarray(hourly_forecast, dtype=np.float64)
            if hf.ndim != 2 or hf.shape[1] != n_items:
                raise ValueError(f"hourly_forecast must have shape (H, {n_items}), got {hf.shape}")
            if tail_mean_168 is not None:
                tail = np.asarray(tail_mean_168, dtype=np.float64)
                if tail.shape != (HOURS_PER_WEEK, n_items):
                    raise ValueError(
                        f"tail_mean_168 must have shape {(HOURS_PER_WEEK, n_items)}, "
                        f"got {tail.shape}"
                    )
                pad_len = 2 * HOURS_PER_WEEK
                start_wh = (day_of_week_start * HOURS_PER_DAY + hf.shape[0]) % HOURS_PER_WEEK
                idx = (start_wh + np.arange(pad_len)) % HOURS_PER_WEEK
                hf = np.concatenate([hf, tail[idx]], axis=0)
            zeros = np.zeros((1, n_items), dtype=np.float64)
            self._cum = np.concatenate([zeros, np.cumsum(hf, axis=0)], axis=0)

        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours = self._sim_start_offset
        self.last_decision_meta = None

    def _window_cum_and_start(self, obs: V2Observation) -> tuple[F64, int]:
        hour = self._elapsed_hours
        if self._cum is not None:
            return self._cum, hour
        assert self._hourly_by_decision is not None
        if callable(self._hourly_by_decision):
            local = np.asarray(self._hourly_by_decision(hour, obs), dtype=np.float64)
        else:
            if hour not in self._hourly_by_decision:
                raise KeyError(f"no pre-issued causal forecast for decision hour {hour}")
            local = np.asarray(self._hourly_by_decision[hour], dtype=np.float64)
        if local.ndim != 2 or local.shape[1] != self._n_items:
            raise ValueError(
                f"decision forecast at hour {hour} must have shape (W, {self._n_items}), "
                f"got {local.shape}"
            )
        zeros = np.zeros((1, self._n_items), dtype=np.float64)
        return np.concatenate([zeros, np.cumsum(local, axis=0)], axis=0), 0

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        deciding = np.asarray(obs.deciding, dtype=bool)
        hours = np.where(deciding, self.protection[:, obs.hour_of_day], 0)
        if bool((hours[deciding] < 0).any()):
            raise ValueError("a deciding item has no protection interval at this hour")

        cum, start = self._window_cum_and_start(obs)
        max_t = cum.shape[0] - 1
        start_c = min(max(start, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu: F64 = cum[end_idx, self._items] - cum[start_c, self._items]
        factor = self.factors[:, obs.hour_of_day // 4]
        target = np.where(deciding, np.ceil(factor * mu).astype(np.int64), 0)
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        outdating = (
            expected_outdating_from_cum(cum, start_c, obs.on_hand, obs.hours_to_expiry)
            if self.waste_aware
            else np.zeros(self._n_items, dtype=np.float64)
        )
        projected, meta = _finalize_order(
            deciding=deciding,
            target_order_up_to=target,
            position=position,
            outdating=outdating,
            waste_aware=self.waste_aware,
            data_quality_ok=np.asarray(obs.data_quality_ok, dtype=bool),
            case_pack=np.asarray(obs.case_pack, dtype=np.int64),
            pack_mode=self.pack_mode,
            forecast_mu=mu,
            forecast_q=factor * mu,
        )
        self.last_decision_meta = meta
        return projected


class WasteAwareQuantilePolicy:
    """Waste-aware policy scaling protection-interval demand by a quantile-to-mean ratio (B1-Q).

    Uses ``hourly_forecast`` (mean) for Broekmeulen-van Donselaar expected outdating, and scales
    ``mu_window`` over the protection interval by the hourly-demand-weighted quantile ratio
    derived from ``bundle.quantiles[q_key] / bundle.mean``.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64,
        hourly_quantile: F64,
        q_key: str,
        factors: F64 | float = 1.0,
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
    ) -> None:
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        hf = np.asarray(hourly_forecast, dtype=np.float64)
        hq = np.asarray(hourly_quantile, dtype=np.float64)
        if hf.ndim != 2 or hf.shape[1] != n_items or hq.shape != hf.shape:
            raise ValueError(
                f"hourly_forecast {hf.shape} and hourly_quantile {hq.shape} "
                f"must match (H, {n_items})"
            )
        if tail_mean_168 is not None:
            tail = np.asarray(tail_mean_168, dtype=np.float64)
            if tail.shape != (HOURS_PER_WEEK, n_items):
                raise ValueError(
                    f"tail_mean_168 must have shape {(HOURS_PER_WEEK, n_items)}, got {tail.shape}"
                )
            pad_len = 2 * HOURS_PER_WEEK
            start_wh = (day_of_week_start * HOURS_PER_DAY + hf.shape[0]) % HOURS_PER_WEEK
            idx = (start_wh + np.arange(pad_len)) % HOURS_PER_WEEK
            mean_sum = np.maximum(hf.sum(axis=0), 1e-12)
            item_ratio = np.where(
                hf.sum(axis=0) > 1e-12,
                hq.sum(axis=0) / mean_sum,
                1.0,
            )
            hf = np.concatenate([hf, tail[idx]], axis=0)
            hq = np.concatenate([hq, tail[idx] * item_ratio[None, :]], axis=0)

        self._n_items = n_items
        self._items = np.arange(n_items)
        self.q_key = q_key
        self.protection = protection_hours_table(suppliers, sup_idx)
        self.waste_aware = bool(waste_aware)
        self.pack_mode = pack_mode
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)

        if isinstance(factors, (int, float)):
            factor_arr = np.full(n_items, float(factors), dtype=np.float64)
        else:
            factor_arr = np.asarray(factors, dtype=np.float64)
        self.factors = _normalize_factors(factor_arr, n_items)

        zeros = np.zeros((1, n_items), dtype=np.float64)
        self._cum_mean: F64 = np.concatenate([zeros, np.cumsum(hf, axis=0)], axis=0)
        self._cum_q: F64 = np.concatenate([zeros, np.cumsum(hq, axis=0)], axis=0)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    @classmethod
    def from_bundle(
        cls,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        bundle: ForecastBundle,
        q_key: str,
        *,
        factors: F64 | float = 1.0,
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
    ) -> WasteAwareQuantilePolicy:
        """Build a quantile policy from a :class:`ForecastBundle` and chosen ``q_key``."""
        if q_key not in bundle.quantiles:
            raise ValueError(
                f"unknown quantile key {q_key!r}; available {sorted(bundle.quantiles)}"
            )
        n_days, n_hours, n_items = bundle.hourly_table.shape
        daily_mean = bundle.mean.T  # (D, S)
        daily_q = bundle.quantiles[q_key].T  # (D, S)
        ratio = np.where(daily_mean > 1e-12, daily_q / np.maximum(daily_mean, 1e-12), 1.0)
        hourly_mean = bundle.hourly_table.reshape(n_days * n_hours, n_items)
        hourly_q = (bundle.hourly_table * ratio[:, None, :]).reshape(n_days * n_hours, n_items)
        return cls(
            suppliers,
            item_supplier,
            hourly_forecast=hourly_mean,
            hourly_quantile=hourly_q,
            q_key=q_key,
            factors=factors,
            sim_start_offset=sim_start_offset,
            waste_aware=waste_aware,
            pack_mode=pack_mode,
            tail_mean_168=tail_mean_168,
            day_of_week_start=day_of_week_start,
        )

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours = self._sim_start_offset
        self.last_decision_meta = None

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        deciding = np.asarray(obs.deciding, dtype=bool)
        hours = np.where(deciding, self.protection[:, obs.hour_of_day], 0)
        if bool((hours[deciding] < 0).any()):
            raise ValueError("a deciding item has no protection interval at this hour")

        max_t = self._cum_mean.shape[0] - 1
        start_c = min(max(self._elapsed_hours, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu: F64 = self._cum_mean[end_idx, self._items] - self._cum_mean[start_c, self._items]
        q_win: F64 = self._cum_q[end_idx, self._items] - self._cum_q[start_c, self._items]
        q_ratio = np.where(mu > 1e-12, q_win / np.maximum(mu, 1e-12), 1.0)
        scaled_q = mu * q_ratio

        factor = self.factors[:, obs.hour_of_day // 4]
        target = np.where(deciding, np.ceil(factor * scaled_q).astype(np.int64), 0)
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        outdating = (
            expected_outdating_from_cum(self._cum_mean, start_c, obs.on_hand, obs.hours_to_expiry)
            if self.waste_aware
            else np.zeros(self._n_items, dtype=np.float64)
        )
        projected, meta = _finalize_order(
            deciding=deciding,
            target_order_up_to=target,
            position=position,
            outdating=outdating,
            waste_aware=self.waste_aware,
            data_quality_ok=np.asarray(obs.data_quality_ok, dtype=bool),
            case_pack=np.asarray(obs.case_pack, dtype=np.int64),
            pack_mode=self.pack_mode,
            forecast_mu=mu,
            forecast_q=factor * scaled_q,
        )
        self.last_decision_meta = meta
        return projected


def _per_item_cost_per_day(
    prices: F64,
    lost: I64,
    wasted: I64,
    holding2: I64,
    measured_days: float,
    weights: Weights,
) -> F64:
    out: F64 = (
        prices
        * (
            weights.lost_sale * lost.astype(np.float64)
            + weights.waste * wasted.astype(np.float64)
            + weights.holding_per_h2 * holding2.astype(np.float64)
        )
        / measured_days
    )
    return out


def tune_factors_on_validation(
    val_tape: ScenarioTape,
    hourly_table_or_policy_factory: F64 | Callable[[F64], V2Policy],
    *,
    measured_start_hour: int,
    initial_on_hand: I64,
    suppliers: Sequence[SupplierSpec] | None = None,
    item_supplier: I64 | None = None,
    case_pack: I64 | None = None,
    grid: Sequence[float] | None = None,
    tier_by: I64 | None = None,
    weights: Weights = PRIMARY,
) -> F64:
    """Exact grid search over scalar or tier-specific factors strictly on ``val_tape``.

    Because items are independent inside :func:`~synapse_replenishment.env.run_tape`, evaluating
    each scalar factor in ``grid`` once yields the exact global optimum for every tier without
    coordinate-descent approximation.
    """
    from synapse_replenishment.env import V2Config, run_tape

    measured_hours = int(val_tape.demand.shape[0]) - int(measured_start_hour)
    if measured_hours <= 0:
        raise ValueError(f"val_tape has no measured hours after {measured_start_hour}")
    measured_days = measured_hours / HOURS_PER_DAY

    sups = val_tape.suppliers if suppliers is None else suppliers
    sup_idx = val_tape.item_supplier if item_supplier is None else item_supplier
    tape = (
        val_tape
        if case_pack is None or bool(np.array_equal(val_tape.case_pack, case_pack))
        else dataclasses.replace(val_tape, case_pack=np.asarray(case_pack, dtype=np.int64))
    )
    n_items = int(tape.demand.shape[1])
    grid_vals = sorted(float(g) for g in (DEFAULT_FACTOR_GRID if grid is None else grid))
    if not grid_vals:
        raise ValueError("factor grid must be non-empty")

    if callable(hourly_table_or_policy_factory):
        factory = hourly_table_or_policy_factory
    else:
        table = np.asarray(hourly_table_or_policy_factory, dtype=np.float64)

        def _make_static(f: F64) -> V2Policy:
            return WasteAwareStaticPolicy(sups, sup_idx, table, f, waste_aware=True)

        factory = _make_static

    cfg = V2Config(enforce_case_pack=True, record_decisions=False)
    prices = np.asarray(tape.prices, dtype=np.float64)
    cost_matrix = np.empty((len(grid_vals), n_items), dtype=np.float64)
    for gi, g in enumerate(grid_vals):
        f_vec = np.full(n_items, g, dtype=np.float64)
        outcome = run_tape(
            tape,
            factory(f_vec),
            measured_start_hour=measured_start_hour,
            initial_on_hand=initial_on_hand,
            config=cfg,
        )
        cost_matrix[gi] = _per_item_cost_per_day(
            prices,
            outcome.lost,
            outcome.wasted,
            outcome.holding2,
            measured_days,
            weights,
        )

    out_factors = np.empty(n_items, dtype=np.float64)
    if tier_by is None:
        best_cost = math.inf
        best_g = grid_vals[0]
        for gi, g in enumerate(grid_vals):
            total = math.fsum(float(v) for v in cost_matrix[gi])
            if total < best_cost:
                best_cost = total
                best_g = g
        out_factors[:] = best_g
        return out_factors

    tiers = np.asarray(tier_by, dtype=np.int64)
    if tiers.shape != (n_items,):
        raise ValueError(f"tier_by must have shape {(n_items,)}, got {tiers.shape}")
    for tier_val in np.unique(tiers):
        idx = np.nonzero(tiers == tier_val)[0]
        best_cost = math.inf
        best_g = grid_vals[0]
        for gi, g in enumerate(grid_vals):
            total = math.fsum(float(cost_matrix[gi, i]) for i in idx)
            if total < best_cost:
                best_cost = total
                best_g = g
        out_factors[idx] = best_g
    return out_factors


def select_quantile_on_validation(
    val_tape: ScenarioTape,
    policy_factory_for_q: Callable[[str], V2Policy],
    *,
    measured_start_hour: int,
    initial_on_hand: I64,
    q_keys: Sequence[str] = ("q30", "q40", "q50", "q70", "q80", "q90", "q95"),
    weights: Weights = PRIMARY,
) -> tuple[str, dict[str, float]]:
    """Select the lowest-cost quantile level ``q_key`` strictly on ``val_tape``."""
    from synapse_replenishment.env import V2Config, run_tape

    if not q_keys:
        raise ValueError("q_keys must be non-empty")
    measured_hours = int(val_tape.demand.shape[0]) - int(measured_start_hour)
    if measured_hours <= 0:
        raise ValueError(f"val_tape has no measured hours after {measured_start_hour}")
    measured_days = measured_hours / HOURS_PER_DAY
    cfg = V2Config(enforce_case_pack=True, record_decisions=False)
    prices = np.asarray(val_tape.prices, dtype=np.float64)

    costs_by_q: dict[str, float] = {}
    best_q = q_keys[0]
    best_cost = math.inf
    for q_key in q_keys:
        outcome = run_tape(
            val_tape,
            policy_factory_for_q(q_key),
            measured_start_hour=measured_start_hour,
            initial_on_hand=initial_on_hand,
            config=cfg,
        )
        per_item = _per_item_cost_per_day(
            prices,
            outcome.lost,
            outcome.wasted,
            outcome.holding2,
            measured_days,
            weights,
        )
        total = math.fsum(float(v) for v in per_item)
        costs_by_q[q_key] = total
        if total < best_cost:
            best_cost = total
            best_q = q_key
    return best_q, costs_by_q
