"""Learned and stochastic-optimization replenishment policies for Session 2.

Implements two non-strawman competitors to ``B1`` (causal LightGBM base-stock):

1. **``B-Opt``** (:class:`ForecastStochasticOptPolicy`):
   Forecast-conditioned, overdispersion-aware stochastic cost-minimizing policy.
   Uses ``B1``'s exact causal hourly forecasts plus Negative Binomial /
   Gamma-Poisson overdispersion ``phi`` (and optional lag-1 residual persistence
   ``daily_ar1_rho``) fitted strictly on validation days ``[val_start, eval_start)``
   (clamped ``>= 0.0``). At each deciding item and cutoff, evaluates candidate
   integer ``case_pack``-multiple orders via exact discrete NB PMF summation
   when no pre-existing stock or future receipt overlaps the batch lifetime, or
   via paired-CRN event-aggregated rollouts (default ``M = 64``,
   ``correlation_mode="independent_daily"`` with midnight splitting so daily
   noise is not conflated into ``rho = +1.0`` across the full horizon) with
   ``B1`` continuation, picking the exact cost minimizer under
   ``synapse_kernel.release.objective.Weights``.

2. **``C-Residual``** (:class:`DeepStockResidualPolicy`, :class:`ResidualPolicyNet`):
   DeepStock-style shared bounded residual policy (arXiv:2603.19621) trained via
   DCL-style paired-CRN counterfactual cost-to-go (Temizoz et al., EJOR 2025):
   - Selects a discrete multiplier ``alpha`` from :data:`DEFAULT_ALPHA_GRID`
     applied to ``B1``'s order-up-to target ``S_base = k_B1 * mu_window``.
     ``alpha == 1.00`` (index :data:`NULL_ALPHA_INDEX`) reproduces ``B1``
     bit-for-bit (enforced by ``force_null=True`` for ``C-Null`` parity checks).
   - Strictly causal feature vector (no ``day_index``, no horizon, no
     ``holiday``/``discount``/``activity`` under ``history_only``).
   - Counterfactual action costs computed strictly inside train
     ``[fit_start, val_start)`` with hard non-spillover check
     ``t + rollout_hours <= train_end_hour`` and exact incremental-reward sum
     verification (no cumulative double-counting).
   - Regularized shared PyTorch MLP trained on CPU (``torch.set_num_threads(2)``)
     with cost-weighted regret loss plus DeepStock L2 shrinkage toward
     ``alpha = 1.0``, with ``reg_lambda`` and epoch selected strictly on
     ``run_tape(val_tape)`` cost.
   - Safe canonical JSON checkpoint serialization with SHA-256 verification and
     bit-for-bit reload fidelity.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import math
import time
from typing import TYPE_CHECKING, Any, Final, Literal, NoReturn

import numpy as np
import numpy.typing as npt
import scipy.special as scipy_special
import scipy.stats as scipy_stats
import torch
import torch.nn as nn

from synapse_kernel.release.integrity import canonical_sha256
from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_kernel.release.rng import Purpose, uniforms
from synapse_kernel.release.sampling import MAX_MEAN as _POISSON_INV_MAX_MEAN
from synapse_kernel.release.sampling import poisson_inverse
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Config, V2Observation, run_tape
from synapse_replenishment.policies import (
    HOURS_PER_DAY,
    HOURS_PER_WEEK,
    WasteAwareForecastPolicy,
    _normalize_factors,
    expected_outdating_from_cum,
    project_to_case_pack,
    protection_hours_table,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from synapse_replenishment.forecast import ForecastBundle
    from synapse_replenishment.manifest import SupplierSpec
    from synapse_replenishment.tape import CovariateMode, ScenarioTape

__all__ = [
    "DEFAULT_ALPHA_GRID",
    "DEFAULT_REG_LAMBDAS",
    "DEFAULT_TRAIN_SEEDS",
    "HISTORY_ONLY_FEATURE_NAMES",
    "NULL_ALPHA_INDEX",
    "PROMO_FEATURE_NAMES",
    "CounterfactualDataset",
    "CorrelationMode",
    "DeepStockResidualPolicy",
    "ForecastStochasticOptPolicy",
    "OverdispersionModel",
    "ResidualPolicyNet",
    "TrainedResidualBundle",
    "build_causal_hourly_by_decision",
    "compute_counterfactual_action_costs",
    "convolve_discrete_pmfs",
    "convolve_with_common_shock",
    "estimate_daily_ar1_rho",
    "exact_nb_pmf",
    "extract_decision_features",
    "fit_overdispersion",
    "load_checkpoint",
    "make_residual_policy_from_checkpoint",
    "quantile_ratios_from_bundle",
    "save_checkpoint",
    "train_residual_policy",
]

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
F32 = npt.NDArray[np.float32]
BoolArr = npt.NDArray[np.bool_]

#: Discrete bounded multiplier grid applied to B1's target order-up-to level.
DEFAULT_ALPHA_GRID: Final[tuple[float, ...]] = (
    0.50,
    0.65,
    0.80,
    0.90,
    1.00,
    1.10,
    1.25,
    1.40,
    1.60,
    1.85,
)
#: Index in ``DEFAULT_ALPHA_GRID`` corresponding to exact B1 parity (1.00).
NULL_ALPHA_INDEX: Final[int] = 4
#: Default DeepStock L2 shrinkage sweep grid evaluated strictly on val_tape.
DEFAULT_REG_LAMBDAS: Final[tuple[float, ...]] = (0.0, 0.05, 0.2, 0.5, 1.0)
#: Three predeclared CPU training seeds for reproducible reporting.
DEFAULT_TRAIN_SEEDS: Final[tuple[int, ...]] = (101, 202, 303)

#: Strictly causal feature names under ``covariate_mode == "history_only"``.
HISTORY_ONLY_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "log1p_mu_window",
    "log1p_mu_daily_item",
    "spread_q90_q50",
    "spread_q50_q30",
    "on_hand_norm",
    "on_order_norm",
    "ip_norm",
    "expiring_soon_share",
    "expiring_next_delivery_share",
    "shelf_life_days_norm",
    "lead_time_hours_norm",
    "fresh_case_cover",
    "log1p_case_pack",
    "dow_sin",
    "dow_cos",
    "hour_of_day_norm",
    "recent_soldout_frac",
    "b1_outdating_norm",
)
#: Additional relative promo features permitted ONLY under ``promo_known_hypothetical``.
PROMO_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "discount_p0",
    "activity_p0",
)

_NO_EXPIRY: Final[int] = 1 << 40
_CHECKPOINT_FORMAT_VERSION: Final[int] = 1
_MIN_STRATUM_OBS: Final[int] = 30
_MAX_PHI: Final[float] = 5.0
_ZERO_STOCK_EMA_ALPHA: Final[float] = 0.25


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _reject_json_constant(token: str) -> NoReturn:
    raise ValueError(f"non-finite JSON constant {token!r} forbidden in checkpoint")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize_factor_input(factors: F64 | float, n_items: int) -> F64:
    if isinstance(factors, (int, float)):
        arr = np.full(n_items, float(factors), dtype=np.float64)
    else:
        arr = np.asarray(factors, dtype=np.float64)
    return _normalize_factors(arr, n_items)


def _feature_names_for_mode(covariate_mode: CovariateMode) -> tuple[str, ...]:
    if covariate_mode == "promo_known_hypothetical":
        return (*HISTORY_ONLY_FEATURE_NAMES, *PROMO_FEATURE_NAMES)
    return HISTORY_ONLY_FEATURE_NAMES


def _pad_hourly_with_tail(
    hourly_forecast: F64,
    tail_mean_168: F64 | None,
    day_of_week_start: int,
    n_items: int,
) -> F64:
    hf = np.asarray(hourly_forecast, dtype=np.float64)
    if hf.ndim != 2 or hf.shape[1] != n_items:
        raise ValueError(f"hourly_forecast must have shape (H, {n_items}), got {hf.shape}")
    if tail_mean_168 is None:
        return hf
    tail = np.asarray(tail_mean_168, dtype=np.float64)
    if tail.shape != (HOURS_PER_WEEK, n_items):
        raise ValueError(
            f"tail_mean_168 must have shape {(HOURS_PER_WEEK, n_items)}, got {tail.shape}"
        )
    pad_len = 2 * HOURS_PER_WEEK
    start_wh = (day_of_week_start * HOURS_PER_DAY + hf.shape[0]) % HOURS_PER_WEEK
    idx = (start_wh + np.arange(pad_len)) % HOURS_PER_WEEK
    return np.ascontiguousarray(np.concatenate([hf, tail[idx]], axis=0), dtype=np.float64)


def _cum_from_hourly(hourly: F64) -> F64:
    zeros = np.zeros((1, hourly.shape[1]), dtype=np.float64)
    return np.ascontiguousarray(np.concatenate([zeros, np.cumsum(hourly, axis=0)], axis=0))


def _resolve_nominal_due(
    suppliers: Sequence[SupplierSpec],
    arrival_override: Mapping[tuple[int, int], int] | None,
    supplier_idx: int,
    hour: int,
) -> int:
    if arrival_override is not None and (supplier_idx, hour) in arrival_override:
        return int(arrival_override[(supplier_idx, hour)])
    return hour + suppliers[supplier_idx].lead_time_hours


def build_causal_hourly_by_decision(
    *,
    bundle_gap1: ForecastBundle,
    bundle_gap2: ForecastBundle,
    tail_mean_168: F64,
    suppliers: Sequence[SupplierSpec],
    start_day: int,
    end_day: int,
    day_of_week_start: int,
    max_horizon_hours: int = HOURS_PER_WEEK,
    shelf_life_hours: I64 | None = None,
) -> dict[int, F64]:
    """Build per-decision-hour causal hourly forecast windows for ``[start_day, end_day)``.

    Matches ``synapse_replenishment.run._build_causal_hourly_by_decision``:
      - Remaining hours of day ``d`` read ``bundle_gap1.hourly_table[d, hod:, :]``.
      - Day ``d + 1`` reads ``bundle_gap2.hourly_table[d + 1, :, :]`` when in range.
      - Hours from ``d + 2`` onward read train-only ``tail_mean_168``.

    When ``shelf_life_hours`` is supplied, ``window_len`` expands to cover
    ``max_prot + max_shelf_life + 24`` plus one full ``max_prot`` lookahead for
    future continuation cutoffs inside ``[0, horizon_h)`` (and at least
    ``max_horizon_hours + max_prot`` when ``suppliers`` is non-empty) so
    downstream rollouts never clamp to zero demand past hour 168.
    """
    n_days = end_day - start_day
    if n_days <= 0:
        raise ValueError(f"empty window [{start_day}, {end_day})")
    n_hours = n_days * HOURS_PER_DAY
    n_items = tail_mean_168.shape[1]
    cutoff_hours = sorted({h for spec in suppliers for h in spec.cutoff_hours})
    max_prot = (
        max(spec.lead_time_hours + spec.review_hours for spec in suppliers) if suppliers else 0
    )
    min_needed = int(max_horizon_hours) + max_prot
    if shelf_life_hours is not None and suppliers:
        max_lead = max(spec.lead_time_hours for spec in suppliers)
        max_shelf = int(np.asarray(shelf_life_hours, dtype=np.int64).max())
        base_horizon = max(
            max_prot + max_shelf + HOURS_PER_DAY,
            max_lead + max_shelf + HOURS_PER_DAY,
        )
        # Future cutoffs rel_h < base_horizon read up to rel_h + max_prot.
        min_needed = max(min_needed, base_horizon + max_prot)
    window_len = max(HOURS_PER_WEEK, min_needed)
    by_decision: dict[int, F64] = {}

    for rel_day in range(n_days):
        cohort_day = start_day + rel_day
        for hod in cutoff_hours:
            rel_h = rel_day * HOURS_PER_DAY + hod
            if rel_h >= n_hours:
                continue
            parts: list[F64] = []
            rem_d = np.asarray(bundle_gap1.hourly_table[cohort_day, hod:, :], dtype=np.float64)
            parts.append(rem_d)
            consumed = int(rem_d.shape[0])
            if cohort_day + 1 < bundle_gap2.hourly_table.shape[0]:
                day_p1 = np.asarray(
                    bundle_gap2.hourly_table[cohort_day + 1, :, :], dtype=np.float64
                )
                parts.append(day_p1)
                consumed += HOURS_PER_DAY
            tail_needed = max(0, window_len - consumed)
            if tail_needed > 0:
                start_wh = (day_of_week_start * HOURS_PER_DAY + rel_h + consumed) % HOURS_PER_WEEK
                idx = (start_wh + np.arange(tail_needed)) % HOURS_PER_WEEK
                parts.append(np.asarray(tail_mean_168[idx, :], dtype=np.float64))
            local = np.ascontiguousarray(np.concatenate(parts, axis=0), dtype=np.float64)
            if local.shape[1] != n_items:
                raise ValueError(f"unexpected item width {local.shape[1]} != {n_items}")
            by_decision[rel_h] = local
    return by_decision


def quantile_ratios_from_bundle(
    bundle: ForecastBundle,
    *,
    keys: tuple[str, ...] = ("q30", "q50", "q90"),
) -> dict[str, F64]:
    """Compute per-item validation-calibrated quantile-to-mean multipliers from ``bundle``."""
    mean_sum = bundle.mean.sum(axis=1)
    safe_den = np.where(mean_sum > 1e-12, mean_sum, 1.0)
    out: dict[str, F64] = {}
    for key in keys:
        if key not in bundle.quantiles:
            raise ValueError(f"bundle missing quantile key {key!r}")
        q_sum = bundle.quantiles[key].sum(axis=1)
        out[key] = np.where(mean_sum > 1e-12, q_sum / safe_den, 1.0).astype(np.float64)
    return out


# ---------------------------------------------------------------------------
# 1. Overdispersion estimation & B-Opt stochastic cost-minimizing policy
# ---------------------------------------------------------------------------


CorrelationMode = Literal["independent_daily", "ar1_daily", "shared_rollout"]
_MIN_AR1_RHO: Final[float] = -0.50
_MAX_AR1_RHO: Final[float] = 0.90
_ANALYTIC_TAIL_PROB: Final[float] = 1e-6


@dataclasses.dataclass(frozen=True)
class OverdispersionModel:
    """Validation-fitted Negative Binomial / Gamma-Poisson overdispersion ``phi >= 0``.

    Under ``Y ~ NB(mu, r = 1/phi)``, ``Var(Y) = mu + phi * mu^2``.
    Fitted strictly on validation days ``[val_start, eval_start)``.
    ``daily_ar1_rho`` is clamped to ``[-0.50, 0.90]`` to retain negative
    autocorrelation (pantry-loading / mean-reversion).
    """

    global_phi: float
    stratum_phi: dict[int, float]
    stratum_counts: dict[int, int]
    stratify_by: str
    item_phi: F64
    rate_tercile_edges: tuple[float, float] | None = None
    daily_ar1_rho: float = 0.0
    selection_bias_flagged: bool = False
    masked_fraction: float = 0.0
    n_valid_obs: int = 0

    def __post_init__(self) -> None:
        frozen = np.ascontiguousarray(self.item_phi, dtype=np.float64).copy()
        frozen.setflags(write=False)
        object.__setattr__(self, "item_phi", frozen)
        rho = float(self.daily_ar1_rho)
        if not math.isfinite(rho):
            rho = 0.0
        object.__setattr__(self, "daily_ar1_rho", min(max(rho, _MIN_AR1_RHO), _MAX_AR1_RHO))


def estimate_daily_ar1_rho(
    val_obs_daily: F64,
    val_pred_daily: F64,
    *,
    val_mask: BoolArr | None = None,
    phi_per_item: F64 | None = None,
    min_pairs: int = 20,
    min_rho: float = _MIN_AR1_RHO,
    max_rho: float = _MAX_AR1_RHO,
) -> float:
    """Estimate lag-1 autocorrelation of standardized daily residuals on validation.

    Uses only consecutive valid days ``(t, t + 1)`` strictly inside the passed
    validation matrix. Returns a value clamped to ``[min_rho, max_rho]``.
    """
    obs = np.asarray(val_obs_daily, dtype=np.float64)
    pred = np.asarray(val_pred_daily, dtype=np.float64)
    if obs.ndim != 2 or pred.shape != obs.shape:
        raise ValueError(
            f"val_obs_daily {obs.shape} and val_pred_daily {pred.shape} must match 2-D"
        )
    if obs.shape[1] < 2:
        return 0.0
    mask = np.ones(obs.shape, dtype=bool) if val_mask is None else np.asarray(val_mask, dtype=bool)
    if phi_per_item is None:
        phi_arr = np.zeros((obs.shape[0], 1), dtype=np.float64)
    else:
        phi_arr = np.maximum(np.asarray(phi_per_item, dtype=np.float64), 0.0)[:, None]
    var = np.maximum(pred + phi_arr * (pred**2), 1e-6)
    valid = mask & np.isfinite(obs) & np.isfinite(pred) & (pred > 1e-6)
    z = np.where(valid, (obs - pred) / np.sqrt(var), 0.0)
    pair_ok = valid[:, :-1] & valid[:, 1:]
    if int(pair_ok.sum()) < min_pairs:
        return 0.0
    z0 = z[:, :-1][pair_ok]
    z1 = z[:, 1:][pair_ok]
    s0 = float(np.std(z0))
    s1 = float(np.std(z1))
    if s0 <= 1e-9 or s1 <= 1e-9:
        return 0.0
    rho = float(np.mean((z0 - float(np.mean(z0))) * (z1 - float(np.mean(z1)))) / (s0 * s1))
    if not math.isfinite(rho):
        return 0.0
    return float(min(max(rho, min_rho), max_rho))


def _estimate_phi(obs: F64, pred: F64, max_phi: float) -> float:
    if obs.size == 0:
        return 0.0
    num = float(np.sum((obs - pred) ** 2 - pred))
    den = float(np.sum(pred**2))
    if not (math.isfinite(num) and math.isfinite(den)) or den <= 1e-12:
        return 0.0
    return float(min(max(num / den, 0.0), max_phi))


def fit_overdispersion(
    val_obs_daily: F64,
    val_pred_daily: F64,
    *,
    val_mask: BoolArr | None = None,
    shelf_life_hours: I64 | None = None,
    train_daily_rate: F64 | None = None,
    stratify_by: str = "shelf_life",
    min_obs: int = _MIN_STRATUM_OBS,
    max_phi: float = _MAX_PHI,
    estimate_ar1: bool = True,
    max_ar1_rho: float = _MAX_AR1_RHO,
) -> OverdispersionModel:
    """Fit Gamma-Poisson overdispersion ``phi`` strictly on validation residuals.

    Uses the ratio-of-sums method-of-moments estimator
    ``phi = max(0, sum((obs - pred)^2 - pred) / sum(pred^2))`` to prevent small
    denominators from inflating variance estimates on low-volume SKUs.

    Args:
        val_obs_daily: Observed (or recovered) validation daily demand, shape ``(I, D_val)``.
        val_pred_daily: Causal validation daily mean forecast, shape ``(I, D_val)``.
        val_mask: Optional boolean mask ``(I, D_val)`` (e.g., fully in-stock validation days).
        shelf_life_hours: Optional per-item shelf life ``(I,)`` for ``stratify_by="shelf_life"``.
        train_daily_rate: Optional train-only item rate ``(I,)`` for ``"rate_tercile"``.
        stratify_by: ``"shelf_life"``, ``"rate_tercile"``, or ``"global"``.
        min_obs: Minimum residual count required before using a stratum estimate.
        max_phi: Upper safety clamp on ``phi`` to keep Gamma mixing well-behaved.
    """
    obs = np.asarray(val_obs_daily, dtype=np.float64)
    pred = np.asarray(val_pred_daily, dtype=np.float64)
    if obs.ndim != 2 or pred.shape != obs.shape:
        raise ValueError(
            f"val_obs_daily {obs.shape} and val_pred_daily {pred.shape} must match 2-D"
        )
    n_items, _ = obs.shape
    mask = np.ones(obs.shape, dtype=bool) if val_mask is None else np.asarray(val_mask, dtype=bool)
    if mask.shape != obs.shape:
        raise ValueError(f"val_mask shape {mask.shape} != {obs.shape}")
    valid = mask & np.isfinite(obs) & np.isfinite(pred) & (pred > 1e-6)
    global_phi = _estimate_phi(obs[valid], pred[valid], max_phi)

    rate_edges: tuple[float, float] | None = None
    if stratify_by == "global":
        strata = np.zeros(n_items, dtype=np.int64)
    elif stratify_by == "shelf_life":
        if shelf_life_hours is None:
            raise ValueError("shelf_life_hours is required when stratify_by='shelf_life'")
        sl = np.asarray(shelf_life_hours, dtype=np.int64)
        if sl.shape != (n_items,):
            raise ValueError(f"shelf_life_hours shape {sl.shape} != ({n_items},)")
        strata = sl
    elif stratify_by == "rate_tercile":
        if train_daily_rate is None:
            raise ValueError("train_daily_rate is required when stratify_by='rate_tercile'")
        rates = np.asarray(train_daily_rate, dtype=np.float64)
        if rates.shape != (n_items,):
            raise ValueError(f"train_daily_rate shape {rates.shape} != ({n_items},)")
        t1, t2 = (float(v) for v in np.quantile(rates, [1.0 / 3.0, 2.0 / 3.0]))
        rate_edges = (t1, t2)
        strata = np.where(rates <= t1, 0, np.where(rates <= t2, 1, 2)).astype(np.int64)
    else:
        raise ValueError(
            f"unknown stratify_by {stratify_by!r}; expected shelf_life|rate_tercile|global"
        )

    stratum_phi: dict[int, float] = {}
    stratum_counts: dict[int, int] = {}
    item_phi = np.full(n_items, global_phi, dtype=np.float64)
    for raw_s in np.unique(strata):
        s_val = int(raw_s)
        item_sel = strata == raw_s
        s_mask = valid & item_sel[:, None]
        cnt = int(s_mask.sum())
        stratum_counts[s_val] = cnt
        phi_s = _estimate_phi(obs[s_mask], pred[s_mask], max_phi) if cnt >= min_obs else global_phi
        stratum_phi[s_val] = phi_s
        item_phi[item_sel] = phi_s

    daily_ar1_rho = (
        estimate_daily_ar1_rho(
            obs,
            pred,
            val_mask=val_mask,
            phi_per_item=item_phi,
            max_rho=max_ar1_rho,
        )
        if estimate_ar1
        else 0.0
    )
    total_cells = int(obs.size)
    n_valid = int(valid.sum())
    masked_frac = (
        float(1.0 - float(mask.mean())) if val_mask is not None and total_cells > 0 else 0.0
    )
    return OverdispersionModel(
        global_phi=global_phi,
        stratum_phi=stratum_phi,
        stratum_counts=stratum_counts,
        stratify_by=stratify_by,
        item_phi=item_phi,
        rate_tercile_edges=rate_edges,
        daily_ar1_rho=daily_ar1_rho,
        selection_bias_flagged=(masked_frac > 0.0),
        masked_fraction=masked_frac,
        n_valid_obs=n_valid,
    )


def _stratified_gamma_multipliers(phi: float, n_samples: int) -> F64:
    """Return deterministic stratified Gamma(1/phi, phi) mean-1 multipliers."""
    if phi <= 1e-12:
        return np.ones(n_samples, dtype=np.float64)
    shape = 1.0 / phi
    probs = (np.arange(n_samples, dtype=np.float64) + 0.5) / float(n_samples)
    mult = np.asarray(scipy_stats.gamma.ppf(probs, a=shape, scale=phi), dtype=np.float64)
    mult = np.where(np.isfinite(mult) & (mult >= 0.0), mult, 1.0)
    mean_m = float(mult.mean())
    if mean_m > 1e-12:
        mult = mult / mean_m
    return mult


def _build_supplier_event_grid(
    spec: SupplierSpec,
    start_hod: int,
    initial_batches_hte: I64,
    open_due_rel: list[int],
    shelf_life: int,
    horizon_hours: int,
    *,
    split_days: bool = False,
) -> tuple[list[int], dict[int, int]]:
    """Event schedule respecting exact supplier ``cutoff_hours`` and ``delivery_hours``."""
    events: set[int] = {0, horizon_hours}
    lead = spec.lead_time_hours
    if 0 < lead <= horizon_hours:
        events.add(lead)
    if 0 < lead + shelf_life <= horizon_hours:
        events.add(lead + shelf_life)
    for hte in initial_batches_hte:
        hte_int = int(hte)
        if 0 < hte_int <= horizon_hours:
            events.add(hte_int)
    for due in open_due_rel:
        if 0 < due <= horizon_hours:
            events.add(due)

    if split_days:
        for rel_h in range(1, horizon_hours):
            if (start_hod + rel_h) % HOURS_PER_DAY == 0:
                events.add(rel_h)

    cutoff_set = set(spec.cutoff_hours)
    future_cutoffs: dict[int, int] = {}
    for rel_h in range(1, horizon_hours):
        hod = (start_hod + rel_h) % HOURS_PER_DAY
        if hod in cutoff_set:
            arr_rel = rel_h + lead
            future_cutoffs[rel_h] = arr_rel
            events.add(rel_h)
            if arr_rel <= horizon_hours:
                events.add(arr_rel)
                if arr_rel + shelf_life <= horizon_hours:
                    events.add(arr_rel + shelf_life)
    return sorted(events), future_cutoffs


def exact_nb_pmf(
    mu: float,
    phi: float,
    max_d: int | None = None,
    *,
    tail_prob: float = _ANALYTIC_TAIL_PROB,
) -> F64:
    """Exact discrete Poisson or Negative Binomial PMF, non-negative and normalized.

    Uses ``Var(Y) = mu + phi * mu^2`` (``r = 1 / phi``, ``p = r / (r + mu)``).
    When ``max_d`` is omitted, expands support until survival probability drops
    strictly below ``tail_prob`` (folding residual mass into the final bin).
    """
    mu_f = float(mu)
    phi_f = max(float(phi), 0.0)
    if mu_f <= 0.0:
        if max_d is None:
            return np.array([1.0], dtype=np.float64)
        out = np.zeros(int(max_d) + 1, dtype=np.float64)
        out[0] = 1.0
        return out
    if max_d is not None:
        hi = max(0, int(max_d))
    elif phi_f <= 1e-12:
        std = math.sqrt(mu_f)
        hi = max(1, int(math.ceil(mu_f + 6.0 * std + 8.0)))
        while float(scipy_stats.poisson.sf(hi, mu_f)) > tail_prob and hi < 50_000:
            hi = int(hi * 1.5) + 4
    else:
        r = 1.0 / phi_f
        p = r / (r + mu_f)
        std = math.sqrt(mu_f + phi_f * (mu_f**2))
        hi = max(1, int(math.ceil(mu_f + 7.0 * std + 8.0)))
        while float(scipy_stats.nbinom.sf(hi, r, p)) > tail_prob and hi < 50_000:
            hi = int(hi * 1.5) + 4
    support = np.arange(hi + 1, dtype=np.int64)
    if phi_f <= 1e-12:
        pmf = np.asarray(scipy_stats.poisson.pmf(support, mu_f), dtype=np.float64)
    else:
        r = 1.0 / phi_f
        p = r / (r + mu_f)
        pmf = np.asarray(scipy_stats.nbinom.pmf(support, r, p), dtype=np.float64)
    pmf = np.maximum(np.where(np.isfinite(pmf), pmf, 0.0), 0.0)
    rem = max(0.0, 1.0 - float(pmf.sum()))
    pmf[-1] += rem
    total = float(pmf.sum())
    if total > 0.0:
        pmf = pmf / total
    return pmf


def convolve_discrete_pmfs(pmfs: Sequence[F64]) -> F64:
    """Exact FFT convolution of non-negative discrete PMFs over ``{0, 1, ...}``."""
    if not pmfs:
        return np.array([1.0], dtype=np.float64)
    cleaned: list[F64] = []
    for raw in pmfs:
        arr = np.maximum(np.asarray(raw, dtype=np.float64), 0.0)
        if arr.ndim != 1 or arr.size == 0:
            raise ValueError(f"PMF must be non-empty 1-D, got shape {arr.shape}")
        s = float(arr.sum())
        if s <= 0.0 or not math.isfinite(s):
            raise ValueError("PMF sum must be finite and > 0")
        cleaned.append(arr / s)
    if len(cleaned) == 1:
        return cleaned[0].copy()
    total_len = sum(int(p.size) for p in cleaned) - len(cleaned) + 1
    n_fft = 1 << (total_len - 1).bit_length()
    spec = np.ones(n_fft // 2 + 1, dtype=np.complex128)
    for p in cleaned:
        spec *= np.fft.rfft(p, n=n_fft)
    out = np.asarray(np.fft.irfft(spec, n=n_fft)[:total_len], dtype=np.float64)
    out = np.maximum(np.where(np.isfinite(out), out, 0.0), 0.0)
    total = float(out.sum())
    if total <= 0.0:
        raise ValueError("FFT convolution produced non-positive mass")
    return out / total


def convolve_with_common_shock(
    day_mus: Sequence[float],
    phi: float,
    *,
    n_quad: int = 32,
    tail_prob: float = _ANALYTIC_TAIL_PROB,
) -> F64:
    """Aggregate PMF for days sharing one Gamma(1/phi, phi) common shock via quadrature.

    Uses generalized Gauss-Laguerre quadrature for ``0 < 1/phi <= 50`` (valid for
    all ``alpha = shape - 1 > -1``) and checks both mean ``E[L] == 1`` and variance
    ``Var[L] == phi`` before accepting nodes; falls back to high-resolution
    (``>= 128``-point) stratified Gamma quantile quadrature outside that range so
    ``gamma(1/phi)`` never overflows. Conditioned on the shared multiplier ``L``,
    independent Poisson days sum identically to ``Poisson(L * sum(day_mus))``; we
    never sum Gamma shapes across differing scales.
    """
    mu_tot = float(sum(max(float(m), 0.0) for m in day_mus))
    phi_f = max(float(phi), 0.0)
    if mu_tot <= 0.0:
        return np.array([1.0], dtype=np.float64)
    if phi_f <= 1e-12:
        return exact_nb_pmf(mu_tot, 0.0, tail_prob=tail_prob)
    shape = 1.0 / phi_f
    lam_pts: F64
    quad_w: F64
    used_gl = False
    if 0.0 < shape <= 50.0 and n_quad >= 4:
        try:
            n_gl = int(n_quad)
            roots, weights = scipy_special.roots_genlaguerre(n_gl, shape - 1.0)
            roots_f = np.asarray(roots, dtype=np.float64)
            weights_f = np.maximum(np.asarray(weights, dtype=np.float64), 0.0)
            w_sum = float(weights_f.sum())
            if (
                bool(np.isfinite(roots_f).all())
                and bool(np.isfinite(weights_f).all())
                and w_sum > 0.0
            ):
                lam_try = np.maximum(roots_f * phi_f, 0.0)
                w_try = weights_f / w_sum
                mean_try = float(w_try @ lam_try)
                var_try = float(w_try @ ((lam_try - mean_try) ** 2))
                if abs(mean_try - 1.0) < 1e-3 and abs(var_try - phi_f) <= max(1e-3, 1e-2 * phi_f):
                    lam_pts = lam_try
                    quad_w = w_try
                    used_gl = True
        except Exception:  # noqa: BLE001 - fall back to quantile quadrature
            used_gl = False
    if not used_gl:
        n_q = max(int(n_quad), 128)
        probs = (np.arange(n_q, dtype=np.float64) + 0.5) / float(n_q)
        lam_pts = np.asarray(scipy_stats.gamma.ppf(probs, a=shape, scale=phi_f), dtype=np.float64)
        lam_pts = np.maximum(np.where(np.isfinite(lam_pts), lam_pts, 1.0), 0.0)
        mean_l = float(lam_pts.mean())
        if mean_l > 1e-12:
            lam_pts = lam_pts / mean_l
        quad_w = np.full(n_q, 1.0 / float(n_q), dtype=np.float64)

    max_rate = float(mu_tot * float(lam_pts.max()))
    hi = max(1, int(math.ceil(max_rate + 6.0 * math.sqrt(max(max_rate, 1.0)) + 8.0)))
    hi = min(hi, 50_000)
    support = np.arange(hi + 1, dtype=np.int64)
    pmf = np.zeros(hi + 1, dtype=np.float64)
    for lk, wk in zip(lam_pts, quad_w, strict=True):
        if float(wk) <= 0.0:
            continue
        p_k = np.asarray(scipy_stats.poisson.pmf(support, mu_tot * float(lk)), dtype=np.float64)
        p_k = np.maximum(np.where(np.isfinite(p_k), p_k, 0.0), 0.0)
        rem_k = max(0.0, 1.0 - float(p_k.sum()))
        p_k[-1] += rem_k
        pmf += float(wk) * p_k
    pmf = np.maximum(pmf, 0.0)
    total = float(pmf.sum())
    if total > 0.0:
        pmf = pmf / total
    return pmf


def _discrete_nb_pmf(mu: float, phi: float, tail_prob: float = _ANALYTIC_TAIL_PROB) -> F64:
    """Backward-compatible wrapper around :func:`exact_nb_pmf`."""
    return exact_nb_pmf(mu, phi, tail_prob=tail_prob)


def _can_use_analytic_single_period(
    *,
    lead_time: int,
    shelf_life: int,
    init_qty: I64,
    init_hte: I64,
    open_due_init: list[int],
    future_cutoffs: dict[int, int],
    ar1_rho: float = 0.0,
    correlation_mode: CorrelationMode = "shared_rollout",
) -> bool:
    """Return True iff order ``q`` serves ``[lead, lead + shelf_life)`` cleanly with zero overlap.

    Refuses when:
      - ``ar1_rho != 0.0`` or ``correlation_mode != "shared_rollout"`` (single-NB
        cannot represent independent-daily or AR(1) cross-midnight demand).
      - ANY open order lands in ``(0, batch_end)`` and remains alive on shelf at
        or after ``lead_time`` (``d + shelf_life > lead_time``), including
        in-transit orders arriving before or at ``lead_time``.
      - ANY future cutoff order lands strictly inside ``(lead_time, batch_end)``.
      - ANY live initial batch survives past ``lead_time`` (or differs from
        ``shelf_life`` when ``lead_time == 0``).
    """
    if float(ar1_rho) != 0.0:
        return False
    if correlation_mode != "shared_rollout":
        return False
    batch_end = lead_time + shelf_life
    if any(0 < d < batch_end and (d + shelf_life) > lead_time for d in open_due_init):
        return False
    if any(lead_time < arr < batch_end for arr in future_cutoffs.values()):
        return False
    if init_qty.size == 0:
        return True
    live = init_qty > 0
    if not bool(live.any()):
        return True
    live_hte = init_hte[live]
    if lead_time == 0:
        return bool(np.all(live_hte == shelf_life))
    return bool(np.all(live_hte <= lead_time))


def _can_use_exact_independent_daily_fft(
    *,
    lead_time: int,
    shelf_life: int,
    init_qty: I64,
    init_hte: I64,
    open_due_init: list[int],
    future_cutoffs: dict[int, int],
    ar1_rho: float,
) -> bool:
    """Structural non-overlap check for exact day-by-day FFT PMF convolution."""
    if float(ar1_rho) != 0.0:
        return False
    return _can_use_analytic_single_period(
        lead_time=lead_time,
        shelf_life=shelf_life,
        init_qty=init_qty,
        init_hte=init_hte,
        open_due_init=open_due_init,
        future_cutoffs=future_cutoffs,
        ar1_rho=0.0,
        correlation_mode="shared_rollout",
    )


def _analytic_single_period_costs(
    *,
    candidates: I64,
    mu_life: float,
    phi: float,
    shelf_life: int,
    init_stock_at_arrival: int,
    price: float,
    weights: Weights,
    day_mus: Sequence[float] | None = None,
    correlation_mode: CorrelationMode = "shared_rollout",
) -> F64:
    """Exact discrete expected cost per candidate with stockout-time holding integral.

    When ``correlation_mode == "independent_daily"`` and ``day_mus`` is provided,
    convolves per-day NB PMFs via :func:`convolve_discrete_pmfs` (never collapsing
    multi-day independent Gamma shocks into one NB).
    """
    if correlation_mode == "independent_daily" and day_mus is not None:
        daily_pmfs = [exact_nb_pmf(float(m), phi) for m in day_mus if float(m) > 0.0]
        pmf = convolve_discrete_pmfs(daily_pmfs)
    else:
        pmf = exact_nb_pmf(mu_life, phi)
    d_vals = np.arange(pmf.shape[0], dtype=np.float64)
    e_d = float(np.dot(d_vals, pmf))
    # Fold any truncated extreme tail mean mass cleanly into lost sales expectation.
    extra_tail_mean = mu_life - e_d if mu_life > 0.0 and e_d < mu_life else 0.0
    totals = (candidates + init_stock_at_arrival).astype(np.float64)
    sold = np.minimum(totals[:, None], d_vals[None, :])
    e_sold = sold @ pmf
    e_lost = (e_d - e_sold) + extra_tail_mean
    e_waste = totals - e_sold
    # Continuous linear-depletion trapezoid over shelf_life hours:
    #   d <= Q: (2Q - d) * T
    #   d >  Q: Q * (Q / d) * T  (stops holding once stock hits 0 at t* = T * Q / d)
    t_life = float(shelf_life)
    q_col = totals[:, None]
    d_row = d_vals[None, :]
    hold2_mat = np.where(
        d_row <= q_col,
        (2.0 * q_col - d_row) * t_life,
        (q_col * q_col / np.maximum(d_row, 1.0)) * t_life,
    )
    e_hold2 = hold2_mat @ pmf
    return np.asarray(
        price
        * (weights.lost_sale * e_lost + weights.waste * e_waste + weights.holding_per_h2 * e_hold2),
        dtype=np.float64,
    )


def _sample_daily_gamma_multipliers(
    *,
    rng: np.random.Generator | None,
    n_days: int,
    n_samples: int,
    phi: float,
    gamma_mult: F64,
    correlation_mode: CorrelationMode,
    ar1_rho: float,
    seed: int | None = None,
    item_idx: int = 0,
    elapsed_hour: int = 0,
) -> F64:
    """Build ``(n_samples, n_days)`` mean-1 Gamma multipliers under chosen noise mode.

    When ``seed`` is provided, uses stateless Threefry-2x32 draws from
    ``synapse_kernel.release.rng.uniforms`` so draws are order-independent with
    zero per-item ``SeedSequence`` overhead.
    """
    if phi <= 1e-12 or n_days == 0:
        return np.ones((n_samples, max(n_days, 1)), dtype=np.float64)

    def _u_vec(day_idx: int, count: int) -> F64:
        if seed is not None and count <= 1024:
            seed_u = int(seed) & ((1 << 64) - 1)
            slot_base = (int(elapsed_hour) & 0x3FFF) * 1024
            slots = slot_base + (np.arange(count, dtype=np.int64) & 0x3FF)
            return np.asarray(
                uniforms(seed_u, Purpose.DAY_ITEM, int(item_idx) & 0xFFFFF, slots, day_idx & 0xFF),
                dtype=np.float64,
            )
        local_rng = rng if rng is not None else np.random.default_rng(
            [int(seed or 0), int(item_idx), int(elapsed_hour), int(day_idx)]
        )
        return np.asarray(local_rng.random(count), dtype=np.float64)

    if correlation_mode == "shared_rollout":
        perm = np.argsort(_u_vec(0, n_samples), kind="stable")
        return np.broadcast_to(gamma_mult[perm][:, None], (n_samples, n_days)).copy()
    if correlation_mode == "independent_daily":
        out = np.empty((n_samples, n_days), dtype=np.float64)
        for d in range(n_days):
            perm = np.argsort(_u_vec(d, n_samples), kind="stable")
            out[:, d] = gamma_mult[perm]
        return out
    # ar1_daily: antithetic Gaussian AR(1) copula mapped through Gamma(1/phi, phi) PPF.
    rho = min(max(float(ar1_rho), _MIN_AR1_RHO), _MAX_AR1_RHO)
    innov_scale = math.sqrt(max(1.0 - rho * rho, 0.0))
    half = n_samples // 2
    if half > 0:
        z_half = np.empty((half, n_days), dtype=np.float64)
        u0 = np.clip(_u_vec(0, half), 1e-6, 1.0 - 1e-6)
        z_half[:, 0] = scipy_stats.norm.ppf(u0)
        for d in range(1, n_days):
            ud = np.clip(_u_vec(d, half), 1e-6, 1.0 - 1e-6)
            z_half[:, d] = rho * z_half[:, d - 1] + innov_scale * scipy_stats.norm.ppf(ud)
        z = np.concatenate([z_half, -z_half], axis=0)
        if z.shape[0] < n_samples:
            extra = np.empty((1, n_days), dtype=np.float64)
            extra[0, 0] = 0.0
            for d in range(1, n_days):
                extra[0, d] = rho * extra[0, d - 1]
            z = np.concatenate([z, extra], axis=0)
    else:
        z = np.zeros((n_samples, n_days), dtype=np.float64)
    u = np.clip(scipy_stats.norm.cdf(z), 1e-6, 1.0 - 1e-6)
    shape = 1.0 / phi
    mult = np.asarray(scipy_stats.gamma.ppf(u, a=shape, scale=phi), dtype=np.float64)
    mult = np.where(np.isfinite(mult) & (mult >= 0.0), mult, 1.0)
    if n_samples >= 16:
        col_means = mult.mean(axis=0, keepdims=True)
        mult = np.where(col_means > 1e-12, mult / np.where(col_means > 1e-12, col_means, 1.0), 1.0)
    return mult


def _candidate_order_grid(
    q_b1: int,
    case_pack: int,
    mu_prot: float,
    max_candidates: int | None,
    *,
    phi: float = 0.0,
) -> I64:
    """Build sorted unique non-negative ``case_pack``-multiple candidate orders.

    Uses Negative Binomial std ``sqrt(mu_prot + phi * mu_prot^2)`` (never Poisson
    ``sqrt(mu)``) and enumerates the full feasible grid up to
    ``max(q_b1, mu_prot) + 4 * NB_std`` when ``max_candidates`` is ``None`` or ``0``.
    """
    cp = max(1, int(case_pack))
    q0 = max(0, (int(q_b1) // cp) * cp)
    mu_pos = max(float(mu_prot), 0.0)
    phi_pos = max(float(phi), 0.0)
    nb_std = math.sqrt(max(mu_pos + phi_pos * (mu_pos**2), 1.0))
    hi_target = max(float(q0) + 2.0 * float(cp), max(float(q0), mu_pos) + 4.0 * nb_std)
    hi_grid = int(math.ceil(hi_target / cp)) * cp
    full = np.arange(0, hi_grid + cp, cp, dtype=np.int64)
    if q0 > 0 and q0 not in full:
        full = np.unique(np.append(full, np.int64(q0)))
    if max_candidates is None or max_candidates <= 0 or full.size <= max_candidates:
        return full
    # When explicitly capped, span the full [0, hi_grid] NB range instead of dropping tails.
    k_cap = int(max_candidates)
    idx = np.unique(np.linspace(0, full.size - 1, num=k_cap, dtype=np.int64))
    keep = {int(full[j]) for j in idx}
    keep.add(0)
    keep.add(q0)
    keep.add(int(full[-1]))
    while len(keep) > k_cap:
        removable = [v for v in sorted(keep) if v not in (0, q0, int(full[-1]))]
        if not removable:
            break
        # Drop the most densely spaced interior point.
        s_keep = sorted(keep)
        best_r = min(
            removable,
            key=lambda v: min(
                v - s_keep[s_keep.index(v) - 1],
                s_keep[s_keep.index(v) + 1] - v,
            ),
        )
        keep.remove(best_r)
    return np.asarray(sorted(keep), dtype=np.int64)


def _simulate_item_candidates_crn(
    *,
    candidates: I64,
    demand_paths: I64,
    events: list[int],
    future_cutoffs: dict[int, int],
    lead_time: int,
    shelf_life: int,
    init_qty: I64,
    init_hte: I64,
    open_qty_init: list[int],
    open_due_init: list[int],
    cont_target_by_cutoff: dict[int, int],
    cum_item: F64,
    start_c: int,
    case_pack: int,
    pack_mode: str,
    waste_aware: bool,
    price: float,
    weights: Weights,
) -> F64:
    """Vectorized paired-CRN ring-buffer event-aggregated FIFO simulation for one item.

    Evaluates every candidate ``q`` in ``candidates`` against the exact same
    ``(M, n_intervals)`` demand matrix, using ``B1`` continuation for future
    cutoffs ``rel_h > 0``. Uses a fixed ring buffer (zero ``np.concatenate``
    allocations on expiry) and stockout-time holding trapezoid adjustment.
    """
    n_samples = int(demand_paths.shape[0])
    n_cands = int(candidates.shape[0])
    n_trajs = n_cands * n_samples
    n_slots = max(1, len(init_qty) + len(open_due_init) + len(future_cutoffs) + 4)

    qty = np.zeros((n_trajs, n_slots), dtype=np.int64)
    exp = np.full((n_trajs, n_slots), _NO_EXPIRY, dtype=np.int64)
    head = np.zeros(n_trajs, dtype=np.int64)
    traj_rows = np.arange(n_trajs, dtype=np.int64)
    n_init = int(init_qty.shape[0])
    if n_init > 0:
        qty[:, :n_init] = init_qty[None, :]
        exp[:, :n_init] = init_hte[None, :]

    # Pending arrivals indexed by relative arrival hour -> array (n_trajs,).
    pending: dict[int, I64] = {}
    cand_tiled = np.repeat(candidates, n_samples)
    pending[lead_time] = cand_tiled.copy()
    for oq, od in zip(open_qty_init, open_due_init, strict=True):
        if od in pending:
            pending[od] = pending[od] + oq
        else:
            pending[od] = np.full(n_trajs, oq, dtype=np.int64)

    # Track open orders placed strictly at or before current time (for continuation IP).
    open_list: list[tuple[int, I64]] = [
        (od, np.full(n_trajs, oq, dtype=np.int64))
        for oq, od in zip(open_qty_init, open_due_init, strict=True)
    ]
    open_list.append((lead_time, cand_tiled.copy()))

    lost_tot = np.zeros(n_trajs, dtype=np.float64)
    waste_tot = np.zeros(n_trajs, dtype=np.float64)
    hold2_tot = np.zeros(n_trajs, dtype=np.float64)

    n_intervals = len(events) - 1
    max_t = int(cum_item.shape[0]) - 1
    cp_arr = np.full(n_trajs, case_pack, dtype=np.int64)
    batches = np.full(n_trajs, n_init, dtype=np.int64)
    active = n_init
    oh_cur = np.full(n_trajs, int(init_qty.sum()), dtype=np.int64)

    for iv in range(n_intervals):
        h0 = events[iv]
        h1 = events[iv + 1]
        dt = h1 - h0
        if dt <= 0:
            continue

        # 1. Expiry at h0 (O(1) ring-buffer head pop, zero concatenation).
        if h0 > 0:
            while active > 0:
                front = (batches > 0) & (exp[traj_rows, head] <= h0)
                if not bool(front.any()):
                    break
                fi = np.nonzero(front)[0]
                fh = head[fi]
                w_qty = qty[fi, fh]
                waste_tot[fi] += w_qty.astype(np.float64)
                oh_cur[fi] -= w_qty
                qty[fi, fh] = 0
                exp[fi, fh] = _NO_EXPIRY
                head[fi] = (fh + 1) % n_slots
                batches[fi] -= 1
                active = int(batches.max())

        # 2. Arrivals at h0.
        if h0 in pending:
            arr_q = pending.pop(h0)
            if bool((arr_q > 0).any()):
                row_idx = np.nonzero(arr_q > 0)[0]
                if bool((batches[row_idx] >= n_slots).any()):
                    raise ValueError("B-Opt internal batch slot overflow")
                col_idx = (head[row_idx] + batches[row_idx]) % n_slots
                arr_vals = arr_q[row_idx]
                qty[row_idx, col_idx] = arr_vals
                exp[row_idx, col_idx] = h0 + shelf_life
                batches[row_idx] += 1
                oh_cur[row_idx] += arr_vals
                active = int(batches.max())
            open_list = [(d, oq) for (d, oq) in open_list if d > h0]

        # 3. Continuation B1 order at future cutoffs h0 > 0.
        if h0 in future_cutoffs:
            arr_rel = future_cutoffs[h0]
            target_s = cont_target_by_cutoff[h0]
            on_order_sum = np.zeros(n_trajs, dtype=np.int64)
            for _, oq_arr in open_list:
                on_order_sum += oq_arr
            ip_val = oh_cur + on_order_sum

            if waste_aware and active > 0:
                s_idx = min(max(start_c + h0, 0), max_t)
                consumed = np.zeros(n_trajs, dtype=np.float64)
                outdating = np.zeros(n_trajs, dtype=np.float64)
                base_cum = float(cum_item[s_idx])
                for b in range(active):
                    valid_b = b < batches
                    col_b = (head + b) % n_slots
                    qb = np.where(valid_b, qty[traj_rows, col_b], 0).astype(np.float64)
                    if not bool((qb > 0.0).any()):
                        continue
                    eb_raw = np.where(valid_b, exp[traj_rows, col_b] - h0, 0)
                    eb = np.maximum(eb_raw, 0)
                    end_idx = np.minimum(s_idx + eb, max_t)
                    dem_b = cum_item[end_idx] - base_cum
                    used = np.minimum(qb, np.maximum(0.0, dem_b - consumed))
                    consumed += used
                    outdating += qb - used
                raw_q = np.maximum(0, np.ceil(target_s - ip_val + outdating)).astype(np.int64)
            else:
                raw_q = np.maximum(0, target_s - ip_val).astype(np.int64)
            proj_q = project_to_case_pack(raw_q, cp_arr, mode=pack_mode)
            if bool((proj_q > 0).any()):
                if arr_rel in pending:
                    pending[arr_rel] = pending[arr_rel] + proj_q
                else:
                    pending[arr_rel] = proj_q
                open_list.append((arr_rel, proj_q))

        # 4. FIFO sales over [h0, h1) using paired CRN demand path.
        dem_iv = np.tile(demand_paths[:, iv], n_cands)
        oh_start = oh_cur
        sold = np.minimum(dem_iv, oh_start)
        if active > 0 and bool((sold > 0).any()):
            offs = np.arange(active, dtype=np.int64)[None, :]
            ring_idx = (head[:, None] + offs) % n_slots
            valid = offs < batches[:, None]
            live_q = np.where(valid, qty[traj_rows[:, None], ring_idx], 0)
            before = np.cumsum(live_q, axis=1) - live_q
            take = np.clip(sold[:, None] - before, 0, live_q)
            qty[traj_rows[:, None], ring_idx] = np.where(
                valid, live_q - take, qty[traj_rows[:, None], ring_idx]
            )
        oh_end = oh_start - sold
        oh_cur = oh_end
        lost_tot += (dem_iv - sold).astype(np.float64)
        # 5. Stockout-time-adjusted trapezoid holding2 over interval length dt.
        oh_s_f = oh_start.astype(np.float64)
        oh_e_f = oh_end.astype(np.float64)
        dem_f = dem_iv.astype(np.float64)
        hold2_tot += np.where(
            dem_iv <= oh_start,
            (oh_s_f + oh_e_f) * float(dt),
            (oh_s_f * oh_s_f / np.maximum(dem_f, 1.0)) * float(dt),
        )

    total_costs = price * (
        weights.lost_sale * lost_tot
        + weights.waste * waste_tot
        + weights.holding_per_h2 * hold2_tot
    )
    return np.asarray(total_costs.reshape(n_cands, n_samples).mean(axis=1), dtype=np.float64)


class ForecastStochasticOptPolicy:
    """``B-Opt``: forecast-conditioned NB stochastic cost-minimizing base-stock policy."""

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        shelf_life_hours: I64,
        *,
        overdispersion: OverdispersionModel | F64 | float = 0.0,
        hourly_forecast: F64 | None = None,
        hourly_by_decision: Mapping[int, F64] | Callable[[int, V2Observation], F64] | None = None,
        prices: F64 | None = None,
        weights: Weights = PRIMARY,
        continuation_factors: F64 | float = 1.0,
        n_samples: int = 64,
        max_candidates: int | None = None,
        max_rollout_hours: int = 240,
        seed: int = 20261224,
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
        correlation_mode: CorrelationMode = "independent_daily",
        ar1_rho: float | None = None,
        use_analytic_when_exact: bool = False,
        use_analytic: bool | None = None,
        expected_due_rel_fn: Callable[[int, int, int, int], int | None] | None = None,
    ) -> None:
        if (hourly_forecast is None) == (hourly_by_decision is None):
            raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
        if n_samples < 4:
            raise ValueError(f"n_samples must be >= 4, got {n_samples}")
        if max_candidates is not None and max_candidates != 0 and max_candidates < 3:
            raise ValueError(
                f"max_candidates must be None, 0 (unlimited), or >= 3, got {max_candidates}"
            )
        if correlation_mode not in ("independent_daily", "ar1_daily", "shared_rollout"):
            raise ValueError(f"unknown correlation_mode {correlation_mode!r}")

        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        sl = np.asarray(shelf_life_hours, dtype=np.int64)
        if sl.shape != (n_items,) or bool((sl < 1).any()):
            raise ValueError(f"shelf_life_hours must have shape ({n_items},) with values >= 1")

        self._n_items = n_items
        self._items = np.arange(n_items)
        self.suppliers = tuple(suppliers)
        self.item_supplier = sup_idx.copy()
        self.shelf_life_hours = sl.copy()
        self.protection = protection_hours_table(self.suppliers, self.item_supplier)
        self.weights = weights
        self.prices = (
            np.ones(n_items, dtype=np.float64)
            if prices is None
            else np.asarray(prices, dtype=np.float64).copy()
        )
        if self.prices.shape != (n_items,):
            raise ValueError(f"prices must have shape ({n_items},), got {self.prices.shape}")
        self.continuation_factors = _normalize_factor_input(continuation_factors, n_items)
        self.n_samples = int(n_samples)
        self.max_candidates: int | None = (
            None if max_candidates is None or int(max_candidates) == 0 else int(max_candidates)
        )
        self.max_rollout_hours = int(max_rollout_hours)
        self.seed = int(seed)
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self.waste_aware = bool(waste_aware)
        self.pack_mode = pack_mode
        self.correlation_mode: CorrelationMode = correlation_mode
        self.use_analytic_when_exact = (
            bool(use_analytic_when_exact) if use_analytic is None else bool(use_analytic)
        )
        self._expected_due_rel_fn = expected_due_rel_fn
        self._hourly_by_decision = hourly_by_decision
        self._cum_by_decision: dict[int, F64] | None = None
        if hourly_by_decision is not None and not callable(hourly_by_decision):
            self._cum_by_decision = {
                int(k): _cum_from_hourly(np.asarray(v, dtype=np.float64))
                for k, v in hourly_by_decision.items()
            }
        self._cum: F64 | None = None
        self.analytic_evals = 0
        self.crn_evals = 0

        if hourly_forecast is not None:
            padded = _pad_hourly_with_tail(
                hourly_forecast, tail_mean_168, day_of_week_start, n_items
            )
            self._cum = _cum_from_hourly(padded)

        if isinstance(overdispersion, OverdispersionModel):
            if overdispersion.item_phi.shape != (n_items,):
                raise ValueError(
                    f"overdispersion.item_phi shape {overdispersion.item_phi.shape} != ({n_items},)"
                )
            self.item_phi = np.maximum(overdispersion.item_phi.copy(), 0.0)
            resolved_rho = overdispersion.daily_ar1_rho if ar1_rho is None else float(ar1_rho)
        elif isinstance(overdispersion, (int, float)):
            self.item_phi = np.full(n_items, max(0.0, float(overdispersion)), dtype=np.float64)
            resolved_rho = 0.0 if ar1_rho is None else float(ar1_rho)
        else:
            phi_arr = np.asarray(overdispersion, dtype=np.float64)
            if phi_arr.shape != (n_items,):
                raise ValueError(f"overdispersion shape {phi_arr.shape} != ({n_items},)")
            self.item_phi = np.maximum(phi_arr.copy(), 0.0)
            resolved_rho = 0.0 if ar1_rho is None else float(ar1_rho)
        self.ar1_rho = min(max(float(resolved_rho), _MIN_AR1_RHO), _MAX_AR1_RHO)

        # Precompute deterministic stratified Gamma mixing multipliers per unique phi.
        self._gamma_mult_cache: dict[float, F64] = {}
        for phi_val in np.unique(self.item_phi):
            key = float(phi_val)
            self._gamma_mult_cache[key] = _stratified_gamma_multipliers(key, self.n_samples)

        self._rng = np.random.default_rng(self.seed)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours = self._sim_start_offset
        self._rng = np.random.default_rng(self.seed)
        self.analytic_evals = 0
        self.crn_evals = 0
        self.last_decision_meta = None

    def _window_cum_and_start(self, obs: V2Observation) -> tuple[F64, int]:
        hour = self._elapsed_hours
        if self._cum is not None:
            return self._cum, hour
        if self._cum_by_decision is not None:
            if hour not in self._cum_by_decision:
                raise KeyError(f"no pre-issued causal forecast for decision hour {hour}")
            return self._cum_by_decision[hour], 0
        assert self._hourly_by_decision is not None
        assert callable(self._hourly_by_decision)
        local = np.asarray(self._hourly_by_decision(hour, obs), dtype=np.float64)
        if local.ndim != 2 or local.shape[1] != self._n_items:
            raise ValueError(
                f"decision forecast at hour {hour} must have shape (W, {self._n_items}), "
                f"got {local.shape}"
            )
        return _cum_from_hourly(local), 0

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        deciding = np.asarray(obs.deciding, dtype=bool)
        hours = np.where(deciding, self.protection[:, obs.hour_of_day], 0)
        if bool((hours[deciding] < 0).any()):
            raise ValueError("a deciding item has no protection interval at this hour")

        cum, start_c = self._window_cum_and_start(obs)
        max_t = int(cum.shape[0]) - 1
        start_c = min(max(start_c, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu_prot: F64 = cum[end_idx, self._items] - cum[start_c, self._items]
        factor_now = self.continuation_factors[:, obs.hour_of_day // 4]
        target_b1 = np.where(deciding, np.ceil(factor_now * mu_prot).astype(np.int64), 0)
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        outdating = (
            expected_outdating_from_cum(cum, start_c, obs.on_hand, obs.hours_to_expiry)
            if self.waste_aware
            else np.zeros(self._n_items, dtype=np.float64)
        )
        raw_b1 = (
            np.maximum(0, np.ceil(target_b1 - position + outdating)).astype(np.int64)
            if self.waste_aware
            else np.maximum(0, target_b1 - position).astype(np.int64)
        )
        cp_all = np.asarray(obs.case_pack, dtype=np.int64)
        dq_ok = np.asarray(obs.data_quality_ok, dtype=bool)
        used_fallback = deciding & (~dq_ok)
        if bool(used_fallback.any()):
            logger.warning(
                "B-Opt safe fallback triggered: data_quality_ok=False for %d deciding item(s)",
                int(used_fallback.sum()),
            )
        proj_b1 = np.where(
            deciding,
            project_to_case_pack(raw_b1, cp_all, mode=self.pack_mode),
            0,
        ).astype(np.int64)

        chosen = np.zeros(self._n_items, dtype=np.int64)
        raw_out = np.zeros(self._n_items, dtype=np.int64)

        for raw_i in np.nonzero(deciding)[0]:
            i = int(raw_i)
            if bool(used_fallback[i]):
                chosen[i] = 0
                raw_out[i] = 0
                continue
            sup_i = int(self.item_supplier[i])
            spec = self.suppliers[sup_i]
            lead = spec.lead_time_hours
            sl_i = int(self.shelf_life_hours[i])
            prot_i = int(hours[i])
            cp_i = int(cp_all[i])
            q_b1_i = int(proj_b1[i])
            mu_i = float(mu_prot[i])

            phi_i = float(self.item_phi[i])
            cands = _candidate_order_grid(q_b1_i, cp_i, mu_i, self.max_candidates, phi=phi_i)

            horizon_h = min(self.max_rollout_hours, prot_i + sl_i + HOURS_PER_DAY)
            horizon_h = max(horizon_h, lead + sl_i + 1)
            # Collect live FIFO batches strictly oldest-first.
            live_mask = obs.on_hand[i] > 0
            init_qty = np.asarray(obs.on_hand[i, live_mask], dtype=np.int64)
            init_hte = np.maximum(np.asarray(obs.hours_to_expiry[i, live_mask], dtype=np.int64), 0)

            open_qty_init: list[int] = []
            open_due_init: list[int] = []
            for s_slot in range(OPEN_ORDER_SLOTS):
                oq = int(obs.open_qty[i, s_slot])
                if oq <= 0:
                    continue
                age = int(obs.open_age_hours[i, s_slot])
                custom_due = (
                    self._expected_due_rel_fn(i, s_slot, age, lead)
                    if self._expected_due_rel_fn is not None
                    else None
                )
                due_rel = (
                    max(1, int(custom_due))
                    if custom_due is not None
                    else max(1, lead - max(age, 0))
                )
                if due_rel <= horizon_h:
                    open_qty_init.append(oq)
                    open_due_init.append(due_rel)

            events, future_cutoffs = _build_supplier_event_grid(
                spec,
                obs.hour_of_day,
                init_hte,
                open_due_init,
                sl_i,
                horizon_h,
                split_days=(self.correlation_mode != "shared_rollout"),
            )
            cum_item = cum[:, i]
            if start_c + events[-1] > max_t:
                raise ValueError(
                    f"forecast horizon too short for B-Opt item {i} "
                    f"at elapsed={self._elapsed_hours}: "
                    f"need {start_c + events[-1]}h, have {max_t}h (no silent zero-demand clamp)"
                )

            use_shared_analytic = self.use_analytic_when_exact and _can_use_analytic_single_period(
                lead_time=lead,
                shelf_life=sl_i,
                init_qty=init_qty,
                init_hte=init_hte,
                open_due_init=open_due_init,
                future_cutoffs=future_cutoffs,
                ar1_rho=self.ar1_rho,
                correlation_mode=self.correlation_mode,
            )
            use_indep_fft = (
                self.use_analytic_when_exact
                and self.correlation_mode == "independent_daily"
                and _can_use_exact_independent_daily_fft(
                    lead_time=lead,
                    shelf_life=sl_i,
                    init_qty=init_qty,
                    init_hte=init_hte,
                    open_due_init=open_due_init,
                    future_cutoffs=future_cutoffs,
                    ar1_rho=self.ar1_rho,
                )
            )
            if use_shared_analytic or use_indep_fft:
                s_arr = start_c + lead
                e_arr = s_arr + sl_i
                if e_arr > max_t:
                    raise ValueError(
                        f"forecast horizon too short for analytic B-Opt item {i}: "
                        f"need {e_arr}h, have {max_t}h"
                    )
                mu_life = max(0.0, float(cum_item[e_arr] - cum_item[s_arr]))
                # Never silently drop live carryover or co-arriving open orders.
                carryover_live = (
                    int(init_qty[init_hte == sl_i].sum())
                    if lead == 0
                    else int(init_qty[init_hte > lead].sum())
                )
                co_arriving = sum(
                    oq for oq, od in zip(open_qty_init, open_due_init, strict=True) if od == lead
                )
                init_at_arr = carryover_live + co_arriving
                std_life = math.sqrt(max(mu_life + phi_i * (mu_life**2), 1.0))
                cp_step = max(1, cp_i)
                hi_exact = max(
                    q_b1_i + 2 * cp_step,
                    int(math.ceil((mu_life + 4.0 * std_life) / cp_step)) * cp_step,
                )
                cands = np.arange(0, hi_exact + cp_step, cp_step, dtype=np.int64)
                day_mus_life: list[float] | None = None
                if use_indep_fft:
                    day_mus_life = []
                    cur_h = lead
                    while cur_h < lead + sl_i:
                        hod_cur = (obs.hour_of_day + cur_h) % HOURS_PER_DAY
                        nxt_h = min(lead + sl_i, cur_h + (HOURS_PER_DAY - hod_cur))
                        day_mus_life.append(
                            max(0.0, float(cum_item[start_c + nxt_h] - cum_item[start_c + cur_h]))
                        )
                        cur_h = nxt_h
                cand_costs = _analytic_single_period_costs(
                    candidates=cands,
                    mu_life=mu_life,
                    phi=phi_i,
                    shelf_life=sl_i,
                    init_stock_at_arrival=init_at_arr,
                    price=float(self.prices[i]),
                    weights=self.weights,
                    day_mus=day_mus_life,
                    correlation_mode=("independent_daily" if use_indep_fft else "shared_rollout"),
                )
                self.analytic_evals += 1
            else:
                cont_targets: dict[int, int] = {}
                for rel_h in future_cutoffs:
                    hod_f = (obs.hour_of_day + rel_h) % HOURS_PER_DAY
                    prot_f = int(self.protection[i, hod_f])
                    s_idx = start_c + rel_h
                    e_idx = s_idx + prot_f
                    if e_idx > max_t:
                        raise ValueError(
                            f"forecast horizon too short for continuation item {i} "
                            f"at rel_h={rel_h}: need {e_idx}h, have {max_t}h"
                        )
                    mu_f = max(0.0, float(cum_item[e_idx] - cum_item[s_idx]))
                    fac_f = float(self.continuation_factors[i, hod_f // 4])
                    cont_targets[rel_h] = int(math.ceil(fac_f * mu_f))

                n_iv = len(events) - 1
                day_ids = [(obs.hour_of_day + events[iv]) // HOURS_PER_DAY for iv in range(n_iv)]
                max_day = max(day_ids) if day_ids else 0
                daily_mult = _sample_daily_gamma_multipliers(
                    rng=None,
                    n_days=max_day + 1,
                    n_samples=self.n_samples,
                    phi=phi_i,
                    gamma_mult=self._gamma_mult_cache[phi_i],
                    correlation_mode=self.correlation_mode,
                    ar1_rho=self.ar1_rho,
                    seed=self.seed,
                    item_idx=i,
                    elapsed_hour=self._elapsed_hours,
                )
                demand_paths = np.zeros((self.n_samples, n_iv), dtype=np.int64)
                seed_u = int(self.seed) & ((1 << 64) - 1)
                slot_base = (int(self._elapsed_hours) & 0x3FFF) * 1024
                slots_vec = slot_base + (np.arange(self.n_samples, dtype=np.int64) & 0x3FF)
                fallback_rng: np.random.Generator | None = None
                for iv in range(n_iv):
                    e0 = start_c + events[iv]
                    e1 = start_c + events[iv + 1]
                    mu_iv = max(0.0, float(cum_item[e1] - cum_item[e0]))
                    if mu_iv > 0.0:
                        rates = np.maximum(mu_iv * daily_mult[:, day_ids[iv]], 0.0)
                        if (
                            float(rates.max()) <= min(40.0, _POISSON_INV_MAX_MEAN)
                            and iv < 128
                            and self.n_samples <= 1024
                        ):
                            u_p = uniforms(
                                seed_u, Purpose.DEMAND, i & 0xFFFFF, slots_vec, 128 + iv
                            )
                            demand_paths[:, iv] = poisson_inverse(u_p, rates)
                        else:
                            if fallback_rng is None:
                                fallback_rng = np.random.default_rng(
                                    [self.seed, i, self._elapsed_hours]
                                )
                            demand_paths[:, iv] = fallback_rng.poisson(rates)

                cand_costs = _simulate_item_candidates_crn(
                    candidates=cands,
                    demand_paths=demand_paths,
                    events=events,
                    future_cutoffs=future_cutoffs,
                    lead_time=lead,
                    shelf_life=sl_i,
                    init_qty=init_qty,
                    init_hte=init_hte,
                    open_qty_init=open_qty_init,
                    open_due_init=open_due_init,
                    cont_target_by_cutoff=cont_targets,
                    cum_item=cum_item,
                    start_c=start_c,
                    case_pack=cp_i,
                    pack_mode=self.pack_mode,
                    waste_aware=self.waste_aware,
                    price=float(self.prices[i]),
                    weights=self.weights,
                )
                self.crn_evals += 1
            min_cost = float(cand_costs.min())
            b1_matches = np.nonzero(cands == q_b1_i)[0]
            if b1_matches.size > 0 and float(cand_costs[int(b1_matches[0])]) <= min_cost + 1e-12:
                best_q = q_b1_i
            else:
                best_idx = int(np.argmin(cand_costs))
                best_q = int(cands[best_idx])
            chosen[i] = best_q
            raw_out[i] = best_q

        self.last_decision_meta = {
            "raw_order": raw_out.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu_prot, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, factor_now * mu_prot, 0.0).astype(np.float64),
            "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
        }
        return chosen


# ---------------------------------------------------------------------------
# 2. Strict causal feature extraction
# ---------------------------------------------------------------------------


def extract_decision_features(
    obs: V2Observation,
    *,
    deciding: BoolArr,
    mu_window: F64,
    mu_daily_item: F64,
    expected_outdating: F64,
    shelf_life_hours: I64,
    lead_time_hours: I64,
    recent_soldout_frac: F64,
    quantile_ratios: Mapping[str, F64] | None = None,
    covariate_mode: CovariateMode = "history_only",
) -> F64:
    """Build strictly causal feature matrix of shape ``(I, d_in)`` for deciding items.

    Never reads ``day_index``, horizon, absolute clock, or weather. Reads
    ``discount_p0`` / ``activity_p0`` ONLY when
    ``covariate_mode == "promo_known_hypothetical"``.
    """
    n_items = int(deciding.shape[0])
    feature_names = _feature_names_for_mode(covariate_mode)
    out = np.zeros((n_items, len(feature_names)), dtype=np.float64)
    if not bool(deciding.any()):
        return out

    mu_w = np.maximum(np.asarray(mu_window, dtype=np.float64), 0.0)
    mu_d = np.maximum(np.asarray(mu_daily_item, dtype=np.float64), 0.0)
    denom_mu = np.maximum(mu_w, 1.0)
    if quantile_ratios is not None:
        q30_r = np.asarray(quantile_ratios.get("q30", np.ones(n_items)), dtype=np.float64)
        q50_r = np.asarray(quantile_ratios.get("q50", np.ones(n_items)), dtype=np.float64)
        q90_r = np.asarray(quantile_ratios.get("q90", np.ones(n_items)), dtype=np.float64)
        spread_90_50 = (mu_w * (q90_r - q50_r)) / denom_mu
        spread_50_30 = (mu_w * (q50_r - q30_r)) / denom_mu
    else:
        spread_90_50 = np.zeros(n_items, dtype=np.float64)
        spread_50_30 = np.zeros(n_items, dtype=np.float64)

    oh = obs.on_hand.astype(np.float64)
    hte = obs.hours_to_expiry
    on_hand_tot = oh.sum(axis=-1)
    on_order_tot = obs.open_qty.sum(axis=-1).astype(np.float64)
    ip_tot = on_hand_tot + on_order_tot
    denom_oh = np.maximum(on_hand_tot, 1.0)

    lt = np.asarray(lead_time_hours, dtype=np.float64)
    sl_h = np.asarray(shelf_life_hours, dtype=np.float64)
    sl_d = sl_h / float(HOURS_PER_DAY)
    cp = obs.case_pack.astype(np.float64)

    exp_soon = np.where((oh > 0.0) & (hte >= 0) & (hte <= lt[:, None] + 24.0), oh, 0.0).sum(axis=-1)
    exp_next = np.where((oh > 0.0) & (hte >= 0) & (hte <= lt[:, None]), oh, 0.0).sum(axis=-1)

    angle = 2.0 * math.pi * float(obs.day_of_week) / 7.0
    dow_sin = math.sin(angle)
    dow_cos = math.cos(angle)
    hod_norm = float(obs.hour_of_day) / float(HOURS_PER_DAY)

    out[:, 0] = np.log1p(mu_w)
    out[:, 1] = np.log1p(mu_d)
    out[:, 2] = np.clip(spread_90_50, -10.0, 20.0)
    out[:, 3] = np.clip(spread_50_30, -10.0, 20.0)
    out[:, 4] = np.clip(on_hand_tot / denom_mu, 0.0, 50.0)
    out[:, 5] = np.clip(on_order_tot / denom_mu, 0.0, 50.0)
    out[:, 6] = np.clip(ip_tot / denom_mu, 0.0, 50.0)
    out[:, 7] = np.clip(exp_soon / denom_oh, 0.0, 1.0)
    out[:, 8] = np.clip(exp_next / denom_oh, 0.0, 1.0)
    out[:, 9] = sl_d / 5.0
    out[:, 10] = lt / 12.0
    out[:, 11] = np.clip(cp / np.maximum(mu_d * sl_d, 0.1), 0.0, 50.0)
    out[:, 12] = np.log1p(cp)
    out[:, 13] = dow_sin
    out[:, 14] = dow_cos
    out[:, 15] = hod_norm
    out[:, 16] = np.clip(np.asarray(recent_soldout_frac, dtype=np.float64), 0.0, 1.0)
    out[:, 17] = np.clip(np.asarray(expected_outdating, dtype=np.float64) / denom_mu, 0.0, 50.0)

    if covariate_mode == "promo_known_hypothetical":
        cov = obs.covariates
        if cov is None or "discount_p0" not in cov or "activity_p0" not in cov:
            missing = [
                k
                for k in ("discount_p0", "activity_p0")
                if cov is None or k not in cov
            ]
            raise ValueError(
                f"covariate_mode='promo_known_hypothetical' requires covariates {missing}; "
                "refusing to silently fill discount=1.0 / activity=0.0"
            )
        out[:, 18] = np.clip(np.asarray(cov["discount_p0"], dtype=np.float64), 0.0, 5.0)
        out[:, 19] = np.clip(np.asarray(cov["activity_p0"], dtype=np.float64), 0.0, 5.0)

    out = np.where(np.isfinite(out), out, 0.0)
    return out


# ---------------------------------------------------------------------------
# 3. Counterfactual train-only incremental-cost rollout simulator
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class CounterfactualDataset:
    """Train-only paired-CRN counterfactual cost-to-go dataset for ``C-Residual``."""

    features: F64
    costs: F64
    regrets: F64
    decision_hours: I64
    item_indices: I64
    alpha_grid: tuple[float, ...]
    feature_names: tuple[str, ...]
    covariate_mode: CovariateMode
    rollout_hours: int
    fit_start_hour: int
    train_end_hour: int
    max_incremental_sum_err: float


@dataclasses.dataclass
class _CapturedCutoff:
    hour: int
    hour_of_day: int
    item_indices: I64
    features: F64
    on_hand: I64
    hours_to_expiry: I64
    open_qty: I64
    open_age_hours: I64
    mu_window: F64
    outdating: F64
    b1_factor: F64
    data_quality_ok: BoolArr
    case_pack: I64


def _update_soldout_ema_state(
    obs: V2Observation,
    *,
    zero_ema: F64,
    prev_oh: I64,
    prev_qty: I64 | None,
    prev_hte: I64 | None,
    has_prev: bool,
) -> tuple[F64, I64, I64, I64]:
    """Update causal sold-out EMA distinguishing true stockouts from expiry-to-zero.

    Bounds ``expired_est`` by ``max(0, prev_oh - sold_tot)`` so expiring units
    already sold under FIFO are never double-subtracted, and aligns the
    ``receipts`` slice strictly to ``sales``'s ``dt``-hour window (dropping the
    trailing receipt row belonging to the decision hour itself, which has not
    yet been exposed to sales).
    """
    oh_tot = obs.on_hand.sum(axis=-1)
    if has_prev and prev_qty is not None and prev_hte is not None:
        dt = int(obs.sales.shape[0])
        sold_tot = obs.sales.sum(axis=0)
        # obs.receipts spans [prev_decision, cur_decision] (dt + 1 rows); align to sales's dt rows.
        rec_slice = obs.receipts[:dt] if obs.receipts.shape[0] > dt else obs.receipts
        rec_tot = rec_slice.sum(axis=0)
        # Units from prior snapshot whose remaining shelf life elapsed in (0, dt].
        exp_mask = (prev_qty > 0) & (prev_hte >= 0) & (prev_hte <= dt)
        raw_expired = np.where(exp_mask, prev_qty, 0).sum(axis=-1)
        # FIFO consumes expiring batches first, so at most max(0, prev_oh - sold_tot) could expire.
        expired_est = np.minimum(raw_expired, np.maximum(prev_oh - sold_tot, 0))
        non_expired_avail = np.maximum(prev_oh - expired_est, 0) + rec_tot
        # Depleted by sales iff sales consumed all non-expired available supply > 0.
        depleted_by_sales = (non_expired_avail > 0) & (sold_tot >= non_expired_avail)
        # Exclude pure expiry-to-zero (sold_tot == 0) from stockout signal.
        hit_zero = (sold_tot > 0) & depleted_by_sales
    else:
        hit_zero = np.zeros(oh_tot.shape, dtype=bool)
    new_ema = (1.0 - _ZERO_STOCK_EMA_ALPHA) * zero_ema + (
        _ZERO_STOCK_EMA_ALPHA * hit_zero.astype(np.float64)
    )
    return (
        new_ema,
        oh_tot.copy(),
        np.asarray(obs.on_hand, dtype=np.int64).copy(),
        np.asarray(obs.hours_to_expiry, dtype=np.int64).copy(),
    )


class _SnapshotRecorderPolicy:
    """Wraps ``WasteAwareForecastPolicy`` (B1) to capture train states without altering orders."""

    def __init__(
        self,
        inner: WasteAwareForecastPolicy,
        *,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        shelf_life_hours: I64,
        quantile_ratios: Mapping[str, F64] | None,
        covariate_mode: CovariateMode,
        fit_start_hour: int,
        last_decision_hour: int,
    ) -> None:
        self.inner = inner
        self.suppliers = tuple(suppliers)
        self.item_supplier = np.asarray(item_supplier, dtype=np.int64)
        self.shelf_life_hours = np.asarray(shelf_life_hours, dtype=np.int64)
        self.lead_times = np.array(
            [self.suppliers[int(s)].lead_time_hours for s in self.item_supplier],
            dtype=np.int64,
        )
        self.quantile_ratios = quantile_ratios
        self.covariate_mode = covariate_mode
        self.fit_start_hour = int(fit_start_hour)
        self.last_decision_hour = int(last_decision_hour)
        self._elapsed = 0
        self._zero_ema = np.zeros(self.item_supplier.shape[0], dtype=np.float64)
        self._prev_oh = np.zeros(self.item_supplier.shape[0], dtype=np.int64)
        self._prev_qty: I64 | None = None
        self._prev_hte: I64 | None = None
        self._has_prev = False
        self.snapshots: list[_CapturedCutoff] = []
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        self.inner.start(n_items)
        self._elapsed = 0
        self._zero_ema = np.zeros(n_items, dtype=np.float64)
        self._prev_oh = np.zeros(n_items, dtype=np.int64)
        self._prev_qty = None
        self._prev_hte = None
        self._has_prev = False
        self.snapshots = []
        self.last_decision_meta = None

    def _update_soldout_ema(self, obs: V2Observation) -> F64:
        self._zero_ema, self._prev_oh, self._prev_qty, self._prev_hte = _update_soldout_ema_state(
            obs,
            zero_ema=self._zero_ema,
            prev_oh=self._prev_oh,
            prev_qty=self._prev_qty,
            prev_hte=self._prev_hte,
            has_prev=self._has_prev,
        )
        self._has_prev = True
        return self._zero_ema

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed += int(obs.sales.shape[0])
        hour = self._elapsed
        ema = self._update_soldout_ema(obs)
        orders = self.inner.decide(obs)
        meta = self.inner.last_decision_meta
        self.last_decision_meta = meta
        if (
            meta is not None
            and self.fit_start_hour <= hour <= self.last_decision_hour
            and bool(obs.deciding.any())
        ):
            deciding = np.asarray(obs.deciding, dtype=bool)
            mu_w = np.asarray(meta["forecast_mu"], dtype=np.float64)
            outd = np.asarray(meta["expected_outdating"], dtype=np.float64)
            cum, start_c = self.inner._window_cum_and_start(obs)
            max_t = int(cum.shape[0]) - 1
            s_c = min(max(start_c, 0), max_t)
            e_24 = min(s_c + HOURS_PER_DAY, max_t)
            mu_d = np.maximum(cum[e_24, :] - cum[s_c, :], 0.0)
            feats = extract_decision_features(
                obs,
                deciding=deciding,
                mu_window=mu_w,
                mu_daily_item=mu_d,
                expected_outdating=outd,
                shelf_life_hours=self.shelf_life_hours,
                lead_time_hours=self.lead_times,
                recent_soldout_frac=ema,
                quantile_ratios=self.quantile_ratios,
                covariate_mode=self.covariate_mode,
            )
            idxs = np.nonzero(deciding)[0].astype(np.int64)
            self.snapshots.append(
                _CapturedCutoff(
                    hour=hour,
                    hour_of_day=obs.hour_of_day,
                    item_indices=idxs,
                    features=feats[idxs].copy(),
                    on_hand=np.asarray(obs.on_hand[idxs], dtype=np.int64).copy(),
                    hours_to_expiry=np.asarray(obs.hours_to_expiry[idxs], dtype=np.int64).copy(),
                    open_qty=np.asarray(obs.open_qty[idxs], dtype=np.int64).copy(),
                    open_age_hours=np.asarray(obs.open_age_hours[idxs], dtype=np.int64).copy(),
                    mu_window=mu_w[idxs].copy(),
                    outdating=outd[idxs].copy(),
                    b1_factor=self.inner.factors[idxs, obs.hour_of_day // 4].copy(),
                    data_quality_ok=np.asarray(obs.data_quality_ok[idxs], dtype=bool).copy(),
                    case_pack=np.asarray(obs.case_pack[idxs], dtype=np.int64).copy(),
                )
            )
        return orders


def _rollout_alpha_order(
    *,
    alpha: float,
    b1_factor: F64,
    mu_window: F64,
    position: I64,
    outdating: F64,
    data_quality_ok: BoolArr,
    case_pack: I64,
    waste_aware: bool,
    pack_mode: str,
) -> I64:
    """Apply bounded multiplier ``alpha`` to ``B1``'s target order-up-to level.

    Guarantees exact IEEE-754 parity with ``WasteAwareForecastPolicy`` when ``alpha == 1.0``.
    """
    scaled = b1_factor * mu_window if alpha == 1.0 else alpha * (b1_factor * mu_window)
    target = np.ceil(scaled).astype(np.int64)
    if waste_aware:
        raw = np.maximum(0, np.ceil(target - position + outdating)).astype(np.int64)
    else:
        raw = np.maximum(0, target - position).astype(np.int64)
    safe_raw = np.where(data_quality_ok, raw, 0).astype(np.int64)
    return project_to_case_pack(safe_raw, case_pack, mode=pack_mode)


def _get_cum_for_hour(
    abs_h: int,
    *,
    cum_full: F64 | None,
    hourly_by_decision: Mapping[int, F64] | None,
    tail_mean_168: F64 | None,
    day_of_week_start: int,
    n_items: int,
    cache: dict[int, F64],
) -> tuple[F64, int]:
    if cum_full is not None:
        return cum_full, abs_h
    if hourly_by_decision is not None and abs_h in hourly_by_decision:
        if abs_h not in cache:
            cache[abs_h] = _cum_from_hourly(np.asarray(hourly_by_decision[abs_h], dtype=np.float64))
        return cache[abs_h], 0
    if tail_mean_168 is not None:
        start_wh = (day_of_week_start * HOURS_PER_DAY + abs_h) % HOURS_PER_WEEK
        if -1 - start_wh not in cache:
            idx = (start_wh + np.arange(2 * HOURS_PER_WEEK)) % HOURS_PER_WEEK
            cache[-1 - start_wh] = _cum_from_hourly(tail_mean_168[idx])
        return cache[-1 - start_wh], 0
    raise KeyError(f"no causal forecast available for train rollout hour {abs_h}")


def compute_counterfactual_action_costs(
    train_tape: ScenarioTape,
    *,
    initial_on_hand: I64,
    fit_start_hour: int,
    train_end_hour: int | None = None,
    rollout_hours: int | None = None,
    b1_factors: F64 | float = 1.0,
    hourly_forecast: F64 | None = None,
    hourly_by_decision: Mapping[int, F64] | None = None,
    tail_mean_168: F64 | None = None,
    quantile_ratios: Mapping[str, F64] | None = None,
    alpha_grid: Sequence[float] = DEFAULT_ALPHA_GRID,
    weights: Weights = PRIMARY,
    waste_aware: bool = True,
    pack_mode: str = "nearest",
    enforce_case_pack: bool = True,
    covariate_mode: CovariateMode | None = None,
    allow_truncated_rollout: bool = False,
    drain_tail: bool = False,
) -> CounterfactualDataset:
    """Compute exact train-only counterfactual costs ``C(s, alpha_j)`` with zero spillover.

    Requires ``rollout_hours >= max_lead_time + max_shelf_life + 24`` unless
    ``allow_truncated_rollout=True`` is explicitly passed (preventing the 96h
    horizon-cliff bias where waste of ``orders0`` falls past rollout end).
    When ``rollout_hours`` is ``None``, defaults to
    ``max(156, max_lead_time + max_shelf_life + 24)``.
    """
    if (hourly_forecast is None) == (hourly_by_decision is None):
        raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
    grid = tuple(float(a) for a in alpha_grid)
    if not grid:
        raise ValueError("alpha_grid must be non-empty")

    max_lead_time = max(spec.lead_time_hours for spec in train_tape.suppliers)
    max_shelf_life = int(np.asarray(train_tape.shelf_life_hours, dtype=np.int64).max())
    min_required_rollout = max_lead_time + max_shelf_life + HOURS_PER_DAY
    eff_rollout = (
        max(156, min_required_rollout) if rollout_hours is None else int(rollout_hours)
    )
    if eff_rollout < 1:
        raise ValueError(f"rollout_hours must be >= 1, got {eff_rollout}")
    if eff_rollout < min_required_rollout and not allow_truncated_rollout:
        raise ValueError(
            f"rollout_hours={eff_rollout} < max_lead_time + max_shelf_life + 24 "
            f"({min_required_rollout}); pass allow_truncated_rollout=True only for "
            "explicit truncation diagnostics"
        )
    drain_hours = (max_lead_time + max_shelf_life) if drain_tail else 0
    total_sim_hours = eff_rollout + drain_hours

    full_h, n_items = train_tape.demand.shape
    end_h = full_h if train_end_hour is None else int(train_end_hour)
    if not (0 <= fit_start_hour < end_h <= full_h):
        raise ValueError(
            f"invalid train window: fit_start_hour={fit_start_hour}, "
            f"train_end_hour={end_h}, tape_hours={full_h}"
        )
    last_decision_h = end_h - total_sim_hours
    if last_decision_h < fit_start_hour:
        raise ValueError(
            f"rollout_hours+drain_hours={total_sim_hours} exceeds train window "
            f"[{fit_start_hour}, {end_h})"
        )

    cov_mode: CovariateMode = (
        train_tape.covariate_mode if covariate_mode is None else covariate_mode
    )
    # Hard slice to [:end_h] so no future demand/data_quality_ok past train_end_hour is visible.
    demand_slice = np.array(train_tape.demand[:end_h], dtype=np.int64, copy=True)
    dq_slice = np.array(train_tape.data_quality_ok[:end_h], dtype=bool, copy=True)
    shelf = np.asarray(train_tape.shelf_life_hours, dtype=np.int64)
    item_sup = np.asarray(train_tape.item_supplier, dtype=np.int64)
    sup_leads = np.array([spec.lead_time_hours for spec in train_tape.suppliers], dtype=np.int64)
    prices = np.asarray(train_tape.prices, dtype=np.float64)
    factors_mat = _normalize_factor_input(b1_factors, n_items)
    protection = protection_hours_table(train_tape.suppliers, item_sup)
    cutoffs = {j: set(spec.cutoff_hours) for j, spec in enumerate(train_tape.suppliers)}

    # Build strict train-only B1 policy for state generation.
    b1_policy = WasteAwareForecastPolicy(
        train_tape.suppliers,
        item_sup,
        hourly_forecast=(hourly_forecast[:end_h] if hourly_forecast is not None else None),
        hourly_by_decision=(
            {k: v for k, v in hourly_by_decision.items() if k < end_h}
            if hourly_by_decision is not None
            else None
        ),
        factors=factors_mat,
        waste_aware=waste_aware,
        pack_mode=pack_mode,
        tail_mean_168=tail_mean_168,
        day_of_week_start=train_tape.day_of_week_start,
    )
    recorder = _SnapshotRecorderPolicy(
        b1_policy,
        suppliers=train_tape.suppliers,
        item_supplier=item_sup,
        shelf_life_hours=shelf,
        quantile_ratios=quantile_ratios,
        covariate_mode=cov_mode,
        fit_start_hour=fit_start_hour,
        last_decision_hour=last_decision_h,
    )

    # Truncated view of train_tape (demand length must be multiple of 24 for ScenarioTape).
    n_train_days = end_h // HOURS_PER_DAY
    if end_h % HOURS_PER_DAY != 0:
        raise ValueError(f"train_end_hour={end_h} must be a multiple of 24")
    from synapse_replenishment.tape import ScenarioTape as _Tape

    strict_train_tape = _Tape(
        name=f"{train_tape.name}:strict_train",
        demand=demand_slice,
        shelf_life_hours=shelf,
        suppliers=train_tape.suppliers,
        item_supplier=item_sup,
        case_pack=train_tape.case_pack,
        item_names=train_tape.item_names,
        store_ids=train_tape.store_ids,
        prices=prices,
        arrival_override=train_tape.arrival_override,
        data_quality_ok=dq_slice,
        day_of_week_start=train_tape.day_of_week_start,
        known_dow=train_tape.known_dow[:n_train_days],
        known_holiday=(
            train_tape.known_holiday[:n_train_days]
            if train_tape.known_holiday is not None
            else None
        ),
        known_discount=(
            train_tape.known_discount[:n_train_days]
            if train_tape.known_discount is not None
            else None
        ),
        known_activity=(
            train_tape.known_activity[:n_train_days]
            if train_tape.known_activity is not None
            else None
        ),
        censoring_mode=train_tape.censoring_mode,
        covariate_mode=train_tape.covariate_mode,
        stockout_flags=(
            train_tape.stockout_flags[:end_h]
            if train_tape.stockout_flags is not None
            else None
        ),
        censored_mask=(
            train_tape.censored_mask[:end_h]
            if train_tape.censored_mask is not None
            else None
        ),
        use_by_metadata=train_tape.use_by_metadata,
    )
    run_tape(
        strict_train_tape,
        recorder,
        measured_start_hour=fit_start_hour,
        initial_on_hand=initial_on_hand,
        config=V2Config(enforce_case_pack=enforce_case_pack, record_decisions=False),
    )

    if not recorder.snapshots:
        raise ValueError("no train decision cutoffs fit inside rollout window")

    cum_full: F64 | None = None
    if hourly_forecast is not None:
        padded = _pad_hourly_with_tail(
            hourly_forecast[:end_h], tail_mean_168, train_tape.day_of_week_start, n_items
        )
        cum_full = _cum_from_hourly(padded)
    cum_cache: dict[int, F64] = {}

    deliveries_max = max(len(s.delivery_hours) for s in train_tape.suppliers)
    longest_life = int(shelf.max())
    n_slots = deliveries_max * (math.ceil(longest_life / HOURS_PER_DAY) + 1) + 4
    n_alphas = len(grid)

    all_feats: list[F64] = []
    all_costs: list[F64] = []
    all_hours: list[I64] = []
    all_items: list[I64] = []
    max_sum_err = 0.0

    for snap in recorder.snapshots:
        t0 = snap.hour
        if t0 < fit_start_hour or t0 + total_sim_hours > end_h:
            raise AssertionError(
                f"train rollout spillover: t={t0}, sim_hours={total_sim_hours}, end={end_h}"
            )
        m_items = int(snap.item_indices.shape[0])
        n_trajs = m_items * n_alphas
        traj_rows = np.arange(n_trajs, dtype=np.int64)
        traj_items = np.tile(snap.item_indices, n_alphas)
        traj_sups = item_sup[traj_items]
        traj_shelf = shelf[traj_items]
        traj_cp = np.tile(snap.case_pack, n_alphas)
        traj_prices = prices[traj_items]

        # Replicate live FIFO batches in a fixed ring buffer (compacted oldest-first).
        qty = np.zeros((n_trajs, n_slots), dtype=np.int64)
        exp = np.full((n_trajs, n_slots), _NO_EXPIRY, dtype=np.int64)
        head = np.zeros(n_trajs, dtype=np.int64)
        batches = np.zeros(n_trajs, dtype=np.int64)
        oh_cur = np.zeros(n_trajs, dtype=np.int64)
        for r in range(m_items):
            live_mask = snap.on_hand[r] > 0
            n_live = int(live_mask.sum())
            if n_live == 0:
                continue
            rows = r + np.arange(n_alphas) * m_items
            live_q = snap.on_hand[r, live_mask]
            live_e = t0 + snap.hours_to_expiry[r, live_mask]
            qty[rows, :n_live] = live_q[None, :]
            exp[rows, :n_live] = live_e[None, :]
            batches[rows] = n_live
            oh_cur[rows] = int(live_q.sum())
        active = int(batches.max()) if n_trajs > 0 else 0

        # Reconstruct open orders and arrival schedule strictly within [t0, t0 + total_sim_hours).
        arrivals = np.zeros((n_trajs, total_sim_hours), dtype=np.int64)
        open_qty = np.zeros((n_trajs, OPEN_ORDER_SLOTS), dtype=np.int64)
        open_due = np.full((n_trajs, OPEN_ORDER_SLOTS), -1, dtype=np.int64)
        base_oq = snap.open_qty
        base_age = snap.open_age_hours
        for r in range(m_items):
            sup_r = int(item_sup[int(snap.item_indices[r])])
            for s_slot in range(OPEN_ORDER_SLOTS):
                oq_val = int(base_oq[r, s_slot])
                if oq_val <= 0:
                    continue
                placed_h = t0 - max(int(base_age[r, s_slot]), 0)
                due_h = _resolve_nominal_due(
                    train_tape.suppliers, train_tape.arrival_override, sup_r, placed_h
                )
                if due_h <= t0:
                    due_h = t0 + 1
                rows = r + np.arange(n_alphas) * m_items
                open_qty[rows, s_slot] = oq_val
                open_due[rows, s_slot] = due_h
                rel_due = due_h - t0
                if 0 <= rel_due < total_sim_hours:
                    arrivals[rows, rel_due] += oq_val

        # Compute initial t0 orders for every alpha_j in alpha_grid.
        pos0 = snap.on_hand.sum(axis=-1) + base_oq.sum(axis=-1)
        orders0 = np.empty(n_trajs, dtype=np.int64)
        for a_idx, alpha in enumerate(grid):
            s_row = a_idx * m_items
            e_row = s_row + m_items
            orders0[s_row:e_row] = _rollout_alpha_order(
                alpha=alpha,
                b1_factor=snap.b1_factor,
                mu_window=snap.mu_window,
                position=pos0,
                outdating=snap.outdating,
                data_quality_ok=snap.data_quality_ok,
                case_pack=snap.case_pack,
                waste_aware=waste_aware,
                pack_mode=pack_mode,
            )

        lost_tot = np.zeros(n_trajs, dtype=np.int64)
        waste_tot = np.zeros(n_trajs, dtype=np.int64)
        hold2_tot = np.zeros(n_trajs, dtype=np.int64)
        step_cost_sum = np.zeros(n_trajs, dtype=np.float64)
        has_override = train_tape.arrival_override is not None

        for rel_h in range(total_sim_hours):
            abs_h = t0 + rel_h
            # 1. Expiry (O(1) ring-buffer head pop, zero concatenation).
            waste_h = np.zeros(n_trajs, dtype=np.int64)
            while active > 0:
                front = (batches > 0) & (exp[traj_rows, head] <= abs_h)
                if not bool(front.any()):
                    break
                fi = np.nonzero(front)[0]
                fh = head[fi]
                w_qty = qty[fi, fh]
                waste_h[fi] += w_qty
                oh_cur[fi] -= w_qty
                qty[fi, fh] = 0
                exp[fi, fh] = _NO_EXPIRY
                head[fi] = (fh + 1) % n_slots
                batches[fi] -= 1
                active = int(batches.max())
            waste_tot += waste_h

            # 2. Receipts.
            landing = arrivals[:, rel_h]
            if bool(landing.any()):
                in_idx = np.nonzero(landing)[0]
                if bool((batches[in_idx] >= n_slots).any()):
                    raise ValueError("counterfactual rollout batch slot overflow")
                pos_b = (head[in_idx] + batches[in_idx]) % n_slots
                arr_vals = landing[in_idx]
                qty[in_idx, pos_b] = arr_vals
                exp[in_idx, pos_b] = abs_h + traj_shelf[in_idx]
                batches[in_idx] += 1
                oh_cur[in_idx] += arr_vals
                active = int(batches.max())
                due_now = open_due == abs_h
                open_qty = np.where(due_now, 0, open_qty)
                open_due = np.where(due_now, -1, open_due)

            # 3. Decision: forced alpha_j at rel_h == 0, B1 continuation incl. drain tail.
            placed = np.zeros(n_trajs, dtype=np.int64)
            if rel_h == 0:
                placed = orders0
            else:
                hod = abs_h % HOURS_PER_DAY
                dec_sups = [j for j, hrs in cutoffs.items() if hod in hrs]
                if dec_sups:
                    dec_mask = np.isin(traj_sups, dec_sups)
                    if bool(dec_mask.any()):
                        cum_h, start_h = _get_cum_for_hour(
                            abs_h,
                            cum_full=cum_full,
                            hourly_by_decision=hourly_by_decision,
                            tail_mean_168=tail_mean_168,
                            day_of_week_start=train_tape.day_of_week_start,
                            n_items=n_items,
                            cache=cum_cache,
                        )
                        max_t = int(cum_h.shape[0]) - 1
                        sc = min(max(start_h, 0), max_t)
                        sub_idx = np.nonzero(dec_mask)[0]
                        sub_items = traj_items[sub_idx]
                        prot_sub = protection[sub_items, hod]
                        end_sub = np.minimum(sc + prot_sub, max_t)
                        mu_sub = cum_h[end_sub, sub_items] - cum_h[sc, sub_items]
                        fac_sub = factors_mat[sub_items, hod // 4]
                        target_sub = np.ceil(fac_sub * mu_sub).astype(np.int64)
                        oh_sub = oh_cur[sub_idx]
                        oo_sub = open_qty[sub_idx].sum(axis=1)
                        ip_sub = oh_sub + oo_sub
                        if waste_aware and active > 0:
                            sub_head = head[sub_idx]
                            sub_bat = batches[sub_idx]
                            cons = np.zeros(sub_idx.shape[0], dtype=np.float64)
                            outd = np.zeros(sub_idx.shape[0], dtype=np.float64)
                            for b in range(active):
                                vb = b < sub_bat
                                cb = (sub_head + b) % n_slots
                                qb = np.where(vb, qty[sub_idx, cb], 0).astype(np.float64)
                                if not bool((qb > 0.0).any()):
                                    continue
                                eb = np.where(vb, np.maximum(exp[sub_idx, cb] - abs_h, 0), 0)
                                eb_idx = np.minimum(sc + eb, max_t)
                                dem_b = cum_h[eb_idx, sub_items] - cum_h[sc, sub_items]
                                used = np.minimum(qb, np.maximum(0.0, dem_b - cons))
                                cons += used
                                outd += qb - used
                            raw_sub = np.maximum(0, np.ceil(target_sub - ip_sub + outd)).astype(
                                np.int64
                            )
                        else:
                            raw_sub = np.maximum(0, target_sub - ip_sub).astype(np.int64)
                        dq_sub = dq_slice[abs_h, sub_items]
                        safe_sub = np.where(dq_sub, raw_sub, 0).astype(np.int64)
                        placed[sub_idx] = project_to_case_pack(
                            safe_sub, traj_cp[sub_idx], mode=pack_mode
                        )

            if bool((placed > 0).any()):
                put_idx = np.nonzero(placed > 0)[0]
                free = np.argmax(open_qty[put_idx] == 0, axis=1)
                if bool((open_qty[put_idx, free] != 0).any()):
                    raise ValueError("counterfactual rollout open-order slot overflow")
                put_vals = placed[put_idx]
                open_qty[put_idx, free] = put_vals
                if not has_override:
                    due_arr = abs_h + sup_leads[traj_sups[put_idx]]
                    open_due[put_idx, free] = due_arr
                    rel_due_arr = due_arr - t0
                    in_win = (rel_due_arr >= 0) & (rel_due_arr < total_sim_hours)
                    if bool(in_win.any()):
                        np.add.at(
                            arrivals,
                            (put_idx[in_win], rel_due_arr[in_win]),
                            put_vals[in_win],
                        )
                else:
                    for p_pos in range(put_idx.shape[0]):
                        row = int(put_idx[p_pos])
                        due_h = _resolve_nominal_due(
                            train_tape.suppliers,
                            train_tape.arrival_override,
                            int(traj_sups[row]),
                            abs_h,
                        )
                        open_due[row, int(free[p_pos])] = due_h
                        rel_due = due_h - t0
                        if 0 <= rel_due < total_sim_hours:
                            arrivals[row, rel_due] += int(placed[row])

            # 4. FIFO sales against realized train demand ONLY (abs_h < end_h).
            wanted = demand_slice[abs_h, traj_items]
            oh_start = oh_cur
            sold = np.minimum(wanted, oh_start)
            if active > 0 and bool((sold > 0).any()):
                offs = np.arange(active, dtype=np.int64)[None, :]
                ring_idx = (head[:, None] + offs) % n_slots
                valid = offs < batches[:, None]
                live_q = np.where(valid, qty[traj_rows[:, None], ring_idx], 0)
                before = np.cumsum(live_q, axis=1) - live_q
                take = np.clip(sold[:, None] - before, 0, live_q)
                qty[traj_rows[:, None], ring_idx] = np.where(
                    valid, live_q - take, qty[traj_rows[:, None], ring_idx]
                )
            oh_end = oh_start - sold
            oh_cur = oh_end
            lost_h = wanted - sold
            # 5. Trapezoid holding2.
            hold2_h = oh_start + oh_end
            lost_tot += lost_h
            hold2_tot += hold2_h
            # Incremental step cost for this hour (no cumulative double-counting!).
            step_cost_sum += traj_prices * (
                weights.lost_sale * lost_h.astype(np.float64)
                + weights.waste * waste_h.astype(np.float64)
                + weights.holding_per_h2 * hold2_h.astype(np.float64)
            )

        exact_tot = traj_prices * (
            weights.lost_sale * lost_tot.astype(np.float64)
            + weights.waste * waste_tot.astype(np.float64)
            + weights.holding_per_h2 * hold2_tot.astype(np.float64)
        )
        err = float(np.max(np.abs(step_cost_sum - exact_tot))) if n_trajs > 0 else 0.0
        if err > max_sum_err:
            max_sum_err = err
        if err > 1e-9:
            raise AssertionError(
                f"incremental step cost sum mismatch: max_err={err:.3e} > 1e-9 at hour {t0}"
            )

        cost_mat = step_cost_sum.reshape(n_alphas, m_items).T.copy()
        all_feats.append(snap.features)
        all_costs.append(cost_mat)
        all_hours.append(np.full(m_items, t0, dtype=np.int64))
        all_items.append(snap.item_indices)

    features = np.ascontiguousarray(np.concatenate(all_feats, axis=0), dtype=np.float64)
    costs = np.ascontiguousarray(np.concatenate(all_costs, axis=0), dtype=np.float64)
    regrets = np.ascontiguousarray(costs - costs.min(axis=1, keepdims=True), dtype=np.float64)
    decision_hours = np.ascontiguousarray(np.concatenate(all_hours, axis=0), dtype=np.int64)
    item_indices = np.ascontiguousarray(np.concatenate(all_items, axis=0), dtype=np.int64)

    return CounterfactualDataset(
        features=features,
        costs=costs,
        regrets=regrets,
        decision_hours=decision_hours,
        item_indices=item_indices,
        alpha_grid=grid,
        feature_names=_feature_names_for_mode(cov_mode),
        covariate_mode=cov_mode,
        rollout_hours=total_sim_hours,
        fit_start_hour=fit_start_hour,
        train_end_hour=end_h,
        max_incremental_sum_err=max_sum_err,
    )


# ---------------------------------------------------------------------------
# 4. PyTorch shared bounded residual MLP & DeepStockResidualPolicy
# ---------------------------------------------------------------------------


class ResidualPolicyNet(nn.Module):
    """Compact CPU-friendly shared MLP outputting logits over ``alpha_grid``."""

    def __init__(
        self,
        d_in: int,
        n_actions: int,
        *,
        hidden1: int = 64,
        hidden2: int = 32,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.d_in = int(d_in)
        self.n_actions = int(n_actions)
        self.hidden1 = int(hidden1)
        self.hidden2 = int(hidden2)
        self.dropout_rate = float(dropout)
        self.net = nn.Sequential(
            nn.Linear(self.d_in, self.hidden1),
            nn.LayerNorm(self.hidden1),
            nn.SiLU(),
            nn.Dropout(self.dropout_rate),
            nn.Linear(self.hidden1, self.hidden2),
            nn.LayerNorm(self.hidden2),
            nn.SiLU(),
            nn.Dropout(self.dropout_rate),
            nn.Linear(self.hidden2, self.n_actions),
        )
        # Initialize head small so initial policy starts close to neutral.
        final_layer = self.net[-1]
        if isinstance(final_layer, nn.Linear):
            nn.init.normal_(final_layer.weight, mean=0.0, std=0.01)
            nn.init.zeros_(final_layer.bias)

    def forward(self, x: Any) -> Any:
        return self.net(x)


class DeepStockResidualPolicy:
    """``C-Residual``: DeepStock-style bounded multiplier policy implementing ``V2Policy``.

    Setting ``force_null=True`` forces ``alpha == 1.00`` on every deciding item,
    guaranteeing exact bit-for-bit parity with ``WasteAwareForecastPolicy`` (``B1``).
    """

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        shelf_life_hours: I64,
        *,
        net: ResidualPolicyNet | None = None,
        feat_mean: F64 | None = None,
        feat_std: F64 | None = None,
        alpha_grid: Sequence[float] = DEFAULT_ALPHA_GRID,
        factors: F64 | float = 1.0,
        hourly_forecast: F64 | None = None,
        hourly_by_decision: Mapping[int, F64] | Callable[[int, V2Observation], F64] | None = None,
        quantile_ratios: Mapping[str, F64] | None = None,
        covariate_mode: CovariateMode = "history_only",
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
        force_null: bool = False,
    ) -> None:
        if (hourly_forecast is None) == (hourly_by_decision is None):
            raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
        grid = tuple(float(a) for a in alpha_grid)
        if not grid:
            raise ValueError("alpha_grid must be non-empty")
        null_matches = [idx for idx, a in enumerate(grid) if math.isclose(a, 1.0, abs_tol=1e-12)]
        if not null_matches:
            raise ValueError("alpha_grid must contain 1.00 for exact null-residual parity")
        if not force_null and (net is None or feat_mean is None or feat_std is None):
            raise ValueError("net, feat_mean, and feat_std are required unless force_null=True")

        sup_idx = np.asarray(item_supplier, dtype=np.int64)
        n_items = int(sup_idx.shape[0])
        sl = np.asarray(shelf_life_hours, dtype=np.int64)
        if sl.shape != (n_items,) or bool((sl < 1).any()):
            raise ValueError(f"shelf_life_hours must have shape ({n_items},) with values >= 1")

        self._n_items = n_items
        self._items = np.arange(n_items)
        self.suppliers = tuple(suppliers)
        self.item_supplier = sup_idx.copy()
        self.shelf_life_hours = sl.copy()
        self.lead_times = np.array(
            [self.suppliers[int(s)].lead_time_hours for s in self.item_supplier], dtype=np.int64
        )
        self.protection = protection_hours_table(self.suppliers, self.item_supplier)
        self.factors = _normalize_factor_input(factors, n_items)
        self.alpha_grid = grid
        self.alpha_arr = np.asarray(grid, dtype=np.float64)
        self.null_idx = int(null_matches[0])
        self.covariate_mode = covariate_mode
        self.force_null = bool(force_null)
        self.waste_aware = bool(waste_aware)
        self.pack_mode = pack_mode
        self.quantile_ratios = quantile_ratios
        self._sim_start_offset = int(sim_start_offset)
        self._elapsed_hours = int(sim_start_offset)
        self._hourly_by_decision = hourly_by_decision
        self._cum_by_decision: dict[int, F64] | None = None
        if hourly_by_decision is not None and not callable(hourly_by_decision):
            self._cum_by_decision = {
                int(k): _cum_from_hourly(np.asarray(v, dtype=np.float64))
                for k, v in hourly_by_decision.items()
            }
        self._cum: F64 | None = None

        if hourly_forecast is not None:
            padded = _pad_hourly_with_tail(
                hourly_forecast, tail_mean_168, day_of_week_start, n_items
            )
            self._cum = _cum_from_hourly(padded)

        self.net = net
        if self.net is not None:
            self.net.eval()
        self.feat_mean: F32 | None = (
            np.asarray(feat_mean, dtype=np.float32).copy() if feat_mean is not None else None
        )
        self.feat_std: F32 | None = (
            np.where(np.asarray(feat_std, dtype=np.float64) > 1e-8, feat_std, 1.0).astype(
                np.float32
            )
            if feat_std is not None
            else None
        )

        # Internal causal EMA state & diagnostics (reset on start()).
        self._zero_ema = np.zeros(n_items, dtype=np.float64)
        self._prev_oh = np.zeros(n_items, dtype=np.int64)
        self._prev_qty: I64 | None = None
        self._prev_hte: I64 | None = None
        self._has_prev = False
        self._n_decisions = 0
        self._n_overrides = 0
        self._n_clipped = 0
        self._n_fallbacks = 0
        self._alpha_sum = 0.0
        self._action_counts = [0 for _ in grid]
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None
        self.last_alphas: F64 | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours = self._sim_start_offset
        self._zero_ema = np.zeros(n_items, dtype=np.float64)
        self._prev_oh = np.zeros(n_items, dtype=np.int64)
        self._prev_qty = None
        self._prev_hte = None
        self._has_prev = False
        self._n_decisions = 0
        self._n_overrides = 0
        self._n_clipped = 0
        self._n_fallbacks = 0
        self._alpha_sum = 0.0
        self._action_counts = [0 for _ in self.alpha_grid]
        self.last_decision_meta = None
        self.last_alphas = None

    def diagnostics(self) -> dict[str, Any]:
        """Return override, clip, fallback, and action-distribution statistics."""
        n = self._n_decisions
        return {
            "n_decisions": n,
            "override_rate": (self._n_overrides / n) if n > 0 else 0.0,
            "clip_rate": (self._n_clipped / n) if n > 0 else 0.0,
            "fallback_rate": (self._n_fallbacks / n) if n > 0 else 0.0,
            "alpha_mean": (self._alpha_sum / n) if n > 0 else 1.0,
            "action_counts": list(self._action_counts),
            "alpha_grid": list(self.alpha_grid),
        }

    def _window_cum_and_start(self, obs: V2Observation) -> tuple[F64, int]:
        hour = self._elapsed_hours
        if self._cum is not None:
            return self._cum, hour
        if self._cum_by_decision is not None:
            if hour not in self._cum_by_decision:
                raise KeyError(f"no pre-issued causal forecast for decision hour {hour}")
            return self._cum_by_decision[hour], 0
        assert self._hourly_by_decision is not None
        assert callable(self._hourly_by_decision)
        local = np.asarray(self._hourly_by_decision(hour, obs), dtype=np.float64)
        if local.ndim != 2 or local.shape[1] != self._n_items:
            raise ValueError(
                f"decision forecast at hour {hour} must have shape (W, {self._n_items}), "
                f"got {local.shape}"
            )
        return _cum_from_hourly(local), 0

    def _update_soldout_ema(self, obs: V2Observation) -> F64:
        self._zero_ema, self._prev_oh, self._prev_qty, self._prev_hte = _update_soldout_ema_state(
            obs,
            zero_ema=self._zero_ema,
            prev_oh=self._prev_oh,
            prev_qty=self._prev_qty,
            prev_hte=self._prev_hte,
            has_prev=self._has_prev,
        )
        self._has_prev = True
        return self._zero_ema

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        ema = self._update_soldout_ema(obs)
        deciding = np.asarray(obs.deciding, dtype=bool)
        hours = np.where(deciding, self.protection[:, obs.hour_of_day], 0)
        if bool((hours[deciding] < 0).any()):
            raise ValueError("a deciding item has no protection interval at this hour")

        cum, start_c = self._window_cum_and_start(obs)
        max_t = int(cum.shape[0]) - 1
        start_c = min(max(start_c, 0), max_t)
        end_idx = np.minimum(start_c + hours, max_t)
        mu_w: F64 = cum[end_idx, self._items] - cum[start_c, self._items]
        e_24 = min(start_c + HOURS_PER_DAY, max_t)
        mu_d: F64 = np.maximum(cum[e_24, self._items] - cum[start_c, self._items], 0.0)
        factor_now = self.factors[:, obs.hour_of_day // 4]
        position = (obs.on_hand.sum(axis=-1) + obs.open_qty.sum(axis=-1)).astype(np.int64)
        outdating = (
            expected_outdating_from_cum(cum, start_c, obs.on_hand, obs.hours_to_expiry)
            if self.waste_aware
            else np.zeros(self._n_items, dtype=np.float64)
        )

        alpha_idx = np.full(self._n_items, self.null_idx, dtype=np.int64)
        if not self.force_null and bool(deciding.any()):
            assert self.net is not None and self.feat_mean is not None and self.feat_std is not None
            feats = extract_decision_features(
                obs,
                deciding=deciding,
                mu_window=mu_w,
                mu_daily_item=mu_d,
                expected_outdating=outdating,
                shelf_life_hours=self.shelf_life_hours,
                lead_time_hours=self.lead_times,
                recent_soldout_frac=ema,
                quantile_ratios=self.quantile_ratios,
                covariate_mode=self.covariate_mode,
            )
            dec_pos = np.nonzero(deciding)[0]
            x_f32 = feats[dec_pos].astype(np.float32)
            x_norm = np.clip((x_f32 - self.feat_mean) / self.feat_std, -8.0, 8.0)
            with torch.no_grad():
                logits = self.net(torch.from_numpy(x_norm)).cpu().numpy()
            picked = np.argmax(logits, axis=1).astype(np.int64)
            alpha_idx[dec_pos] = picked

        alphas = np.where(deciding, self.alpha_arr[alpha_idx], 1.0).astype(np.float64)
        scaled = np.where(alphas == 1.0, factor_now * mu_w, alphas * (factor_now * mu_w))
        target = np.where(deciding, np.ceil(scaled).astype(np.int64), 0)
        if self.waste_aware:
            raw_order = np.maximum(0, np.ceil(target - position + outdating)).astype(np.int64)
        else:
            raw_order = np.maximum(0, target - position).astype(np.int64)
        raw_order = np.where(deciding, raw_order, 0).astype(np.int64)

        dq_ok = np.asarray(obs.data_quality_ok, dtype=bool)
        used_fallback = deciding & (~dq_ok)
        if bool(used_fallback.any()):
            logger.warning(
                "C-Residual safe fallback triggered: data_quality_ok=False for %d deciding item(s)",
                int(used_fallback.sum()),
            )
        safe_raw = np.where(used_fallback, 0, raw_order).astype(np.int64)
        projected = np.where(
            deciding,
            project_to_case_pack(
                safe_raw, np.asarray(obs.case_pack, dtype=np.int64), self.pack_mode
            ),
            0,
        ).astype(np.int64)

        # Update diagnostics strictly over deciding items.
        max_a_idx = len(self.alpha_grid) - 1
        for raw_i in np.nonzero(deciding)[0]:
            i = int(raw_i)
            a_i = int(alpha_idx[i])
            self._n_decisions += 1
            self._action_counts[a_i] += 1
            self._alpha_sum += float(alphas[i])
            if a_i != self.null_idx:
                self._n_overrides += 1
            if bool(used_fallback[i]):
                self._n_fallbacks += 1
            if int(projected[i]) != int(raw_order[i]) or a_i == 0 or a_i == max_a_idx:
                self._n_clipped += 1

        self.last_alphas = alphas.copy()
        self.last_decision_meta = {
            "raw_order": raw_order.copy(),
            "used_fallback": used_fallback.copy(),
            "forecast_mu": np.where(deciding, mu_w, 0.0).astype(np.float64),
            "forecast_q": np.where(deciding, scaled, 0.0).astype(np.float64),
            "expected_outdating": np.where(deciding, outdating, 0.0).astype(np.float64),
        }
        return projected


# ---------------------------------------------------------------------------
# 5. Checkpoint serialization & bit-for-bit reload
# ---------------------------------------------------------------------------


def save_checkpoint(
    path: Path,
    net: ResidualPolicyNet,
    *,
    feat_mean: F64,
    feat_std: F64,
    alpha_grid: Sequence[float],
    feature_names: Sequence[str],
    covariate_mode: CovariateMode,
    metadata: Mapping[str, Any] | None = None,
) -> str:
    """Save ``ResidualPolicyNet`` weights, scaler, and config to canonical JSON.

    Rejects non-finite weights/scalers and returns the LF-normalized SHA-256
    digest via ``synapse_kernel.release.integrity.canonical_sha256``.
    """
    expected_names = _feature_names_for_mode(covariate_mode)
    if tuple(str(f) for f in feature_names) != expected_names:
        raise ValueError(
            f"feature_names {tuple(feature_names)!r} do not match schema for "
            f"covariate_mode={covariate_mode!r}: expected {expected_names!r}"
        )
    if len(expected_names) != net.d_in:
        raise ValueError(f"net.d_in={net.d_in} != len(feature_names)={len(expected_names)}")
    mean_f32 = np.asarray(feat_mean, dtype=np.float32)
    std_f32 = np.asarray(feat_std, dtype=np.float32)
    if not bool(np.isfinite(mean_f32).all()) or not bool(np.isfinite(std_f32).all()):
        raise ValueError("checkpoint scaler feat_mean/feat_std must be finite")
    if bool((std_f32 <= 0.0).any()):
        raise ValueError("checkpoint scaler feat_std must be strictly positive")

    state_json: dict[str, Any] = {}
    for key, tensor in net.state_dict().items():
        arr = tensor.detach().cpu().numpy().astype(np.float32)
        if not bool(np.isfinite(arr).all()):
            raise ValueError(f"checkpoint tensor {key!r} contains non-finite values")
        state_json[str(key)] = arr.tolist()

    payload: dict[str, Any] = {
        "format_version": _CHECKPOINT_FORMAT_VERSION,
        "architecture": {
            "d_in": net.d_in,
            "hidden1": net.hidden1,
            "hidden2": net.hidden2,
            "n_actions": net.n_actions,
            "dropout": net.dropout_rate,
        },
        "alpha_grid": [float(a) for a in alpha_grid],
        "feature_names": [str(f) for f in feature_names],
        "covariate_mode": str(covariate_mode),
        "feat_mean": mean_f32.tolist(),
        "feat_std": std_f32.tolist(),
        "state_dict": state_json,
        "metadata": dict(metadata) if metadata is not None else {},
    }
    payload_sha = _sha256_text(_canonical_json(payload))
    envelope = dict(payload)
    envelope["payload_sha256"] = payload_sha

    path.parent.mkdir(parents=True, exist_ok=True)
    text = _canonical_json(envelope) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return canonical_sha256(path)


def load_checkpoint(
    path: Path,
    *,
    expected_covariate_mode: CovariateMode | None = None,
    expected_feature_names: Sequence[str] | None = None,
    expected_file_sha256: str | None = None,
) -> dict[str, Any]:
    """Load and integrity-verify a canonical JSON checkpoint saved by :func:`save_checkpoint`."""
    if expected_file_sha256 is not None:
        actual_file_sha = canonical_sha256(path)
        if actual_file_sha != expected_file_sha256:
            raise ValueError(
                f"checkpoint file SHA-256 mismatch at {path}: "
                f"expected {expected_file_sha256}, got {actual_file_sha}"
            )
    raw = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_json_constant)
    if not isinstance(raw, dict):
        raise ValueError(f"checkpoint at {path} must be a JSON object")
    expected_sha = str(raw.get("payload_sha256", ""))
    payload = {k: v for k, v in raw.items() if k != "payload_sha256"}
    actual_sha = _sha256_text(_canonical_json(payload))
    if not expected_sha or actual_sha != expected_sha:
        raise ValueError(
            f"checkpoint integrity mismatch at {path}: expected {expected_sha}, got {actual_sha}"
        )
    if int(payload["format_version"]) != _CHECKPOINT_FORMAT_VERSION:
        raise ValueError(f"unsupported checkpoint format_version {payload['format_version']!r}")

    cov_mode_str = str(payload["covariate_mode"])
    if cov_mode_str not in ("history_only", "calendar_only", "promo_known_hypothetical"):
        raise ValueError(f"checkpoint has unknown covariate_mode {cov_mode_str!r}")
    cov_mode: CovariateMode = cov_mode_str  # type: ignore[assignment]
    feat_names = tuple(str(f) for f in payload["feature_names"])
    schema_names = _feature_names_for_mode(cov_mode)
    if feat_names != schema_names:
        raise ValueError(
            f"checkpoint feature_names {feat_names!r} != schema {schema_names!r} "
            f"for covariate_mode={cov_mode!r}"
        )
    if expected_covariate_mode is not None and cov_mode != expected_covariate_mode:
        raise ValueError(
            f"checkpoint covariate_mode={cov_mode!r} != expected {expected_covariate_mode!r}"
        )
    if expected_feature_names is not None and feat_names != tuple(expected_feature_names):
        raise ValueError(
            f"checkpoint feature_names={feat_names!r} != expected {tuple(expected_feature_names)!r}"
        )

    arch = payload["architecture"]
    d_in = int(arch["d_in"])
    if d_in != len(feat_names):
        raise ValueError(f"checkpoint d_in={d_in} != len(feature_names)={len(feat_names)}")
    feat_mean = np.asarray(payload["feat_mean"], dtype=np.float32)
    feat_std = np.asarray(payload["feat_std"], dtype=np.float32)
    if feat_mean.shape != (d_in,) or feat_std.shape != (d_in,):
        raise ValueError("checkpoint scaler shape mismatch with d_in")
    if not bool(np.isfinite(feat_mean).all()) or not bool(np.isfinite(feat_std).all()):
        raise ValueError("checkpoint scaler contains non-finite values")
    if bool((feat_std <= 0.0).any()):
        raise ValueError("checkpoint feat_std must be strictly positive")

    net = ResidualPolicyNet(
        d_in=d_in,
        n_actions=int(arch["n_actions"]),
        hidden1=int(arch["hidden1"]),
        hidden2=int(arch["hidden2"]),
        dropout=float(arch["dropout"]),
    )
    restored: dict[str, torch.Tensor] = {}
    for k, v in payload["state_dict"].items():
        arr = np.asarray(v, dtype=np.float32).copy()
        if not bool(np.isfinite(arr).all()):
            raise ValueError(f"checkpoint tensor {k!r} contains non-finite values")
        restored[k] = torch.from_numpy(arr)
    net.load_state_dict(restored, strict=True)
    net.eval()

    return {
        "net": net,
        "feat_mean": feat_mean,
        "feat_std": feat_std,
        "alpha_grid": tuple(float(a) for a in payload["alpha_grid"]),
        "feature_names": feat_names,
        "covariate_mode": cov_mode,
        "metadata": dict(payload.get("metadata", {})),
        "payload_sha256": expected_sha,
        "file_sha256": canonical_sha256(path),
    }


def make_residual_policy_from_checkpoint(
    checkpoint_path: Path,
    *,
    suppliers: Sequence[SupplierSpec],
    item_supplier: I64,
    shelf_life_hours: I64,
    factors: F64 | float,
    hourly_forecast: F64 | None = None,
    hourly_by_decision: Mapping[int, F64] | Callable[[int, V2Observation], F64] | None = None,
    quantile_ratios: Mapping[str, F64] | None = None,
    sim_start_offset: int = 0,
    waste_aware: bool = True,
    pack_mode: str = "nearest",
    tail_mean_168: F64 | None = None,
    day_of_week_start: int = 0,
    force_null: bool = False,
    expected_covariate_mode: CovariateMode | None = None,
    expected_feature_names: Sequence[str] | None = None,
    expected_file_sha256: str | None = None,
) -> DeepStockResidualPolicy:
    """Reload a verified checkpoint and instantiate :class:`DeepStockResidualPolicy`."""
    ckpt = load_checkpoint(
        checkpoint_path,
        expected_covariate_mode=expected_covariate_mode,
        expected_feature_names=expected_feature_names,
        expected_file_sha256=expected_file_sha256,
    )
    return DeepStockResidualPolicy(
        suppliers,
        item_supplier,
        shelf_life_hours,
        net=ckpt["net"],
        feat_mean=ckpt["feat_mean"],
        feat_std=ckpt["feat_std"],
        alpha_grid=ckpt["alpha_grid"],
        factors=factors,
        hourly_forecast=hourly_forecast,
        hourly_by_decision=hourly_by_decision,
        quantile_ratios=quantile_ratios,
        covariate_mode=ckpt["covariate_mode"],
        sim_start_offset=sim_start_offset,
        waste_aware=waste_aware,
        pack_mode=pack_mode,
        tail_mean_168=tail_mean_168,
        day_of_week_start=day_of_week_start,
        force_null=force_null,
    )


# ---------------------------------------------------------------------------
# 6. Training & validation-only hyperparameter/epoch selection
# ---------------------------------------------------------------------------


@dataclasses.dataclass(frozen=True)
class TrainedResidualBundle:
    """Result of training and val-selecting one ``C-Residual`` seed."""

    net: ResidualPolicyNet
    feat_mean: F64
    feat_std: F64
    alpha_grid: tuple[float, ...]
    feature_names: tuple[str, ...]
    covariate_mode: CovariateMode
    seed: int
    best_reg_lambda: float
    best_epoch: int
    best_val_cost: float
    val_sweep: list[dict[str, float | int]]
    train_seconds: float
    train_rows: int
    train_max_hour_accessed: int
    rollout_hours: int
    l2_penalty_mode: str = "second_moment"


def _clone_state_dict(net: ResidualPolicyNet) -> dict[str, Any]:
    return {k: v.detach().clone() for k, v in net.state_dict().items()}


def _val_cost_per_day(
    val_tape: ScenarioTape,
    *,
    net: ResidualPolicyNet,
    feat_mean: F64,
    feat_std: F64,
    alpha_grid: tuple[float, ...],
    b1_factors: F64,
    val_initial_on_hand: I64,
    val_measured_start_hour: int,
    val_hourly_forecast: F64 | None,
    val_hourly_by_decision: Mapping[int, F64] | None,
    val_tail_mean_168: F64 | None,
    quantile_ratios: Mapping[str, F64] | None,
    covariate_mode: CovariateMode,
    waste_aware: bool,
    pack_mode: str,
    enforce_case_pack: bool,
    weights: Weights,
) -> tuple[float, dict[str, Any]]:
    policy = DeepStockResidualPolicy(
        val_tape.suppliers,
        val_tape.item_supplier,
        val_tape.shelf_life_hours,
        net=net,
        feat_mean=feat_mean,
        feat_std=feat_std,
        alpha_grid=alpha_grid,
        factors=b1_factors,
        hourly_forecast=val_hourly_forecast,
        hourly_by_decision=val_hourly_by_decision,
        quantile_ratios=quantile_ratios,
        covariate_mode=covariate_mode,
        waste_aware=waste_aware,
        pack_mode=pack_mode,
        tail_mean_168=val_tail_mean_168,
        day_of_week_start=val_tape.day_of_week_start,
    )
    outcome = run_tape(
        val_tape,
        policy,
        measured_start_hour=val_measured_start_hour,
        initial_on_hand=val_initial_on_hand,
        config=V2Config(enforce_case_pack=enforce_case_pack, record_decisions=False),
    )
    measured_days = (int(val_tape.demand.shape[0]) - int(val_measured_start_hour)) / HOURS_PER_DAY
    prices = np.asarray(val_tape.prices, dtype=np.float64)
    per_item = (
        prices
        * (
            weights.lost_sale * outcome.lost.astype(np.float64)
            + weights.waste * outcome.wasted.astype(np.float64)
            + weights.holding_per_h2 * outcome.holding2.astype(np.float64)
        )
        / measured_days
    )
    cost = math.fsum(float(v) for v in per_item)
    return cost, policy.diagnostics()


def train_residual_policy(
    dataset: CounterfactualDataset,
    *,
    val_tape: ScenarioTape,
    val_initial_on_hand: I64,
    val_measured_start_hour: int,
    b1_factors: F64 | float,
    val_hourly_forecast: F64 | None = None,
    val_hourly_by_decision: Mapping[int, F64] | None = None,
    val_tail_mean_168: F64 | None = None,
    quantile_ratios: Mapping[str, F64] | None = None,
    seed: int = 101,
    reg_lambdas: Sequence[float] = DEFAULT_REG_LAMBDAS,
    epochs: int = 30,
    eval_every: int = 5,
    batch_size: int = 512,
    learning_rate: float = 3e-3,
    weight_decay: float = 1e-4,
    hidden1: int = 64,
    hidden2: int = 32,
    dropout: float = 0.1,
    waste_aware: bool = True,
    pack_mode: str = "nearest",
    enforce_case_pack: bool = True,
    weights: Weights = PRIMARY,
) -> TrainedResidualBundle:
    """Train ``ResidualPolicyNet`` on train counterfactuals; select on ``val_tape`` only.

    Uses ``torch.set_num_threads(2)`` on CPU, train-only feature standardization,
    and optimizes cost-weighted regret loss plus DeepStock L2 shrinkage toward
    ``alpha = 1.0``. Early stopping and ``reg_lambda`` selection strictly evaluate
    actual ``run_tape(val_tape)`` cost and never touch ``eval_tape``.
    """
    t_start = time.perf_counter()
    torch.set_num_threads(2)
    if dataset.features.shape[0] == 0:
        raise ValueError("dataset is empty")
    if (val_hourly_forecast is None) == (val_hourly_by_decision is None):
        raise ValueError("provide exactly one of val_hourly_forecast or val_hourly_by_decision")

    n_items = int(val_tape.demand.shape[1])
    factors_mat = _normalize_factor_input(b1_factors, n_items)
    n_rows, d_in = dataset.features.shape
    n_actions = len(dataset.alpha_grid)
    expected_names = _feature_names_for_mode(dataset.covariate_mode)
    if tuple(dataset.feature_names) != expected_names or d_in != len(expected_names):
        raise ValueError(
            f"dataset feature schema mismatch: got names={dataset.feature_names!r}, d_in={d_in}; "
            f"expected {expected_names!r} for mode={dataset.covariate_mode!r}"
        )

    # Strictly train-only standardization.
    x_raw = np.asarray(dataset.features, dtype=np.float64)
    feat_mean = x_raw.mean(axis=0)
    raw_std = x_raw.std(axis=0)
    feat_std = np.where(raw_std > 1e-8, raw_std, 1.0)
    x_norm = np.clip((x_raw - feat_mean) / feat_std, -8.0, 8.0).astype(np.float32)

    regrets = np.asarray(dataset.regrets, dtype=np.float64)
    max_regret_mean = float(np.mean(np.max(regrets, axis=1)))
    regret_scale = max(max_regret_mean, 1e-6)
    regret_norm = (regrets / regret_scale).astype(np.float32)

    x_tensor = torch.from_numpy(x_norm)
    r_tensor = torch.from_numpy(regret_norm)
    alpha_tensor = torch.tensor(dataset.alpha_grid, dtype=torch.float32)

    max_train_hour = int(dataset.decision_hours.max()) + int(dataset.rollout_hours)
    if max_train_hour > int(dataset.train_end_hour):
        raise AssertionError(
            f"dataset spillover detected: max_train_hour={max_train_hour} > "
            f"{dataset.train_end_hour}"
        )

    best_cost = math.inf
    best_lambda = float(reg_lambdas[0])
    best_epoch = 0
    best_state: dict[str, Any] | None = None
    val_sweep: list[dict[str, float | int]] = []

    for lam_idx, lam_raw in enumerate(reg_lambdas):
        lam = float(lam_raw)
        run_seed = int(seed) + lam_idx * 9973
        torch.manual_seed(run_seed)
        np_rng = np.random.default_rng(run_seed)
        net = ResidualPolicyNet(
            d_in=d_in,
            n_actions=n_actions,
            hidden1=hidden1,
            hidden2=hidden2,
            dropout=dropout,
        )
        optimizer = torch.optim.Adam(net.parameters(), lr=learning_rate, weight_decay=weight_decay)

        for epoch in range(1, epochs + 1):
            net.train()
            perm = torch.from_numpy(np_rng.permutation(n_rows).astype(np.int64))
            for start in range(0, n_rows, batch_size):
                idx = perm[start : start + batch_size]
                xb = x_tensor[idx]
                rb = r_tensor[idx]
                optimizer.zero_grad()
                logits = net(xb)
                probs = torch.softmax(logits, dim=-1)
                expected_regret = (probs * rb).sum(dim=-1).mean()
                # Exact second-moment shrinkage E[(alpha - 1)^2], penalizing bimodal splits.
                l2_pen = (probs * ((alpha_tensor - 1.0) ** 2)).sum(dim=-1).mean()
                loss = expected_regret + lam * l2_pen
                if not bool(torch.isfinite(loss).item()):
                    raise FloatingPointError(
                        f"non-finite training loss at epoch={epoch}, lam={lam}"
                    )
                loss.backward()  # type: ignore[no-untyped-call]
                torch.nn.utils.clip_grad_norm_(net.parameters(), max_norm=5.0)
                optimizer.step()

            if epoch % eval_every == 0 or epoch == epochs:
                net.eval()
                val_cost, diag = _val_cost_per_day(
                    val_tape,
                    net=net,
                    feat_mean=feat_mean,
                    feat_std=feat_std,
                    alpha_grid=dataset.alpha_grid,
                    b1_factors=factors_mat,
                    val_initial_on_hand=val_initial_on_hand,
                    val_measured_start_hour=val_measured_start_hour,
                    val_hourly_forecast=val_hourly_forecast,
                    val_hourly_by_decision=val_hourly_by_decision,
                    val_tail_mean_168=val_tail_mean_168,
                    quantile_ratios=quantile_ratios,
                    covariate_mode=dataset.covariate_mode,
                    waste_aware=waste_aware,
                    pack_mode=pack_mode,
                    enforce_case_pack=enforce_case_pack,
                    weights=weights,
                )
                val_sweep.append(
                    {
                        "reg_lambda": lam,
                        "epoch": epoch,
                        "val_cost_per_day": val_cost,
                        "override_rate": float(diag["override_rate"]),
                        "clip_rate": float(diag["clip_rate"]),
                        "alpha_mean": float(diag["alpha_mean"]),
                    }
                )
                if val_cost < best_cost:
                    best_cost = val_cost
                    best_lambda = lam
                    best_epoch = epoch
                    best_state = _clone_state_dict(net)

    assert best_state is not None
    best_net = ResidualPolicyNet(
        d_in=d_in,
        n_actions=n_actions,
        hidden1=hidden1,
        hidden2=hidden2,
        dropout=dropout,
    )
    best_net.load_state_dict(best_state, strict=True)
    best_net.eval()

    elapsed = time.perf_counter() - t_start
    logger.info(
        "Trained C-Residual seed=%d in %.2fs: best_lambda=%.3f epoch=%d val_cost=%.4f (rows=%d)",
        seed,
        elapsed,
        best_lambda,
        best_epoch,
        best_cost,
        n_rows,
    )
    return TrainedResidualBundle(
        net=best_net,
        feat_mean=feat_mean,
        feat_std=feat_std,
        alpha_grid=dataset.alpha_grid,
        feature_names=dataset.feature_names,
        covariate_mode=dataset.covariate_mode,
        seed=int(seed),
        best_reg_lambda=best_lambda,
        best_epoch=best_epoch,
        best_val_cost=best_cost,
        val_sweep=val_sweep,
        train_seconds=elapsed,
        train_rows=n_rows,
        train_max_hour_accessed=max_train_hour,
        rollout_hours=dataset.rollout_hours,
    )
