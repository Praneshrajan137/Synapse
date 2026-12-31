"""Causal demand censoring recovery modes and synthetic planted-truth cohort generator.

Stage 1 fits category-by-weekday intraday profiles and baseline rates strictly on training
days ``d < cohort.splits.val_start`` (Jain, Rudi and Wang 2015), then tracks a causal EWMA
rate ratio using only past days ``< d``. Stage 2 imputes each censored hour ``h`` causally
from in-stock hours ``< h`` blended with the Stage-1 prior via ``PRIOR_SHRINKAGE_MASS``
exposure mass, using exact truncated Poisson means and full-array stochastic rounding.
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
PRIOR_SHRINKAGE_MASS: Final[float] = 0.10
DEFAULT_OWN_PROFILE_MIN_SERIES: Final[int] = 10
_MAX_PROFILE_ITERS: Final[int] = 500
_PROFILE_TOL: Final[float] = 1e-9
_EWMA_GAIN: Final[float] = 0.35
_EWMA_MIN_MASS: Final[float] = 0.15


def truncated_poisson_mean(obs_s: int, lam: float) -> float:
    """Exact conditional mean ``E[D | D >= obs_s]`` for ``D ~ Poisson(lam)``."""
    s, rate = int(obs_s), float(lam)
    if s <= 0:
        return max(rate, 0.0)
    if not math.isfinite(rate) or rate <= 0.0:
        return float(s)
    log_rate = math.log(rate)
    if s <= rate + 20.0 * math.sqrt(rate) + 30.0:
        cdf_prev, p_sm1, log_p = 0.0, 0.0, -rate
        for k in range(s):
            pk = math.exp(log_p) if log_p > -745.0 else 0.0
            cdf_prev, p_sm1 = (cdf_prev + pk, p_sm1) if k < s - 1 else (cdf_prev, pk)
            log_p += log_rate - math.log(k + 1)
        tail = 1.0 - (cdf_prev + p_sm1)
        if tail > 1e-12:
            return max(float(s), rate * (1.0 + p_sm1 / tail))
    log_ps = s * log_rate - rate - math.lgamma(s + 1.0)
    denom = numer = 0.0
    log_pk = log_ps
    for j in range(512):
        rel = math.exp(log_pk - log_ps) if (log_pk - log_ps) > -745.0 else 0.0
        denom += rel
        numer += (s + j) * rel
        if j > 0 and rel <= 1e-15 * denom:
            break
        log_pk += log_rate - math.log(s + j + 1)
    return max(float(s), numer / denom) if denom > 0.0 else float(s)


def truncated_poisson_mean_array(
    obs_s: npt.NDArray[np.int64], lam: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Elementwise exact ``E[D | D >= obs_s, lam]`` across matching arrays."""
    s_arr = np.maximum(np.asarray(obs_s, dtype=np.int64), 0)
    lam_arr = np.maximum(np.asarray(lam, dtype=np.float64), 0.0)
    if s_arr.shape != lam_arr.shape:
        raise ValueError(f"obs_s shape {s_arr.shape} != lam shape {lam_arr.shape}")
    out = lam_arr.copy()
    for idx in zip(*np.nonzero(s_arr > 0), strict=True):
        out[idx] = truncated_poisson_mean(int(s_arr[idx]), float(lam_arr[idx]))
    return out


def _validate_aoh(as_of_hour: int | None) -> int | None:
    if as_of_hour is None:
        return None
    if isinstance(as_of_hour, bool) or not 0 <= int(as_of_hour) <= HOURS_PER_DAY:
        raise ValueError(f"as_of_hour must lie in [0, {HOURS_PER_DAY}], got {as_of_hour!r}")
    return int(as_of_hour)


def _freeze(array: np.ndarray[Any, Any], dtype: Any) -> np.ndarray[Any, Any]:
    out = np.ascontiguousarray(array, dtype=dtype).copy()
    out.setflags(write=False)
    return out


def _sround(vals: npt.NDArray[np.float64], rng: np.random.Generator) -> npt.NDArray[np.int64]:
    c = np.maximum(vals, 0.0)
    fl = np.floor(c)
    return (fl.astype(np.int64) + (rng.random(c.shape) < (c - fl)).astype(np.int64)).astype(np.int64)  # noqa: E501


