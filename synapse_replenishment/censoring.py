"""Demand censoring recovery modes and synthetic planted-truth cohort generator.

All profile fitting in ``exposure_profile`` runs strictly on training days
``d < cohort.splits.val_start`` and mirrors the alternating exposure-weighted Poisson MLE
estimator in ``scripts/world/fit_release_world.py`` (Jain, Rudi and Wang 2015).

Rounding to non-negative ``int64`` uses deterministic seeded stochastic rounding on imputed
out-of-stock hours (unbiased in expectation: ``E[round(x)] = x``) and ``np.rint`` on observed
in-stock hours, floored at the rounded observed sales so recovery never reduces an observed hour.
"""

from __future__ import annotations

import dataclasses
import logging
import math
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from synapse_replenishment.manifest import HOURS_PER_DAY, CohortData, SplitBoundaries

logger = logging.getLogger(__name__)

CENSORING_MODES: Final[tuple[str, ...]] = (
    "uniform_fill",
    "no_recovery",
    "exposure_profile",
    "synthetic_planted",
)
MIN_PROFILE_MASS: Final[float] = 0.25
DEFAULT_OWN_PROFILE_MIN_SERIES: Final[int] = 10
_MAX_PROFILE_ITERS: Final[int] = 500
_PROFILE_TOL: Final[float] = 1e-9


def truncated_poisson_mean(obs_s: int, lam: float) -> float:
    """Exact conditional mean ``E[D | D >= obs_s]`` for ``D ~ Poisson(lam)``.

    Avoids the upward convex boundary bias of ``max(obs_s, round(lam))`` on partially observed
    crossing hours while returning ``lam`` exactly when ``obs_s == 0``.
    """
    s = int(obs_s)
    rate = float(lam)
    if s <= 0:
        return max(rate, 0.0)
    if not math.isfinite(rate) or rate <= 0.0:
        return float(s)

    log_rate = math.log(rate)
    # Direct survival check when s is not absurdly far in the upper tail.
    if s <= rate + 20.0 * math.sqrt(rate) + 30.0:
        cdf_prev = 0.0
        p_sm1 = 0.0
        log_p = -rate
        for k in range(s):
            pk = math.exp(log_p) if log_p > -745.0 else 0.0
            if k < s - 1:
                cdf_prev += pk
            else:
                p_sm1 = pk
            log_p += log_rate - math.log(k + 1)
        tail = 1.0 - (cdf_prev + p_sm1)
        if tail > 1e-12:
            return max(float(s), rate * (1.0 + p_sm1 / tail))

    # Deep upper-tail ratio computed in log space anchored at k = s.
    log_ps = s * log_rate - rate - math.lgamma(s + 1.0)
    denom = 0.0
    numer = 0.0
    log_pk = log_ps
    for j in range(512):
        k = s + j
        rel = math.exp(log_pk - log_ps) if (log_pk - log_ps) > -745.0 else 0.0
        denom += rel
        numer += k * rel
        if j > 0 and rel <= 1e-15 * denom:
            break
        log_pk += log_rate - math.log(k + 1)
    if denom <= 0.0:
        return float(s)
    return max(float(s), numer / denom)


def truncated_poisson_mean_array(
    obs_s: npt.NDArray[np.int64],
    lam: npt.NDArray[np.float64],
) -> npt.NDArray[np.float64]:
    """Elementwise exact ``E[D | D >= obs_s, lam]`` across matching arrays."""
    s_arr = np.maximum(np.asarray(obs_s, dtype=np.int64), 0)
    lam_arr = np.maximum(np.asarray(lam, dtype=np.float64), 0.0)
    if s_arr.shape != lam_arr.shape:
        raise ValueError(f"obs_s shape {s_arr.shape} != lam shape {lam_arr.shape}")
    out = lam_arr.copy()
    pos_idx = np.nonzero(s_arr > 0)
    for flat_idx in zip(*pos_idx, strict=True):
        out[flat_idx] = truncated_poisson_mean(int(s_arr[flat_idx]), float(lam_arr[flat_idx]))
    return out


