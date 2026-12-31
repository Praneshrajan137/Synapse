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
from synapse_replenishment.constraints import nearest_feasible_order

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_replenishment.env import V2Observation, V2Policy
    from synapse_replenishment.forecast import ForecastBundle
    from synapse_replenishment.manifest import SupplierSpec
    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "DEFAULT_FACTOR_GRID",
    "FACTOR_GRID_FLOOR_025",
    "HOURS_PER_DAY",
    "HOURS_PER_WEEK",
    "PARTS",
    "BSPLowEWPolicy",
    "CappedBaseStockPolicy",
    "DualBalancingPolicy",
    "EmpiricalNewsvendorPolicy",
    "WasteAwareForecastPolicy",
    "WasteAwareQuantilePolicy",
    "WasteAwareStaticPolicy",
    "expected_outdating_from_cum",
    "expected_outdating_stochastic",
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
FACTOR_GRID_FLOOR_025: Final[tuple[float, ...]] = (0.25, *DEFAULT_FACTOR_GRID)


def _normal_pdf(z: float) -> float:
    return math.exp(-0.5 * z * z) / math.sqrt(2.0 * math.pi)


def _normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _discrete_pmf(mu: float, phi: float, max_k: int) -> F64:
    """Exact Poisson (``phi == 0``) or Negative Binomial (``phi > 0``) PMF for ``k = 0..max_k``."""
    pmf = np.zeros(max_k + 1, dtype=np.float64)
    if mu <= 0.0:
        pmf[0] = 1.0
        return pmf
    if phi <= 1e-12:
        p = math.exp(-mu) if mu < 700.0 else 0.0
        pmf[0] = p
        for k in range(1, max_k + 1):
            p = p * mu / k
            pmf[k] = p
        return pmf
    r = 1.0 / phi
    prob_fail = mu / (r + mu)
    prob_succ = r / (r + mu)
    log_p0 = r * math.log(prob_succ)
    p = math.exp(log_p0) if log_p0 > -745.0 else 0.0
    pmf[0] = p
    for k in range(1, max_k + 1):
        p = p * (r + k - 1.0) / k * prob_fail
        pmf[k] = p
    return pmf


def _discrete_cdf_quantile(mu: float, phi: float, tau: float) -> int:
    """Smallest non-negative integer ``y`` with ``P(D <= y) >= tau`` for Poisson/NB."""
    if tau <= 0.0 or mu <= 0.0:
        return 0
    if tau >= 1.0:
        return max(0, int(math.ceil(mu + 6.0 * math.sqrt(max(mu + phi * mu * mu, 1e-9)))))
    var = mu + max(phi, 0.0) * mu * mu
    sd = math.sqrt(max(var, 0.0))
    if mu > 500.0 and phi <= 1e-12:
        # Bisect normal approximation for extreme Poisson rates to avoid exp(-mu) underflow.
        lo, hi = 0.0, mu + 8.0 * max(sd, 1.0)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if _normal_cdf((mid - mu) / max(sd, 1e-9)) >= tau:
                hi = mid
            else:
                lo = mid
        return max(0, int(math.ceil(hi)))

    upper = max(32, int(math.ceil(mu + 10.0 * max(sd, 1.0))))
    if phi <= 1e-12:
        p = math.exp(-mu)
        cdf = p
        if cdf >= tau:
            return 0
        for k in range(1, upper + 1):
            p = p * mu / k
            cdf += p
            if cdf >= tau:
                return k
        return upper

    r = 1.0 / phi
    prob_fail = mu / (r + mu)
    prob_succ = r / (r + mu)
    log_p0 = r * math.log(prob_succ)
    if log_p0 < -700.0:
        # Gamma-matched normal fallback for extreme NB rates where p0 underflows float64.
        lo, hi = 0.0, mu + 10.0 * max(sd, 1.0)
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if _normal_cdf((mid - mu) / max(sd, 1e-9)) >= tau:
                hi = mid
            else:
                lo = mid
        return max(0, int(math.ceil(hi)))
    p = math.exp(log_p0)
    cdf = p
    if cdf >= tau:
        return 0
    for k in range(1, upper + 1):
        p = p * (r + k - 1.0) / k * prob_fail
        cdf += p
        if cdf >= tau:
            return k
    return upper