def build_censored_bounds(
    sales_hourly: npt.NDArray[np.float64],
    oos_hourly: npt.NDArray[np.bool_],
    *,
    x_max_daily: npt.NDArray[np.float64] | float,
    x_max_source: str,
    as_of_hour: int | None = None,
    can_recover: npt.NDArray[np.bool_] | None = None,
) -> dict[str, Any]:
    """Construct explicit partial-identification daily bounds ``[x_min, x_max]``."""
    sales = np.maximum(np.asarray(sales_hourly, dtype=np.float64), 0.0)
    oos = np.asarray(oos_hourly, dtype=bool)
    if sales.ndim != 3 or sales.shape[2] != HOURS_PER_DAY or oos.shape != sales.shape:
        raise ValueError(f"Expected matching (S, D, 24) arrays, got {sales.shape}, {oos.shape}")
    if not isinstance(x_max_source, str) or not x_max_source.strip():
        raise ValueError("x_max_source must be a non-empty provenance string")
    sd = sales.shape[:2]
    xmax = np.broadcast_to(np.asarray(x_max_daily, dtype=np.float64), sd).copy()
    if not bool(np.all(np.isfinite(xmax))) or bool(np.any(xmax < 0.0)):
        raise ValueError("x_max_daily must be finite and non-negative")
    aoh = _validate_aoh(as_of_hour)
    win = np.ones((1, 1, HOURS_PER_DAY), dtype=bool) if aoh is None else (np.arange(HOURS_PER_DAY) < aoh)[None, None, :]  # noqa: E501
    x_min, is_cens = (sales * win).sum(axis=-1), (oos & win).any(axis=-1)
    if can_recover is None:
        unrec_mask = np.zeros(sd, dtype=bool)
    else:
        cr = np.asarray(can_recover, dtype=bool)
        if cr.shape != sd:
            raise ValueError(f"can_recover shape {cr.shape} != {sd}")
        unrec_mask = is_cens & (~cr)
    return {
        "x_min_daily": x_min, "x_max_daily": np.where(is_cens, np.maximum(x_min, xmax), x_min),
        "is_censored": is_cens, "unrecoverable_mask": unrec_mask,
        "x_max_source": x_max_source.strip(), "as_of_hour": aoh,
    }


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
        h, d = _freeze(self.hourly_units, np.int64), _freeze(self.daily_units, np.float64)
        rd, oos = _freeze(self.raw_daily_units, np.float64), _freeze(self.oos, np.bool_)
        if h.ndim != 3 or h.shape[2] != HOURS_PER_DAY or np.any(h < 0):
            raise ValueError(f"Invalid hourly_units shape/sign: {h.shape}")
        sd = h.shape[:2]
        if d.shape != sd or rd.shape != sd or oos.shape != sd:
            raise ValueError(f"daily/raw/oos shapes must equal {sd}")
        p = None if self.planted_true_hourly is None else _freeze(self.planted_true_hourly, np.int64)  # noqa: E501
        if p is not None and p.shape != h.shape:
            raise ValueError(f"planted_true_hourly shape {p.shape} != {h.shape}")
        xn = None if self.x_min_daily is None else _freeze(self.x_min_daily, np.float64)
        xx = None if self.x_max_daily is None else _freeze(self.x_max_daily, np.float64)
        ur = None if self.unrecoverable_mask is None else _freeze(self.unrecoverable_mask, np.bool_)
        if any(a is not None and a.shape != sd for a in (xn, xx, ur)):
            raise ValueError(f"bound/unrecoverable masks must have shape {sd}")
        b = None if self.bias_vs_planted is None else dict(self.bias_vs_planted)
        for k, v in (("hourly_units", h), ("daily_units", d), ("raw_daily_units", rd), ("oos", oos), ("planted_true_hourly", p), ("bias_vs_planted", b), ("x_min_daily", xn), ("x_max_daily", xx), ("unrecoverable_mask", ur), ("diagnostics", dict(self.diagnostics))):  # noqa: E501
            object.__setattr__(self, k, v)