def build_censored_bounds(
    sales_hourly: npt.NDArray[np.float64],
    oos_hourly: npt.NDArray[np.bool_],
    *,
    x_max_daily: npt.NDArray[np.float64] | float,
    x_max_source: str,
    as_of_hour: int | None = None,
    can_recover: npt.NDArray[np.bool_] | None = None,
) -> dict[str, Any]:
    """Construct explicit partial-identification daily bounds ``[x_min, x_max]``.

    Never silently equates ``can_recover=False`` censored days to raw sales: callers must supply
    an explicit finite non-negative ``x_max_daily`` upper bound and non-empty ``x_max_source``.
    """
    sales = np.maximum(np.asarray(sales_hourly, dtype=np.float64), 0.0)
    oos = np.asarray(oos_hourly, dtype=bool)
    if sales.ndim != 3 or sales.shape[2] != HOURS_PER_DAY:
        raise ValueError(f"sales_hourly must have shape (S, D, 24), got {sales.shape}")
    if oos.shape != sales.shape:
        raise ValueError(f"oos_hourly shape {oos.shape} != {sales.shape}")
    if not isinstance(x_max_source, str) or not x_max_source.strip():
        raise ValueError("x_max_source must be a non-empty provenance string")

    n_series, n_days, _ = sales.shape
    x_max_arr = np.broadcast_to(
        np.asarray(x_max_daily, dtype=np.float64),
        (n_series, n_days),
    ).copy()
    if not bool(np.all(np.isfinite(x_max_arr))) or bool(np.any(x_max_arr < 0.0)):
        raise ValueError("x_max_daily must be finite and non-negative")

    if as_of_hour is not None:
        if isinstance(as_of_hour, bool) or not 0 <= int(as_of_hour) <= HOURS_PER_DAY:
            raise ValueError(f"as_of_hour must lie in [0, {HOURS_PER_DAY}], got {as_of_hour!r}")
        obs_window = (np.arange(HOURS_PER_DAY) < int(as_of_hour))[None, None, :]
    else:
        obs_window = np.ones((1, 1, HOURS_PER_DAY), dtype=bool)

    x_min = (sales * obs_window).sum(axis=-1)
    is_censored = (oos & obs_window).any(axis=-1)
    x_max = np.where(is_censored, np.maximum(x_min, x_max_arr), x_min)
    if can_recover is not None:
        cr = np.asarray(can_recover, dtype=bool)
        if cr.shape != (n_series, n_days):
            raise ValueError(f"can_recover shape {cr.shape} != {(n_series, n_days)}")
        unrecoverable_mask = is_censored & (~cr)
    else:
        unrecoverable_mask = np.zeros((n_series, n_days), dtype=bool)

    return {
        "x_min_daily": x_min,
        "x_max_daily": x_max,
        "is_censored": is_censored,
        "unrecoverable_mask": unrecoverable_mask,
        "x_max_source": x_max_source.strip(),
        "as_of_hour": None if as_of_hour is None else int(as_of_hour),
    }


def _freeze_array(array: np.ndarray[Any, Any], dtype: Any) -> np.ndarray[Any, Any]:
    frozen = np.ascontiguousarray(array, dtype=dtype).copy()
    frozen.setflags(write=False)
    return frozen


def _stochastic_round_nonneg(
    values: npt.NDArray[np.float64], rng: np.random.Generator
) -> npt.NDArray[np.int64]:
    clipped = np.maximum(values, 0.0)
    floored = np.floor(clipped)
    frac = clipped - floored
    bump = rng.random(clipped.shape) < frac
    return (floored.astype(np.int64) + bump.astype(np.int64)).astype(np.int64)