def expected_outdating_stochastic(stock: float, mu: float, phi: float = 0.0) -> float:
    """Exact ``E[(stock - D)^+]`` for Poisson (``phi == 0``) or NB (``phi > 0``) demand.

    Eliminates the Jensen bias of deterministic ``max(0, stock - mu)``.
    """
    s = float(stock)
    rate = float(mu)
    disp = max(float(phi), 0.0)
    if s <= 0.0:
        return 0.0
    if not math.isfinite(rate) or rate <= 0.0:
        return s

    # Normal loss approximation only when Poisson/NB p0 would underflow float64.
    var = rate + disp * rate * rate
    sd = math.sqrt(max(var, 0.0))
    use_normal = (disp <= 1e-12 and rate > 500.0) or (
        disp > 1e-12 and (1.0 / disp) * math.log((1.0 / disp) / ((1.0 / disp) + rate)) < -700.0
    )
    if use_normal:
        z = (s - rate) / max(sd, 1e-9)
        return max(0.0, sd * (_normal_pdf(z) + z * _normal_cdf(z)))

    s_floor = int(math.floor(s))
    pmf = _discrete_pmf(rate, disp, s_floor)
    total = 0.0
    for d in range(s_floor + 1):
        rem = s - d
        if rem > 0.0:
            total += rem * float(pmf[d])
    return max(0.0, total)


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
    *,
    overdispersion: float | None = None,
) -> F64:
    """Expected units outdating per item, depleting batches oldest first (BvD 2009).

    Exact port of ``synapse_kernel.release.incumbent.Incumbent.expected_outdating`` for a single
    store ``(I, slots)``. Horizon lookups past ``cum_hourly.shape[0] - 1`` clamp to the tail.
    When ``overdispersion`` is provided (``>= 0.0``), replaces deterministic-mean
    ``max(0, stock - mu)`` with exact stochastic ``E[(cum_stock - D)^+]`` (removing Jensen bias).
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
    if overdispersion is None:
        for b in range(qty.shape[1]):
            end_idx = np.minimum(start + until[:, b], max_t)
            demand = cum[end_idx, items] - cum[start, items]
            used = np.minimum(qty[:, b], np.maximum(0.0, demand - consumed))
            consumed = consumed + used
            outdating = outdating + (qty[:, b] - used)
        return outdating

    # Stochastic FIFO outdating: incremental expected waste E[(cum_b - D_b)^+] - prior waste.
    phi = max(float(overdispersion), 0.0)
    cum_stock = np.zeros(n_items, dtype=np.float64)
    prev_waste = np.zeros(n_items, dtype=np.float64)
    for b in range(qty.shape[1]):
        q_b = qty[:, b]
        if not bool((q_b > 0.0).any()):
            continue
        end_idx = np.minimum(start + until[:, b], max_t)
        demand = np.maximum(0.0, cum[end_idx, items] - cum[start, items])
        cum_stock = cum_stock + q_b
        for i in range(n_items):
            if q_b[i] <= 0.0:
                continue
            cum_w = expected_outdating_stochastic(float(cum_stock[i]), float(demand[i]), phi)
            inc_w = max(0.0, cum_w - float(prev_waste[i]))
            outdating[i] += inc_w
            prev_waste[i] = max(float(prev_waste[i]), cum_w)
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
        self._cum_by_decision: dict[int, F64] | None = None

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
        elif hourly_by_decision is not None and not callable(hourly_by_decision):
            # Precompute cumulative tables once instead of calling np.cumsum on every decide().
            zeros = np.zeros((1, n_items), dtype=np.float64)
            precomp: dict[int, F64] = {}
            for dec_hour, local_raw in hourly_by_decision.items():
                local = np.asarray(local_raw, dtype=np.float64)
                if local.ndim != 2 or local.shape[1] != n_items:
                    raise ValueError(
                        f"decision forecast at hour {dec_hour} must have shape "
                        f"(W, {n_items}), got {local.shape}"
                    )
                precomp[int(dec_hour)] = np.concatenate([zeros, np.cumsum(local, axis=0)], axis=0)
            self._cum_by_decision = precomp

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
        if self._cum_by_decision is not None:
            if hour not in self._cum_by_decision:
                raise KeyError(f"no pre-issued causal forecast for decision hour {hour}")
            return self._cum_by_decision[hour], 0
        assert self._hourly_by_decision is not None and callable(self._hourly_by_decision)
        local = np.asarray(self._hourly_by_decision(hour, obs), dtype=np.float64)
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


def _build_cum_from_hourly(hourly_forecast: F64, n_items: int) -> F64:
    hf = np.asarray(hourly_forecast, dtype=np.float64)
    if hf.ndim != 2 or hf.shape[1] != n_items:
        raise ValueError(f"hourly_forecast must have shape (H, {n_items}), got {hf.shape}")
    zeros = np.zeros((1, n_items), dtype=np.float64)
    out: F64 = np.concatenate([zeros, np.cumsum(hf, axis=0)], axis=0)
    return out


def _project_orders_constraints(
    deciding: BoolArr,
    raw_order: I64,
    data_quality_ok: BoolArr,
    case_pack: I64,
    *,
    moq: I64 | None = None,
    max_qty: I64 | None = None,
) -> tuple[I64, BoolArr]:
    used_fallback = deciding & (~data_quality_ok)
    n_items = int(raw_order.shape[0])
    projected = np.zeros(n_items, dtype=np.int64)
    for i in range(n_items):
        if not bool(deciding[i]) or bool(used_fallback[i]):
            continue
        q_raw = max(0, int(raw_order[i]))
        pack_i = int(case_pack[i])
        moq_i = 0 if moq is None else max(0, int(moq[i]))
        cap_i = (
            max(q_raw + pack_i, moq_i + pack_i, pack_i)
            if max_qty is None
            else max(0, int(max_qty[i]))
        )
        projected[i] = nearest_feasible_order(
            q_raw,
            max_qty=cap_i,
            case_pack=pack_i,
            moq=moq_i,
            allow_zero=True,
        )
    return projected, used_fallback


class BSPLowEWPolicy:
    """Age-aware projected-waste base-stock baseline (``BSP-low-EW``, Haijema & Minner 2019).

    Uses a lower-bound effective stock-age estimate with exact stochastic ``E[(x - D)^+]``
    batch outdating (never deterministic-mean Jensen-biased) and pack/MOQ feasibility via
    :func:`synapse_replenishment.constraints.nearest_feasible_order`.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64,
        factors: F64 | float = 1.0,
        overdispersion: float = 0.0,
        moq: I64 | int = 0,
        max_qty: I64 | int | None = None,
        sim_start_offset: int = 0,
    ) -> None:
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        self._n_items = n_items
        self._items = np.arange(n_items)
        self.protection = protection_hours_table(suppliers, sup_idx)
        self.overdispersion = max(float(overdispersion), 0.0)
        self._cum = _build_cum_from_hourly(hourly_forecast, n_items)
        factor_arr = (
            np.full(n_items, float(factors), dtype=np.float64)
            if isinstance(factors, (int, float))
            else np.asarray(factors, dtype=np.float64)
        )
        self.factors = _normalize_factors(factor_arr, n_items)
        self._moq = (
            np.full(n_items, int(moq), dtype=np.int64)
            if isinstance(moq, int)
            else np.asarray(moq, dtype=np.int64)
        )
        self._max_qty: I64 | None = (
            None
            if max_qty is None
            else (
                np.full(n_items, int(max_qty), dtype=np.int64)
                if isinstance(max_qty, int)
                else np.asarray(max_qty, dtype=np.int64)
            )
        )
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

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

        max_t = self._cum.shape[0] - 1
        start_c = min(max(self._elapsed_hours, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu: F64 = np.maximum(0.0, self._cum[end_idx, self._items] - self._cum[start_c, self._items])

        # Exact stochastic FIFO outdating over remaining batch lives (low-EW age-aware bound).
        outdating = expected_outdating_from_cum(
            self._cum,
            start_c,
            obs.on_hand,
            obs.hours_to_expiry,
            overdispersion=self.overdispersion,
        )
        oh_tot = obs.on_hand.sum(axis=-1).astype(np.float64)
        oo_tot = obs.open_qty.sum(axis=-1).astype(np.float64)
        eff_position = np.maximum(0.0, oh_tot - outdating) + oo_tot
        factor = self.factors[:, obs.hour_of_day // 4]
        target = factor * mu
        raw_order = np.where(
            deciding,
            np.maximum(0, np.ceil(target - eff_position)).astype(np.int64),
            0,
        ).astype(np.int64)
        projected, used_fallback = _project_orders_constraints(
            deciding,
            raw_order,
            np.asarray(obs.data_quality_ok, dtype=bool),
            np.asarray(obs.case_pack, dtype=np.int64),
            moq=self._moq,
            max_qty=self._max_qty,
        )
        self.last_decision_meta = {
            "raw_order": raw_order.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, target, 0.0).astype(np.float64),
            "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
        }
        return projected


class CappedBaseStockPolicy:
    """Capped base-stock ``(S, r)`` baseline (``CBS``, Xin 2021).

    Orders ``min(r_cap, max(0, S - inventory_position))`` projected to pack/MOQ feasibility.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64,
        base_stock_factor: float = 1.15,
        cap_factor: float = 1.25,
        order_cap: I64 | int | None = None,
        moq: I64 | int = 0,
        sim_start_offset: int = 0,
    ) -> None:
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        self._n_items = n_items
        self._items = np.arange(n_items)
        self.protection = protection_hours_table(suppliers, sup_idx)
        self._review = np.array([suppliers[int(s)].review_hours for s in sup_idx], dtype=np.int64)
        self._cum = _build_cum_from_hourly(hourly_forecast, n_items)
        self.base_stock_factor = float(base_stock_factor)
        self.cap_factor = float(cap_factor)
        self._order_cap: I64 | None = (
            None
            if order_cap is None
            else (
                np.full(n_items, int(order_cap), dtype=np.int64)
                if isinstance(order_cap, int)
                else np.asarray(order_cap, dtype=np.int64)
            )
        )
        self._moq = (
            np.full(n_items, int(moq), dtype=np.int64)
            if isinstance(moq, int)
            else np.asarray(moq, dtype=np.int64)
        )
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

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

        max_t = self._cum.shape[0] - 1
        start_c = min(max(self._elapsed_hours, 0), max_t)
        end_prot = np.minimum(start_c + hours, max_t)
        end_rev = np.minimum(start_c + self._review, max_t)
        mu_prot: F64 = np.maximum(
            0.0, self._cum[end_prot, self._items] - self._cum[start_c, self._items]
        )
        mu_rev: F64 = np.maximum(
            0.0, self._cum[end_rev, self._items] - self._cum[start_c, self._items]
        )
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        target = np.ceil(self.base_stock_factor * mu_prot).astype(np.int64)
        r_cap = (
            self._order_cap
            if self._order_cap is not None
            else np.maximum(0, np.ceil(self.cap_factor * mu_rev)).astype(np.int64)
        )
        raw_order = np.where(deciding, np.minimum(r_cap, np.maximum(0, target - position)), 0)
        raw_order = raw_order.astype(np.int64)
        projected, used_fallback = _project_orders_constraints(
            deciding,
            raw_order,
            np.asarray(obs.data_quality_ok, dtype=bool),
            np.asarray(obs.case_pack, dtype=np.int64),
            moq=self._moq,
            max_qty=r_cap,
        )
        self.last_decision_meta = {
            "raw_order": raw_order.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu_prot, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, self.base_stock_factor * mu_prot, 0.0).astype(
                np.float64
            ),
            "expected_outdating": np.zeros(self._n_items, dtype=np.float64),
        }
        return projected


class EmpiricalNewsvendorPolicy:
    """Residual-quantile SAA baseline with explicit ``x_max`` cap (``Emp-NV``).

    Azar-style limiting-case baseline using empirical demand multipliers capped strictly at
    ``x_max`` (no unbounded tail assumption), projected via ``constraints.nearest_feasible_order``.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64,
        residual_multipliers: F64,
        x_max: F64 | float,
        weights: Weights = PRIMARY,
        overdispersion: float = 0.0,
        moq: I64 | int = 0,
        sim_start_offset: int = 0,
    ) -> None:
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        resid = np.asarray(residual_multipliers, dtype=np.float64)
        if resid.size == 0 or not bool(np.all(np.isfinite(resid))):
            raise ValueError("residual_multipliers must be non-empty and finite")
        x_max_arr = np.broadcast_to(np.asarray(x_max, dtype=np.float64), (n_items,)).copy()
        if not bool(np.all(np.isfinite(x_max_arr))) or bool(np.any(x_max_arr < 0.0)):
            raise ValueError("x_max must be finite and non-negative (explicit bounded support)")

        self._n_items = n_items
        self._items = np.arange(n_items)
        self.protection = protection_hours_table(suppliers, sup_idx)
        self._cum = _build_cum_from_hourly(hourly_forecast, n_items)
        self.weights = weights
        valid_prot = self.protection[self.protection >= 0]
        self._default_prot_h = float(np.mean(valid_prot)) if valid_prot.size > 0 else 24.0
        self.critical_fractile = self._fractile_for_hours(self._default_prot_h)
        self.overdispersion = max(float(overdispersion), 0.0)
        self._x_max = x_max_arr
        self._resid = np.maximum(resid.reshape(-1), 0.0)
        self._moq = (
            np.full(n_items, int(moq), dtype=np.int64)
            if isinstance(moq, int)
            else np.asarray(moq, dtype=np.int64)
        )
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def _fractile_for_hours(self, prot_h: float) -> float:
        c_u = self.weights.lost_sale
        c_o = self.weights.waste + self.weights.holding_per_h2 * 2.0 * max(float(prot_h), 0.0)
        return float(c_u / max(c_u + c_o, 1e-12))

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

        max_t = self._cum.shape[0] - 1
        start_c = min(max(self._elapsed_hours, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu: F64 = np.maximum(0.0, self._cum[end_idx, self._items] - self._cum[start_c, self._items])

        # Empirical quantile over samples capped strictly at declared x_max.
        target_f = np.zeros(self._n_items, dtype=np.float64)
        for i in range(self._n_items):
            if not bool(deciding[i]):
                continue
            samples = np.minimum(self._resid * float(mu[i]), float(self._x_max[i]))
            target_f[i] = float(np.quantile(samples, self._fractile_for_hours(float(hours[i]))))

        outdating = expected_outdating_from_cum(
            self._cum,
            start_c,
            obs.on_hand,
            obs.hours_to_expiry,
            overdispersion=self.overdispersion,
        )
        eff_pos = np.maximum(0.0, obs.on_hand.sum(axis=-1) - outdating) + obs.open_qty.sum(axis=-1)
        raw_order = np.where(
            deciding,
            np.maximum(0, np.ceil(target_f - eff_pos)).astype(np.int64),
            0,
        ).astype(np.int64)
        max_qty_cap = np.floor(self._x_max).astype(np.int64)
        projected, used_fallback = _project_orders_constraints(
            deciding,
            raw_order,
            np.asarray(obs.data_quality_ok, dtype=bool),
            np.asarray(obs.case_pack, dtype=np.int64),
            moq=self._moq,
            max_qty=max_qty_cap,
        )
        self.last_decision_meta = {
            "raw_order": raw_order.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, target_f, 0.0).astype(np.float64),
            "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
        }
        return projected


class DualBalancingPolicy:
    """Marginal holding/outdating vs shortage balancing approximation (``DualBal``, Levi et al.).

    Solves the discrete Poisson/NB CDF balance point ``P(D <= y) >= c_u / (c_u + c_o)`` over the
    protection interval with stochastic outdating adjustment and pack/MOQ projection.
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        *,
        hourly_forecast: F64,
        weights: Weights = PRIMARY,
        overdispersion: float = 0.0,
        moq: I64 | int = 0,
        sim_start_offset: int = 0,
    ) -> None:
        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        self._n_items = n_items
        self._items = np.arange(n_items)
        self.protection = protection_hours_table(suppliers, sup_idx)
        self._cum = _build_cum_from_hourly(hourly_forecast, n_items)
        self.weights = weights
        self.overdispersion = max(float(overdispersion), 0.0)
        self._moq = (
            np.full(n_items, int(moq), dtype=np.int64)
            if isinstance(moq, int)
            else np.asarray(moq, dtype=np.int64)
        )
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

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

        max_t = self._cum.shape[0] - 1
        start_c = min(max(self._elapsed_hours, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu: F64 = np.maximum(0.0, self._cum[end_idx, self._items] - self._cum[start_c, self._items])

        # Effective marginal overage includes waste + holding over the protection interval.
        outdating = expected_outdating_from_cum(
            self._cum,
            start_c,
            obs.on_hand,
            obs.hours_to_expiry,
            overdispersion=self.overdispersion,
        )
        c_u = self.weights.lost_sale
        target_f = np.zeros(self._n_items, dtype=np.float64)
        for i in range(self._n_items):
            if not bool(deciding[i]):
                continue
            prot_h = int(hours[i])
            c_o = self.weights.waste + self.weights.holding_per_h2 * 2.0 * float(prot_h)
            tau = c_u / max(c_u + c_o, 1e-12)
            target_f[i] = float(_discrete_cdf_quantile(float(mu[i]), self.overdispersion, tau))

        eff_pos = np.maximum(0.0, obs.on_hand.sum(axis=-1) - outdating) + obs.open_qty.sum(axis=-1)
        raw_order = np.where(
            deciding,
            np.maximum(0, np.ceil(target_f - eff_pos)).astype(np.int64),
            0,
        ).astype(np.int64)
        projected, used_fallback = _project_orders_constraints(
            deciding,
            raw_order,
            np.asarray(obs.data_quality_ok, dtype=bool),
            np.asarray(obs.case_pack, dtype=np.int64),
            moq=self._moq,
        )
        self.last_decision_meta = {
            "raw_order": raw_order.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, target_f, 0.0).astype(np.float64),
            "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
        }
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
    include_low_floor: bool = False,
    objective: str = "raw",
    tail_policy_factory: Callable[[], V2Policy] | None = None,
    drain_hours: int | None = None,
    tier_by: I64 | None = None,
    weights: Weights = PRIMARY,
) -> F64:
    """Exact grid search over scalar or tier-specific factors strictly on ``val_tape``.

    Because items are independent inside :func:`~synapse_replenishment.env.run_tape`, evaluating
    each scalar factor in ``grid`` once yields the exact global optimum for every tier without
    coordinate-descent approximation. Supports ``objective`` in ``("raw", "zero_salvage",
    "drain")`` and optional ``include_low_floor=True`` to include ``0.25`` (matching
    ``exact_dp.py``).
    """
    from synapse_replenishment import env as _env
    from synapse_replenishment.env import V2Config, run_tape

    if objective not in ("raw", "zero_salvage", "drain"):
        raise ValueError(
            f"unknown tuning objective {objective!r}; expected 'raw', 'zero_salvage', or 'drain'"
        )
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
    base_grid = FACTOR_GRID_FLOOR_025 if include_low_floor else DEFAULT_FACTOR_GRID
    grid_vals = sorted(float(g) for g in (base_grid if grid is None else grid))
    if not grid_vals:
        raise ValueError("factor grid must be non-empty")

    if callable(hourly_table_or_policy_factory):
        factory = hourly_table_or_policy_factory
    else:
        table = np.asarray(hourly_table_or_policy_factory, dtype=np.float64)

        def _make_static(f: F64) -> V2Policy:
            return WasteAwareStaticPolicy(sups, sup_idx, table, f, waste_aware=True)

        factory = _make_static

    drain_fn = getattr(_env, "run_common_tail_drain", None)
    cfg = V2Config(enforce_case_pack=True, record_decisions=False)
    prices = np.asarray(tape.prices, dtype=np.float64)
    cost_matrix = np.empty((len(grid_vals), n_items), dtype=np.float64)
    for gi, g in enumerate(grid_vals):
        f_vec = np.full(n_items, g, dtype=np.float64)
        if objective == "drain" and callable(drain_fn) and tail_policy_factory is not None:
            outcome = drain_fn(
                tape,
                factory(f_vec),
                tail_policy_factory(),
                measured_start_hour=measured_start_hour,
                initial_on_hand=initial_on_hand,
                drain_hours=drain_hours,
                config=cfg,
            )
            eff_days = measured_days
        else:
            outcome = run_tape(
                tape,
                factory(f_vec),
                measured_start_hour=measured_start_hour,
                initial_on_hand=initial_on_hand,
                config=cfg,
            )
            eff_days = measured_days
        base_costs = _per_item_cost_per_day(
            prices,
            outcome.lost,
            outcome.wasted,
            outcome.holding2,
            eff_days,
            weights,
        )
        if objective == "zero_salvage" or (
            objective == "drain" and (not callable(drain_fn) or tail_policy_factory is None)
        ):
            # When drain tail helper is unavailable, zero-salvage prevents terminal stuffing.
            end_pen = prices * (weights.waste * outcome.end_on_hand.astype(np.float64)) / eff_days
            cost_matrix[gi] = base_costs + end_pen
        else:
            cost_matrix[gi] = base_costs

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