def _category_groups(
    category_ids: npt.NDArray[np.int64], min_series: int = DEFAULT_OWN_PROFILE_MIN_SERIES
) -> tuple[npt.NDArray[np.int64], list[str]]:
    unique, counts = np.unique(category_ids, return_counts=True)
    own = sorted(int(c) for c, cnt in zip(unique, counts, strict=True) if int(cnt) >= min_series)
    idx_map = {c: k for k, c in enumerate(own)}
    groups = np.array([idx_map.get(int(c), len(own)) for c in category_ids], dtype=np.int64)
    return groups, [f"cat{c:02d}" for c in own] + ["other"]


def _fit_exposure_profiles(
    units: npt.NDArray[np.float64], oos: npt.NDArray[np.bool_],
    group: npt.NDArray[np.int64], dow: npt.NDArray[np.int64], n_groups: int,
) -> tuple[npt.NDArray[np.float64], int, int]:
    """Alternating exposure-weighted Poisson MLE profile estimator on training rows."""
    seg = group * 7 + dow
    order = np.argsort(seg, kind="stable")
    u_s, ins_s, seg_s = units[order], ~oos[order], seg[order]
    bnds = np.searchsorted(seg_s, np.arange(n_groups * 7 + 1))
    g_sum = u_s[ins_s.all(axis=1)].sum(axis=0)
    glob_pi = g_sum / g_sum.sum() if float(g_sum.sum()) > 0.0 else np.full(HOURS_PER_DAY, 1.0 / HOURS_PER_DAY)  # noqa: E501
    pi = np.empty((n_groups, 7, HOURS_PER_DAY), dtype=np.float64)
    for g in range(n_groups):
        ga, gb = int(bnds[g * 7]), int(bnds[(g + 1) * 7])
        gs = u_s[ga:gb][ins_s[ga:gb].all(axis=1)].sum(axis=0)
        g_pi = gs / gs.sum() if float(gs.sum()) > 0.0 else glob_pi
        for d in range(7):
            a, b = int(bnds[g * 7 + d]), int(bnds[g * 7 + d + 1])
            sh = u_s[a:b][ins_s[a:b].all(axis=1)].sum(axis=0)
            pi[g, d] = sh / sh.sum() if float(sh.sum()) > 0.0 else g_pi
    usable = np.zeros(u_s.shape[0], dtype=bool)
    for s in range(n_groups * 7):
        a, b = int(bnds[s]), int(bnds[s + 1])
        if a < b:
            usable[a:b] = (ins_s[a:b] * pi[s // 7, s % 7]).sum(axis=1) >= MIN_PROFILE_MASS
    iters = 0
    for it in range(1, _MAX_PROFILE_ITERS + 1):
        iters, new_pi = it, pi.copy()
        for s in range(n_groups * 7):
            a, b = int(bnds[s]), int(bnds[s + 1])
            if a == b:
                continue
            prof, ins, u = pi[s // 7, s % 7], ins_s[a:b], u_s[a:b]
            mass = (ins * prof).sum(axis=1)
            valid = usable[a:b] & (mass > 0.0)
            if not np.any(valid):
                continue
            lev = np.where(valid, (u * ins).sum(axis=1) / np.where(valid, mass, 1.0), 0.0)
            sh = np.where(ins, u, np.maximum(u, prof[None, :] * lev[:, None]))[valid].sum(axis=0)
            if float(sh.sum()) > 0.0:
                new_pi[s // 7, s % 7] = sh / sh.sum()
        moved = float(np.abs(new_pi - pi).max())
        pi = new_pi
        if moved < _PROFILE_TOL:
            break
    else:
        logger.warning("exposure_profile did not converge in %d iters", _MAX_PROFILE_ITERS)
    return pi, iters, int(usable.sum())


def _fit_causal_prior_mu(
    sales: npt.NDArray[np.float64], instock_h: npt.NDArray[np.bool_],
    pi_sd: npt.NDArray[np.float64], groups: npt.NDArray[np.int64],
    dow: npt.NDArray[np.int64], n_groups: int, val_start: int,
) -> npt.NDArray[np.float64]:
    """Stage-1 daily prior rate fit on ``days < val_start`` + causal EWMA from ``< d``."""
    n_series, n_days, _ = sales.shape
    tr_obs = (sales[:, :val_start, :] * instock_h[:, :val_start, :]).sum(axis=-1)
    tr_mass = (instock_h[:, :val_start, :] * pi_sd[:, :val_start, :]).sum(axis=-1)
    glob = float(tr_obs.sum()) / max(float(tr_mass.sum()), 1e-6)
    g_vals = [
        float(tr_obs[groups == g].sum()) / float(tr_mass[groups == g].sum())
        if bool((groups == g).any()) and float(tr_mass[groups == g].sum()) > 0.0 else glob
        for g in range(n_groups)
    ]
    g_rate = np.asarray(g_vals, dtype=np.float64)
    s_rate = (tr_obs.sum(axis=1) + 0.5 * g_rate[groups]) / (tr_mass.sum(axis=1) + 0.5)
    dow_m, tr_dow = np.ones(7, dtype=np.float64), dow[:val_start]
    for _ in range(3):
        for dd in range(7):
            dm = tr_dow == dd
            den = float((s_rate[:, None] * tr_mass[:, dm]).sum()) if bool(dm.any()) else 0.0
            if den > 0.0:
                dow_m[dd] = float(tr_obs[:, dm].sum()) / den
        eff_m = (dow_m[tr_dow][None, :] * tr_mass).sum(axis=1)
        s_rate = (tr_obs.sum(axis=1) + 0.5 * g_rate[groups]) / (eff_m + 0.5)
    mu_0 = np.maximum(s_rate[:, None] * dow_m[dow][None, :], 1e-4)
    obs_all, mass_all = (sales * instock_h).sum(axis=-1), (instock_h * pi_sd).sum(axis=-1)
    prior_mu = np.empty((n_series, n_days), dtype=np.float64)
    ratio = np.ones(n_series, dtype=np.float64)
    for d in range(n_days):
        prior_mu[:, d] = np.maximum(mu_0[:, d] * ratio, 1e-4)
        m_d = mass_all[:, d]
        w = np.clip(_EWMA_GAIN * m_d, 0.0, _EWMA_GAIN)
        r_d = np.where(m_d > _EWMA_MIN_MASS, obs_all[:, d] / np.maximum(m_d * mu_0[:, d], 1e-6), ratio)  # noqa: E501
        ratio = (1.0 - w) * ratio + w * np.clip(r_d, 0.25, 4.0)
    return prior_mu


def _bias_vs_planted(
    rec_h: npt.NDArray[np.int64], true_h: npt.NDArray[np.int64], oos_h: npt.NDArray[np.bool_]
) -> dict[str, float]:
    rf, tf = rec_h.astype(np.float64), true_h.astype(np.float64)
    tot, oos_t = float(tf.sum()), float(tf[oos_h].sum())
    return {
        "day_total_bias": float((rf.sum() - tot) / tot) if tot > 0.0 else 0.0,
        "daily_wape": float(np.abs(rf.sum(axis=-1) - tf.sum(axis=-1)).sum() / tot) if tot > 0.0 else 0.0,  # noqa: E501
        "oos_hour_bias": float((rf[oos_h] - tf[oos_h]).sum() / oos_t) if oos_t > 0.0 else 0.0,
        "oos_hour_wape": float(np.abs(rf[oos_h] - tf[oos_h]).sum() / oos_t) if oos_t > 0.0 else 0.0,
        "oos_unit_share": oos_t / tot if tot > 0.0 else 0.0,
    }


def _recover_exposure_profile(
    sales: npt.NDArray[np.float64], oos_h: npt.NDArray[np.bool_],
    instock_h: npt.NDArray[np.bool_], instock_obs: npt.NDArray[np.bool_],
    oos_target: npt.NDArray[np.bool_], obs_int: npt.NDArray[np.int64],
    cohort: CohortData, rng: np.random.Generator, min_series: int, aoh: int | None,
) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.bool_], int, str]:
    n_series, n_days, _ = sales.shape
    vs = cohort.splits.val_start
    groups, g_names = _category_groups(cohort.category_ids, min_series=min_series)
    pi, iters, usable = _fit_exposure_profiles(
        sales[:, :vs, :].reshape(n_series * vs, HOURS_PER_DAY),
        oos_h[:, :vs, :].reshape(n_series * vs, HOURS_PER_DAY),
        np.repeat(groups, vs), np.tile(cohort.dow[:vs], n_series), len(g_names),
    )
    pi_sd = pi[groups[:, None], cohort.dow[None, :]]
    prior_mu = _fit_causal_prior_mu(sales, instock_h, pi_sd, groups, cohort.dow, len(g_names), vs)
    can_rec = (instock_obs * pi_sd).sum(axis=-1) >= MIN_PROFILE_MASS
    # Strict causal prefix sums: hour h sees only in-stock hours strictly < h of day d.
    cum_s, cum_m = np.cumsum(sales * instock_obs, axis=-1), np.cumsum(instock_obs * pi_sd, axis=-1)
    s_pref = np.concatenate([np.zeros((n_series, n_days, 1)), cum_s[:, :, :-1]], axis=-1)
    m_pref = np.concatenate([np.zeros((n_series, n_days, 1)), cum_m[:, :, :-1]], axis=-1)
    lvl = (s_pref + PRIOR_SHRINKAGE_MASS * prior_mu[:, :, None]) / (m_pref + PRIOR_SHRINKAGE_MASS)
    cond = sales.copy()
    if bool(oos_target.any()):
        cond[oos_target] = truncated_poisson_mean_array(obs_int[oos_target], (lvl * pi_sd)[oos_target])  # noqa: E501
    hourly = np.where(oos_target, _sround(cond, rng), obs_int)
    low_days = int((oos_h.any(axis=-1) & (~can_rec)).sum())
    note = (
        f"Causal 2-stage exposure_profile fit on days < {vs} (groups={g_names}, iters={iters}, "
        f"usable={usable}, prior_k={PRIOR_SHRINKAGE_MASS}, as_of_hour={aoh}, "
        f"low_mass_prior_days={low_days})."
    )
    return hourly, can_rec, low_days, note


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
    """Recover non-negative integer hourly demand under the requested censoring mode."""
    if mode not in CENSORING_MODES:
        raise ValueError(f"Unknown censoring mode {mode!r}; expected one of {CENSORING_MODES}")
    aoh = _validate_aoh(as_of_hour)
    if x_max_daily is not None and (not isinstance(x_max_source, str) or not x_max_source.strip()):
        raise ValueError("x_max_source must be supplied as a non-empty string with x_max_daily")
    sales, oos_h = np.maximum(cohort.hours_sale_units, 0.0), cohort.oos
    instock_h = ~oos_h
    hmask = np.ones((1, 1, HOURS_PER_DAY), dtype=bool) if aoh is None else (np.arange(HOURS_PER_DAY) < aoh)[None, None, :]  # noqa: E501
    instock_obs, oos_target = instock_h & hmask, oos_h & hmask
    oos_day: npt.NDArray[np.bool_] = np.asarray(oos_h.any(axis=-1), dtype=np.bool_)
    obs_int, rng = np.rint(sales).astype(np.int64), np.random.default_rng(seed)
    tot_oos = int(oos_h.sum())
    overnight_h = int(oos_h[:, :, :6].sum() + oos_h[:, :, 22:].sum())
    diag: dict[str, Any] = {
        "causal_as_of_hour": aoh,
        "causal_prefix_recovery": mode == "exposure_profile",
        "prior_shrinkage_mass": PRIOR_SHRINKAGE_MASS if mode == "exposure_profile" else None,
        "exact_truncated_poisson": True,
        "overnight_oos_hour_share": overnight_h / tot_oos if tot_oos > 0 else 0.0,
    }
    can_rec = np.ones(oos_day.shape, dtype=bool)
    if mode == "synthetic_planted":
        if planted_true_hourly is None:
            raise ValueError("mode='synthetic_planted' requires planted_true_hourly")
        hourly = np.maximum(np.asarray(planted_true_hourly, dtype=np.int64), 0)
        notes = "Exact planted latent hourly Poisson demand (known ground truth)."
    elif mode == "no_recovery":
        hourly, can_rec = obs_int, ~oos_day
        notes = "Observed sales only; no imputation on OOS hours."
    elif mode == "uniform_fill":
        cnt = instock_obs.sum(axis=-1, keepdims=True)
        can_rec = cnt[:, :, 0] > 0
        h_mean = np.where(cnt > 0, (sales * instock_obs).sum(axis=-1, keepdims=True) / np.maximum(cnt, 1), 0.0)  # noqa: E501
        cond = sales.copy()
        if bool(oos_target.any()):
            lam = np.broadcast_to(h_mean, sales.shape)[oos_target]
            cond[oos_target] = truncated_poisson_mean_array(obs_int[oos_target], lam)
        hourly = np.where(oos_target, _sround(cond, rng), obs_int)
        notes = f"Uniform fill (as_of_hour={aoh}, seed={seed}, all_oos={int((cnt == 0).sum())})."
    else:
        hourly, can_rec, low_days, notes = _recover_exposure_profile(
            sales, oos_h, instock_h, instock_obs, oos_target,
            obs_int, cohort, rng, own_profile_min_series, aoh,
        )
        diag["prior_fallback_oos_series_days"] = low_days
    unrec_out = oos_day & (~can_rec)
    diag["unrecoverable_oos_series_days"] = int(unrec_out.sum())
    x_min_out: npt.NDArray[np.float64] | None = None
    x_max_out: npt.NDArray[np.float64] | None = None
    if x_max_daily is not None and x_max_source is not None:
        b = build_censored_bounds(
            sales, oos_h, x_max_daily=x_max_daily,
            x_max_source=x_max_source, as_of_hour=aoh, can_recover=can_rec,
        )
        x_min_out, x_max_out = b["x_min_daily"], b["x_max_daily"]
        unrec_out = b["unrecoverable_mask"]
        diag["partial_id_bounds_present"] = True
    else:
        diag["partial_id_bounds_present"] = False
    bias = None if planted_true_hourly is None else _bias_vs_planted(hourly, planted_true_hourly, oos_h)  # noqa: E501
    return RecoveredDemand(
        hourly_units=hourly, daily_units=hourly.sum(axis=-1).astype(np.float64),
        raw_daily_units=sales.sum(axis=-1), oos=oos_day, mode=mode, notes=notes,
        planted_true_hourly=planted_true_hourly, bias_vs_planted=bias,
        x_min_daily=x_min_out, x_max_daily=x_max_out, unrecoverable_mask=unrec_out,
        x_max_source=None if x_max_source is None else x_max_source.strip(),
        causal_as_of_hour=aoh, diagnostics=diag,
    )


def _base_intraday_profiles(n_cats: int) -> npt.NDArray[np.float64]:
    h = np.arange(HOURS_PER_DAY, dtype=np.float64)
    profiles = np.empty((n_cats, HOURS_PER_DAY), dtype=np.float64)
    for c in range(n_cats):
        curve = (
            0.06 + 0.9 * np.exp(-0.5 * ((h - (9.5 + 0.7 * (c - 1))) / 2.0) ** 2)
            + 1.3 * np.exp(-0.5 * ((h - (18.5 + 0.5 * (1 - c))) / 2.3) ** 2)
            + 0.35 * np.exp(-0.5 * ((h - 13.5) / 2.2) ** 2)
        )
        curve[:5], curve[23] = curve[:5] * 0.12, curve[23] * 0.35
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
    """Generate a synthetic cohort with known latent hourly Poisson demand and MNAR stockouts."""
    if not (math.isfinite(false_flag_rate) and 0.0 <= false_flag_rate < 1.0):
        raise ValueError(f"false_flag_rate must lie in [0, 1), got {false_flag_rate!r}")
    if isinstance(ira_error_units, bool) or int(ira_error_units) < 0:
        raise ValueError(f"ira_error_units must be an int >= 0, got {ira_error_units!r}")
    splits = SplitBoundaries(0, fit_start_day, train_days, train_days + val_days, total_days)
    rng, n_series, n_cats = np.random.default_rng(seed), n_stores * series_per_store, 4
    store_ids = np.repeat(np.arange(1, n_stores + 1, dtype=np.int64), series_per_store)
    product_ids = np.tile(np.arange(1, series_per_store + 1, dtype=np.int64), n_stores)
    category_ids = ((store_ids + product_ids) % n_cats).astype(np.int64)
    idx = pd.date_range(pd.Timestamp("2024-03-04"), periods=total_days, freq="D")
    dates = idx.strftime("%Y-%m-%d").to_numpy(dtype=np.str_)
    dow = idx.dayofweek.to_numpy(dtype=np.int64)
    w_mult = np.array([0.92, 0.90, 0.93, 0.97, 1.08, 1.14, 1.06], dtype=np.float64)
    w_mult /= w_mult.mean()
    intraday = _base_intraday_profiles(n_cats)
    base_rate = np.clip(np.exp(rng.normal(np.log(10.0), 0.55, size=n_series)), 3.0, 60.0)

    def _ar1(n: int, phi: float, sigma: float) -> npt.NDArray[np.float64]:
        eps, z = sigma * math.sqrt(1.0 - phi**2), np.zeros((n, total_days), dtype=np.float64)
        z[:, 0] = rng.normal(0.0, sigma, size=n)
        for t in range(1, total_days):
            z[:, t] = phi * z[:, t - 1] + rng.normal(0.0, eps, size=n)
        return z

    z_store, z_item = _ar1(n_stores, 0.55, 0.14), _ar1(n_series, 0.65, 0.22)
    hol_1d = (rng.random(total_days) < 0.06).astype(np.int64)[None, :]
    holiday_flag = np.broadcast_to(hol_1d, (n_series, total_days)).copy()
    discount = np.ones((n_series, total_days), dtype=np.float64)
    activity_flag = np.zeros((n_series, total_days), dtype=np.int64)
    for s in range(n_series):
        t = 0
        while t < total_days:
            if rng.random() < 0.06:
                sp = int(rng.integers(2, 5))
                discount[s, t : min(total_days, t + sp)] = float(rng.choice([0.7, 0.8, 0.85, 0.9]))
                activity_flag[s, t : min(total_days, t + sp)] = int(rng.random() < 0.7)
                t += sp + int(rng.integers(2, 7))
            else:
                t += 1

    lift = z_store[store_ids - 1] + z_item + 1.6 * (1.0 - discount) + 0.22 * holiday_flag + 0.14 * activity_flag  # noqa: E501
    usual = base_rate[:, None] * w_mult[dow][None, :]
    true_hourly = rng.poisson((usual * np.exp(lift))[:, :, None] * intraday[category_ids][:, None, :]).astype(np.int64)  # noqa: E501
    cap = np.maximum(1, np.rint(usual * rng.uniform(0.55, 1.40, size=(n_series, total_days)))).astype(np.int64)  # noqa: E501
    cap_act = np.maximum(1, cap + rng.integers(-int(ira_error_units), int(ira_error_units) + 1, size=cap.shape, dtype=np.int64)) if ira_error_units > 0 else cap  # noqa: E501
    cum = np.cumsum(true_hourly, axis=-1)
    prev = np.concatenate([np.zeros((n_series, total_days, 1), dtype=np.int64), cum[:, :, :-1]], axis=-1)  # noqa: E501
    cap_3d = cap_act[:, :, None]
    cens = cum > cap_3d
    exact_so = int(((cum[:, :, -1] == cap_act) & (~cens.any(axis=-1))).sum())
    obs = np.where(prev >= cap_3d, 0, np.where(cum >= cap_3d, cap_3d - prev, true_hourly)).astype(np.float64)  # noqa: E501
    oos = cens | ((~cens) & (rng.random(size=cens.shape) < float(false_flag_rate))) if false_flag_rate > 0.0 else cens.copy()  # noqa: E501
    cohort = CohortData(
        store_ids=store_ids, product_ids=product_ids, category_ids=category_ids,
        dates=dates, dow=dow, hours_sale_units=obs, oos=oos, discount=discount,
        holiday_flag=holiday_flag, activity_flag=activity_flag, splits=splits,
        source_kind="synthetic_planted",
        source_sha256={
            "generator": "synthetic_planted_v2", "seed": str(seed),
            "false_flag_rate": str(false_flag_rate), "ira_error_units": str(ira_error_units),
            "exact_sellout_series_days": str(exact_so),
        },
    )
    return cohort, true_hourly