@dataclasses.dataclass(frozen=True)
class RecoveredDemand:
    """Recovered hourly integer demand and diagnostics for one censoring mode."""

    hourly_units: npt.NDArray[np.int64]
    daily_units: npt.NDArray[np.float64]
    raw_daily_units: npt.NDArray[np.float64]
    oos: npt.NDArray[np.bool_]
    mode: str
    notes: str
    planted_true_hourly: npt.NDArray[np.int64] | None = None
    bias_vs_planted: dict[str, float] | None = None
    x_min_daily: npt.NDArray[np.float64] | None = None
    x_max_daily: npt.NDArray[np.float64] | None = None
    unrecoverable_mask: npt.NDArray[np.bool_] | None = None
    x_max_source: str | None = None
    causal_as_of_hour: int | None = None
    diagnostics: dict[str, Any] = dataclasses.field(default_factory=dict)

    def __post_init__(self) -> None:
        hourly = _freeze_array(self.hourly_units, np.int64)
        daily = _freeze_array(self.daily_units, np.float64)
        raw_daily = _freeze_array(self.raw_daily_units, np.float64)
        oos = _freeze_array(self.oos, np.bool_)
        if hourly.ndim != 3 or hourly.shape[2] != HOURS_PER_DAY:
            raise ValueError(f"hourly_units must have shape (S, D, 24), got {hourly.shape}")
        if np.any(hourly < 0):
            raise ValueError("hourly_units must be non-negative")
        n_series, n_days, _ = hourly.shape
        if daily.shape != (n_series, n_days):
            raise ValueError(f"daily_units shape {daily.shape} != {(n_series, n_days)}")
        if raw_daily.shape != (n_series, n_days):
            raise ValueError(f"raw_daily_units shape {raw_daily.shape} != {(n_series, n_days)}")
        if oos.shape != (n_series, n_days):
            raise ValueError(f"oos shape {oos.shape} != {(n_series, n_days)}")
        planted = None
        if self.planted_true_hourly is not None:
            planted = _freeze_array(self.planted_true_hourly, np.int64)
            if planted.shape != hourly.shape:
                raise ValueError(f"planted_true_hourly shape {planted.shape} != {hourly.shape}")
        x_min = None
        if self.x_min_daily is not None:
            x_min = _freeze_array(self.x_min_daily, np.float64)
            if x_min.shape != (n_series, n_days):
                raise ValueError(f"x_min_daily shape {x_min.shape} != {(n_series, n_days)}")
        x_max = None
        if self.x_max_daily is not None:
            x_max = _freeze_array(self.x_max_daily, np.float64)
            if x_max.shape != (n_series, n_days):
                raise ValueError(f"x_max_daily shape {x_max.shape} != {(n_series, n_days)}")
        unrec = None
        if self.unrecoverable_mask is not None:
            unrec = _freeze_array(self.unrecoverable_mask, np.bool_)
            if unrec.shape != (n_series, n_days):
                raise ValueError(
                    f"unrecoverable_mask shape {unrec.shape} != {(n_series, n_days)}"
                )
        bias = dict(self.bias_vs_planted) if self.bias_vs_planted is not None else None
        diag = dict(self.diagnostics)
        object.__setattr__(self, "hourly_units", hourly)
        object.__setattr__(self, "daily_units", daily)
        object.__setattr__(self, "raw_daily_units", raw_daily)
        object.__setattr__(self, "oos", oos)
        object.__setattr__(self, "planted_true_hourly", planted)
        object.__setattr__(self, "bias_vs_planted", bias)
        object.__setattr__(self, "x_min_daily", x_min)
        object.__setattr__(self, "x_max_daily", x_max)
        object.__setattr__(self, "unrecoverable_mask", unrec)
        object.__setattr__(self, "diagnostics", diag)


def _category_groups(
    category_ids: npt.NDArray[np.int64],
    min_series: int = DEFAULT_OWN_PROFILE_MIN_SERIES,
) -> tuple[npt.NDArray[np.int64], list[str]]:
    unique, counts = np.unique(category_ids, return_counts=True)
    own = sorted(int(c) for c, cnt in zip(unique, counts, strict=True) if int(cnt) >= min_series)
    names = [f"cat{c:02d}" for c in own] + ["other"]
    index = {c: k for k, c in enumerate(own)}
    groups = np.array([index.get(int(c), len(own)) for c in category_ids], dtype=np.int64)
    return groups, names


def _fit_exposure_profiles(
    units: npt.NDArray[np.float64],
    oos: npt.NDArray[np.bool_],
    group: npt.NDArray[np.int64],
    dow: npt.NDArray[np.int64],
    n_groups: int,
) -> tuple[npt.NDArray[np.float64], int, int]:
    """Alternating exposure-weighted Poisson MLE profile estimator on sorted rows.

    Mirrors ``scripts/world/fit_release_world.py::fit_profiles``: usable rows are fixed from the
    initial fully in-stock profile so rows never cycle between iterations.
    """
    segment = group * 7 + dow
    order = np.argsort(segment, kind="stable")
    u_sorted = units[order]
    ins_sorted = ~oos[order]
    seg_sorted = segment[order]
    bounds = np.searchsorted(seg_sorted, np.arange(n_groups * 7 + 1))

    # Global and per-group fallbacks from fully in-stock rows only.
    all_full = ins_sorted.all(axis=1)
    global_shares = u_sorted[all_full].sum(axis=0)
    global_pi = (
        global_shares / global_shares.sum()
        if float(global_shares.sum()) > 0.0
        else np.full(HOURS_PER_DAY, 1.0 / HOURS_PER_DAY, dtype=np.float64)
    )
    pi = np.empty((n_groups, 7, HOURS_PER_DAY), dtype=np.float64)
    for g in range(n_groups):
        g_start = bounds[g * 7]
        g_end = bounds[(g + 1) * 7]
        g_full = ins_sorted[g_start:g_end].all(axis=1)
        g_shares = u_sorted[g_start:g_end][g_full].sum(axis=0)
        g_pi = g_shares / g_shares.sum() if float(g_shares.sum()) > 0.0 else global_pi
        for d in range(7):
            s = g * 7 + d
            a, b = int(bounds[s]), int(bounds[s + 1])
            full = ins_sorted[a:b].all(axis=1)
            shares = u_sorted[a:b][full].sum(axis=0)
            pi[g, d] = shares / shares.sum() if float(shares.sum()) > 0.0 else g_pi

    usable = np.zeros(u_sorted.shape[0], dtype=bool)
    for s in range(n_groups * 7):
        a, b = int(bounds[s]), int(bounds[s + 1])
        if a < b:
            usable[a:b] = (ins_sorted[a:b] * pi[s // 7, s % 7]).sum(axis=1) >= MIN_PROFILE_MASS

    iterations = 0
    for iteration in range(1, _MAX_PROFILE_ITERS + 1):
        iterations = iteration
        new_pi = pi.copy()
        for s in range(n_groups * 7):
            a, b = int(bounds[s]), int(bounds[s + 1])
            if a == b:
                continue
            profile = pi[s // 7, s % 7]
            ins = ins_sorted[a:b]
            u = u_sorted[a:b]
            mass = (ins * profile).sum(axis=1)
            valid = usable[a:b] & (mass > 0.0)
            if not np.any(valid):
                continue
            lev = np.where(valid, (u * ins).sum(axis=1) / np.where(valid, mass, 1.0), np.nan)
            rec = np.where(ins, u, np.maximum(u, profile[None, :] * np.nan_to_num(lev)[:, None]))
            shares = rec[valid].sum(axis=0)
            if float(shares.sum()) > 0.0:
                new_pi[s // 7, s % 7] = shares / shares.sum()
        moved = float(np.abs(new_pi - pi).max())
        pi = new_pi
        if moved < _PROFILE_TOL:
            break
    else:
        logger.warning(
            "exposure_profile did not converge below %.1e in %d iterations",
            _PROFILE_TOL,
            _MAX_PROFILE_ITERS,
        )
    return pi, iterations, int(usable.sum())


def _compute_bias_vs_planted(
    recovered_hourly: npt.NDArray[np.int64],
    true_hourly: npt.NDArray[np.int64],
    oos_hourly: npt.NDArray[np.bool_],
) -> dict[str, float]:
    rec_f = recovered_hourly.astype(np.float64)
    true_f = true_hourly.astype(np.float64)
    true_total = float(true_f.sum())
    daily_bias = float((rec_f.sum() - true_total) / true_total) if true_total > 0.0 else 0.0
    daily_wape = (
        float(np.abs(rec_f.sum(axis=-1) - true_f.sum(axis=-1)).sum() / true_total)
        if true_total > 0.0
        else 0.0
    )
    oos_true = float(true_f[oos_hourly].sum())
    oos_bias = (
        float((rec_f[oos_hourly] - true_f[oos_hourly]).sum() / oos_true) if oos_true > 0.0 else 0.0
    )
    oos_wape = (
        float(np.abs(rec_f[oos_hourly] - true_f[oos_hourly]).sum() / oos_true)
        if oos_true > 0.0
        else 0.0
    )
    return {
        "day_total_bias": daily_bias,
        "daily_wape": daily_wape,
        "oos_hour_bias": oos_bias,
        "oos_hour_wape": oos_wape,
        "oos_unit_share": oos_true / true_total if true_total > 0.0 else 0.0,
    }


def recover_demand(
    cohort: CohortData,
    mode: str,
    seed: int = 20261223,
    *,
    planted_true_hourly: npt.NDArray[np.int64] | None = None,
    own_profile_min_series: int = DEFAULT_OWN_PROFILE_MIN_SERIES,
    as_of_hour: int | None = None,
    x_max_daily: npt.NDArray[np.float64] | float | None = None,
    x_max_source: str | None = None,
) -> RecoveredDemand:
    """Recover non-negative integer hourly demand under the requested censoring mode.

    ``exposure_profile`` fits intraday profiles strictly on ``days < cohort.splits.val_start``.
    When ``as_of_hour`` is provided (causal online mode), day-``d`` level estimation and
    imputation strictly ignore hours ``>= as_of_hour`` so post-stockout hours of day ``d`` can
    never leak backward into earlier hours. Censored hours use exact truncated Poisson conditional
    means ``E[D | D >= s, lam]`` with seeded stochastic rounding to remove convex boundary bias.
    """
    if mode not in CENSORING_MODES:
        raise ValueError(f"Unknown censoring mode {mode!r}; expected one of {CENSORING_MODES}")
    if as_of_hour is not None and (
        isinstance(as_of_hour, bool) or not 0 <= int(as_of_hour) <= HOURS_PER_DAY
    ):
        raise ValueError(f"as_of_hour must lie in [0, {HOURS_PER_DAY}], got {as_of_hour!r}")
    if x_max_daily is not None and (not isinstance(x_max_source, str) or not x_max_source.strip()):
        raise ValueError("x_max_source must be supplied as a non-empty string with x_max_daily")

    sales = np.maximum(cohort.hours_sale_units, 0.0)
    oos_h = cohort.oos
    instock_h = ~oos_h
    hour_mask = (
        (np.arange(HOURS_PER_DAY) < int(as_of_hour))[None, None, :]
        if as_of_hour is not None
        else np.ones((1, 1, HOURS_PER_DAY), dtype=bool)
    )
    instock_obs = instock_h & hour_mask
    oos_day: npt.NDArray[np.bool_] = np.asarray(oos_h.any(axis=-1), dtype=np.bool_)
    raw_daily = sales.sum(axis=-1)
    obs_int = np.rint(sales).astype(np.int64)
    rng = np.random.default_rng(seed)

    overnight_mask = np.zeros(HOURS_PER_DAY, dtype=bool)
    overnight_mask[:6] = True
    overnight_mask[22:] = True
    total_oos_hours = int(oos_h.sum())
    overnight_oos_hours = int(oos_h[:, :, overnight_mask].sum())
    overnight_oos_hour_share = overnight_oos_hours / total_oos_hours if total_oos_hours > 0 else 0.0
    can_recover = np.ones(oos_day.shape, dtype=bool)
    unrecoverable = 0
    diagnostics: dict[str, Any] = {
        "causal_as_of_hour": None if as_of_hour is None else int(as_of_hour),
        "exact_truncated_poisson": True,
        "overnight_oos_hour_share": overnight_oos_hour_share,
    }

    if mode == "synthetic_planted":
        if planted_true_hourly is None:
            raise ValueError(
                "mode='synthetic_planted' requires planted_true_hourly from "
                "build_synthetic_planted_cohort()"
            )
        hourly = np.maximum(np.asarray(planted_true_hourly, dtype=np.int64), 0)
        notes = "Exact planted latent hourly Poisson demand (known ground truth)."
    elif mode == "no_recovery":
        hourly = obs_int
        can_recover = ~oos_day
        unrecoverable = int(oos_day.sum())
        notes = (
            "Observed sales only (np.rint on non-negative sales/UNIT); no imputation on OOS hours."
        )
    elif mode == "uniform_fill":
        instock_cnt = instock_obs.sum(axis=-1, keepdims=True)
        instock_sum = (sales * instock_obs).sum(axis=-1, keepdims=True)
        can_recover = (instock_cnt[:, :, 0] > 0)
        hourly_mean = np.where(instock_cnt > 0, instock_sum / np.maximum(instock_cnt, 1), 0.0)
        oos_target = oos_h & hour_mask
        cond_mean = sales.copy()
        if bool(oos_target.any()):
            lam_target = np.broadcast_to(hourly_mean, sales.shape)
            cond_mean[oos_target] = truncated_poisson_mean_array(
                obs_int[oos_target], lam_target[oos_target]
            )
        rounded_imp = _stochastic_round_nonneg(cond_mean, rng)
        hourly = np.where(oos_target, rounded_imp, obs_int)
        unrecoverable = int((oos_day & (~can_recover)).sum())
        full_oos_days = int((instock_cnt == 0).sum())
        notes = (
            "Uniform fill: OOS hours filled via exact truncated Poisson mean E[D|D>=s, lam] "
            f"using causal in-stock hourly mean (as_of_hour={as_of_hour}, seed={seed}); "
            f"all_oos_series_days={full_oos_days}; "
            f"overnight_oos_hour_share={overnight_oos_hour_share:.4f} "
            f"({overnight_oos_hours}/{total_oos_hours})."
        )
    else:
        # exposure_profile: fit pi strictly on train days [0, val_start).
        val_start = cohort.splits.val_start
        groups, group_names = _category_groups(
            cohort.category_ids, min_series=own_profile_min_series
        )
        n_groups = len(group_names)
        n_series, n_days, _ = sales.shape

        train_units = sales[:, :val_start, :].reshape(n_series * val_start, HOURS_PER_DAY)
        train_oos = oos_h[:, :val_start, :].reshape(n_series * val_start, HOURS_PER_DAY)
        train_group = np.repeat(groups, val_start)
        train_dow = np.tile(cohort.dow[:val_start], n_series)
        pi, iterations, usable_train = _fit_exposure_profiles(
            train_units, train_oos, train_group, train_dow, n_groups
        )

        # Apply fixed train-only profile; when as_of_hour is set, ignore hours >= as_of_hour.
        pi_sd = pi[groups[:, None], cohort.dow[None, :]]  # (S, D, 24)
        mass = (instock_obs * pi_sd).sum(axis=-1)  # (S, D)
        can_recover = mass >= MIN_PROFILE_MASS
        level = np.where(
            can_recover,
            (sales * instock_obs).sum(axis=-1) / np.where(can_recover, mass, 1.0),
            0.0,
        )
        oos_target = oos_h & hour_mask & can_recover[:, :, None]
        cond_mean = sales.copy()
        if bool(oos_target.any()):
            lam_target = level[:, :, None] * pi_sd
            cond_mean[oos_target] = truncated_poisson_mean_array(
                obs_int[oos_target], lam_target[oos_target]
            )
        rounded_imp = _stochastic_round_nonneg(cond_mean, rng)
        hourly = np.where(oos_target, rounded_imp, obs_int)
        unrecoverable = int((oos_day & (~can_recover)).sum())
        if as_of_hour is None:
            diagnostics["day_d_causality_warning"] = (
                "as_of_hour not set: offline recovery uses all in-stock hours of day d."
            )
        notes = (
            f"Exposure-weighted profile MLE fit strictly on days < {val_start} "
            f"(groups={group_names}, iters={iterations}, usable_train_rows={usable_train}, "
            f"min_profile_mass={MIN_PROFILE_MASS}, as_of_hour={as_of_hour}, "
            f"unrecoverable_oos_series_days={unrecoverable}, "
            f"overnight_oos_hour_share={overnight_oos_hour_share:.4f} "
            f"({overnight_oos_hours}/{total_oos_hours})); "
            f"exact truncated Poisson mean with seeded stochastic rounding (seed={seed})."
        )

    diagnostics["unrecoverable_oos_series_days"] = unrecoverable
    x_min_out: npt.NDArray[np.float64] | None = None
    x_max_out: npt.NDArray[np.float64] | None = None
    unrec_mask_out: npt.NDArray[np.bool_] = oos_day & (~can_recover)
    if x_max_daily is not None and x_max_source is not None:
        bounds = build_censored_bounds(
            sales,
            oos_h,
            x_max_daily=x_max_daily,
            x_max_source=x_max_source,
            as_of_hour=as_of_hour,
            can_recover=can_recover,
        )
        x_min_out = bounds["x_min_daily"]
        x_max_out = bounds["x_max_daily"]
        unrec_mask_out = bounds["unrecoverable_mask"]
        diagnostics["partial_id_bounds_present"] = True
    else:
        diagnostics["partial_id_bounds_present"] = False
        if unrecoverable > 0:
            diagnostics["partial_id_warning"] = (
                f"{unrecoverable} censored series-days have can_recover=False without declared "
                "x_max_daily; do NOT equate raw sales to true demand."
            )

    bias: dict[str, float] | None = None
    if planted_true_hourly is not None:
        bias = _compute_bias_vs_planted(hourly, planted_true_hourly, oos_h)

    daily = hourly.sum(axis=-1).astype(np.float64)
    return RecoveredDemand(
        hourly_units=hourly,
        daily_units=daily,
        raw_daily_units=raw_daily,
        oos=oos_day,
        mode=mode,
        notes=notes,
        planted_true_hourly=planted_true_hourly,
        bias_vs_planted=bias,
        x_min_daily=x_min_out,
        x_max_daily=x_max_out,
        unrecoverable_mask=unrec_mask_out,
        x_max_source=None if x_max_source is None else x_max_source.strip(),
        causal_as_of_hour=None if as_of_hour is None else int(as_of_hour),
        diagnostics=diagnostics,
    )


def _base_intraday_profiles(n_cats: int) -> npt.NDArray[np.float64]:
    hours = np.arange(HOURS_PER_DAY, dtype=np.float64)
    profiles = np.empty((n_cats, HOURS_PER_DAY), dtype=np.float64)
    for c in range(n_cats):
        morning_shift = 0.7 * (c - 1)
        evening_shift = 0.5 * (1 - c)
        curve = (
            0.06
            + 0.9 * np.exp(-0.5 * ((hours - (9.5 + morning_shift)) / 2.0) ** 2)
            + 1.3 * np.exp(-0.5 * ((hours - (18.5 + evening_shift)) / 2.3) ** 2)
            + 0.35 * np.exp(-0.5 * ((hours - 13.5) / 2.2) ** 2)
        )
        # Very quiet overnight hours (00:00-05:00) matching fresh dark-store traffic.
        curve[:5] *= 0.12
        curve[23] *= 0.35
        profiles[c] = curve / curve.sum()
    return profiles


def build_synthetic_planted_cohort(
    n_stores: int = 8,
    series_per_store: int = 15,
    total_days: int = 90,
    seed: int = 20261223,
    train_days: int = 54,
    fit_start_day: int = 14,
    val_days: int = 14,
    *,
    false_flag_rate: float = 0.0,
    ira_error_units: int = 0,
) -> tuple[CohortData, npt.NDArray[np.int64]]:
    """Generate a synthetic cohort with known latent hourly Poisson demand and MNAR stockouts.

    Signal components:
      - Category-specific intraday demand shape + weekday seasonality
      - Stationary AR(1) day-level persistence (store-level + item-level shocks)
      - Discount, holiday, and activity multiplicative lift
      - MNAR stockout masking distinguishing exact sellout (``cum == cap``, zero lost) from true
        censoring (``cum > cap``), plus optional false stockout flags and IRA unit perturbations.
    """
    if not (math.isfinite(false_flag_rate) and 0.0 <= false_flag_rate < 1.0):
        raise ValueError(f"false_flag_rate must lie in [0, 1), got {false_flag_rate!r}")
    if isinstance(ira_error_units, bool) or int(ira_error_units) < 0:
        raise ValueError(f"ira_error_units must be an int >= 0, got {ira_error_units!r}")
    splits = SplitBoundaries(
        train_start=0,
        fit_start=fit_start_day,
        val_start=train_days,
        eval_start=train_days + val_days,
        total_days=total_days,
    )
    rng = np.random.default_rng(seed)
    n_series = n_stores * series_per_store
    n_cats = 4

    store_ids = np.repeat(np.arange(1, n_stores + 1, dtype=np.int64), series_per_store)
    product_ids = np.tile(np.arange(1, series_per_store + 1, dtype=np.int64), n_stores)
    category_ids = ((store_ids + product_ids) % n_cats).astype(np.int64)

    # Start on a Monday so dow[0] == 0.
    start_date = pd.Timestamp("2024-03-04")
    date_index = pd.date_range(start_date, periods=total_days, freq="D")
    dates = date_index.strftime("%Y-%m-%d").to_numpy(dtype=np.str_)
    dow = date_index.dayofweek.to_numpy(dtype=np.int64)

    weekday_mult = np.array([0.92, 0.90, 0.93, 0.97, 1.08, 1.14, 1.06], dtype=np.float64)
    weekday_mult = weekday_mult / weekday_mult.mean()
    intraday = _base_intraday_profiles(n_cats)

    # Skewed series base daily demand rates (median ~10 units/day so series are informative).
    base_rate = np.exp(rng.normal(loc=np.log(10.0), scale=0.55, size=n_series))
    base_rate = np.clip(base_rate, 3.0, 60.0)

    # Stationary AR(1) shocks in log space (store-shared + item-specific).
    phi_store = 0.55
    sigma_store = 0.14
    store_eps = sigma_store * np.sqrt(1.0 - phi_store**2)
    z_store = np.zeros((n_stores, total_days), dtype=np.float64)
    z_store[:, 0] = rng.normal(0.0, sigma_store, size=n_stores)
    for t in range(1, total_days):
        z_store[:, t] = phi_store * z_store[:, t - 1] + rng.normal(0.0, store_eps, size=n_stores)

    phi_item = 0.65
    sigma_item = 0.22
    item_eps = sigma_item * np.sqrt(1.0 - phi_item**2)
    z_item = np.zeros((n_series, total_days), dtype=np.float64)
    z_item[:, 0] = rng.normal(0.0, sigma_item, size=n_series)
    for t in range(1, total_days):
        z_item[:, t] = phi_item * z_item[:, t - 1] + rng.normal(0.0, item_eps, size=n_series)

    # Exogenous calendar/promo flags with realistic short promo spells.
    holiday_day = (rng.random(total_days) < 0.06).astype(np.int64)
    holiday_flag = np.broadcast_to(holiday_day[None, :], (n_series, total_days)).copy()

    # FreshRetailNet encodes discount as a price multiplier (1.0 = full price, 0.7..0.9 = promo).
    discount = np.ones((n_series, total_days), dtype=np.float64)
    activity_flag = np.zeros((n_series, total_days), dtype=np.int64)
    for s in range(n_series):
        t = 0
        while t < total_days:
            if rng.random() < 0.06:
                spell = int(rng.integers(2, 5))
                price_mult = float(rng.choice([0.70, 0.80, 0.85, 0.90]))
                discount[s, t : min(total_days, t + spell)] = price_mult
                activity_flag[s, t : min(total_days, t + spell)] = int(rng.random() < 0.7)
                t += spell + int(rng.integers(2, 7))
            else:
                t += 1

    # Mean-centered log lift keeps base rate close to unconditional mean.
    store_idx = store_ids - 1
    log_lift = (
        z_store[store_idx]
        + z_item
        + 1.6 * (1.0 - discount)
        + 0.22 * holiday_flag.astype(np.float64)
        + 0.14 * activity_flag.astype(np.float64)
    )
    daily_mu = base_rate[:, None] * weekday_mult[dow][None, :] * np.exp(log_lift)
    hourly_mu = daily_mu[:, :, None] * intraday[category_ids][:, None, :]
    true_hourly = rng.poisson(hourly_mu).astype(np.int64)

    # MNAR stockout masking: distinguish exact sellout (cum == cap) from true censoring (cum > cap).
    usual = base_rate[:, None] * weekday_mult[dow][None, :]
    cap = np.maximum(
        1, np.rint(usual * rng.uniform(0.55, 1.40, size=(n_series, total_days)))
    ).astype(np.int64)
    if ira_error_units > 0:
        ira_err = rng.integers(
            -int(ira_error_units),
            int(ira_error_units) + 1,
            size=(n_series, total_days),
            dtype=np.int64,
        )
        cap_actual = np.maximum(1, cap + ira_err)
    else:
        cap_actual = cap

    cum = np.cumsum(true_hourly, axis=-1)
    prev_cum = np.concatenate(
        [np.zeros((n_series, total_days, 1), dtype=np.int64), cum[:, :, :-1]], axis=-1
    )
    cap_3d = cap_actual[:, :, None]
    true_censored = cum > cap_3d
    exact_sellout_days = int(((cum[:, :, -1] == cap_actual) & (~true_censored.any(axis=-1))).sum())
    # Before crossing: full true sales. Crossing hour: remaining shelf stock. After crossing: 0.
    observed_units = np.where(
        prev_cum >= cap_3d,
        0,
        np.where(cum >= cap_3d, cap_3d - prev_cum, true_hourly),
    ).astype(np.float64)
    oos = true_censored.copy()
    if false_flag_rate > 0.0:
        false_flags = (~oos) & (rng.random(size=oos.shape) < float(false_flag_rate))
        oos = oos | false_flags

    cohort = CohortData(
        store_ids=store_ids,
        product_ids=product_ids,
        category_ids=category_ids,
        dates=dates,
        dow=dow,
        hours_sale_units=observed_units,
        oos=oos,
        discount=discount,
        holiday_flag=holiday_flag,
        activity_flag=activity_flag,
        splits=splits,
        source_kind="synthetic_planted",
        source_sha256={
            "generator": "synthetic_planted_v2",
            "seed": str(seed),
            "false_flag_rate": str(false_flag_rate),
            "ira_error_units": str(ira_error_units),
            "exact_sellout_series_days": str(exact_sellout_days),
        },
    )
    logger.info(
        "Built synthetic planted cohort: %d stores x %d SKUs, %d days, oos_day_share=%.3f",
        n_stores,
        series_per_store,
        total_days,
        float(oos.any(axis=-1).mean()),
    )
    return cohort, true_hourly
