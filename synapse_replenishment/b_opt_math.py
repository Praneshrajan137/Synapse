"""Shared math, NB PMF, FFT convolution, and overdispersion helpers for B-Opt."""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Literal

import numpy as np
import numpy.typing as npt
import scipy.special as sp_special
import scipy.stats as sp_stats

from synapse_kernel.release.rng import Purpose, uniforms
from synapse_replenishment.policies import HOURS_PER_WEEK, _normalize_factors

if TYPE_CHECKING:
    from collections.abc import Sequence

    from synapse_kernel.release.objective import Weights
    from synapse_replenishment.forecast import ForecastBundle
    from synapse_replenishment.manifest import SupplierSpec

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
CorrelationMode = Literal["independent_daily", "ar1_daily", "shared_rollout"]


def _norm_factors(f: F64 | float, n: int) -> F64:
    return _normalize_factors(
        np.full(n, float(f)) if isinstance(f, (int, float)) else np.asarray(f, float), n
    )


def _pad_hourly(hf: F64, tail: F64 | None, dow0: int, n: int) -> F64:
    a = np.asarray(hf, float)
    if tail is None:
        return a
    idx = (
        (dow0 * 24 + a.shape[0]) % HOURS_PER_WEEK + np.arange(2 * HOURS_PER_WEEK)
    ) % HOURS_PER_WEEK
    return np.ascontiguousarray(np.concatenate([a, np.asarray(tail, float)[idx]], 0), float)


def _cum_hourly(h: F64) -> F64:
    return np.ascontiguousarray(
        np.concatenate([np.zeros((1, h.shape[1])), np.cumsum(h, 0)], 0), float
    )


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
    """Build per-decision-hour causal hourly forecast windows."""
    n_days, n_h = end_day - start_day, (end_day - start_day) * 24
    cuts = sorted({h for s in suppliers for h in s.cutoff_hours})
    mp = max((s.lead_time_hours + s.review_hours for s in suppliers), default=0)
    need = int(max_horizon_hours) + mp
    if shelf_life_hours is not None and suppliers:
        mlt = max(mp, max(s.lead_time_hours for s in suppliers))
        need = max(need, mlt + int(np.asarray(shelf_life_hours).max()) + 24 + mp)
    wlen, out, w0 = max(HOURS_PER_WEEK, need), {}, day_of_week_start * 24
    for rd in range(n_days):
        cd = start_day + rd
        for hod in cuts:
            if (rh := rd * 24 + hod) >= n_h:
                continue
            parts = [np.asarray(bundle_gap1.hourly_table[cd, hod:, :], float)]
            used = int(parts[0].shape[0])
            if cd + 1 < bundle_gap2.hourly_table.shape[0]:
                parts.append(np.asarray(bundle_gap2.hourly_table[cd + 1, :, :], float))
                used += 24
            if (tn := max(0, wlen - used)) > 0:
                idx = ((w0 + rh + used) % HOURS_PER_WEEK + np.arange(tn)) % HOURS_PER_WEEK
                parts.append(np.asarray(tail_mean_168[idx], float))
            out[rh] = np.ascontiguousarray(np.concatenate(parts, 0), float)
    return out


def quantile_ratios_from_bundle(
    bundle: ForecastBundle, *, keys: tuple[str, ...] = ("q30", "q50", "q90")
) -> dict[str, F64]:
    ms = bundle.mean.sum(1)
    safe = np.where(ms > 1e-12, ms, 1.0)
    return {
        k: np.where(ms > 1e-12, bundle.quantiles[k].sum(1) / safe, 1.0).astype(float) for k in keys
    }


@dataclasses.dataclass(frozen=True)
class OverdispersionModel:
    global_phi: float
    stratum_phi: dict[int, float]
    stratum_counts: dict[int, int]
    stratify_by: str
    item_phi: F64
    daily_ar1_rho: float = 0.0

    def __post_init__(self) -> None:
        fr = np.ascontiguousarray(self.item_phi, float).copy()
        fr.setflags(write=False)
        object.__setattr__(self, "item_phi", fr)
        rho = float(self.daily_ar1_rho)
        cl = min(max(rho if math.isfinite(rho) else 0.0, -0.5), 0.9)
        object.__setattr__(self, "daily_ar1_rho", cl)


def estimate_daily_ar1_rho(
    obs: F64, pred: F64, *, val_mask: BoolArr | None = None, phi_per_item: F64 | None = None
) -> float:
    o, p = np.asarray(obs, float), np.asarray(pred, float)
    if o.shape[1] < 2:
        return 0.0
    m = np.ones(o.shape, bool) if val_mask is None else np.asarray(val_mask, bool)
    pa = (
        np.zeros((o.shape[0], 1))
        if phi_per_item is None
        else np.maximum(np.asarray(phi_per_item, float), 0.0)[:, None]
    )
    ok = m & np.isfinite(o) & np.isfinite(p) & (p > 1e-6)
    z = np.where(ok, (o - p) / np.sqrt(np.maximum(p + pa * p**2, 1e-6)), 0.0)
    pr = ok[:, :-1] & ok[:, 1:]
    if int(pr.sum()) < 20:
        return 0.0
    z0, z1 = z[:, :-1][pr], z[:, 1:][pr]
    den = float(np.std(z0)) * float(np.std(z1))
    cov = float(np.mean((z0 - float(z0.mean())) * (z1 - float(z1.mean()))))
    r = cov / den if den > 1e-18 else 0.0
    return float(min(max(r if math.isfinite(r) else 0.0, -0.5), 0.9))


def fit_overdispersion(
    val_obs_daily: F64,
    val_pred_daily: F64,
    *,
    val_mask: BoolArr | None = None,
    shelf_life_hours: I64 | None = None,
    stratify_by: str = "shelf_life",
    min_obs: int = 30,
) -> OverdispersionModel:
    obs, pred = np.asarray(val_obs_daily, float), np.asarray(val_pred_daily, float)
    m = np.ones(obs.shape, bool) if val_mask is None else np.asarray(val_mask, bool)
    ok = m & np.isfinite(obs) & np.isfinite(pred) & (pred > 1e-6)

    def _phi(a: F64, b: F64) -> float:
        if not a.size:
            return 0.0
        num, den = float(np.sum((a - b) ** 2 - b)), float(np.sum(b**2))
        return float(min(max(num / den, 0.0), 5.0)) if (math.isfinite(num) and den > 1e-12) else 0.0

    g = _phi(obs[ok], pred[ok])
    use_sl = stratify_by == "shelf_life" and shelf_life_hours is not None
    st = np.asarray(shelf_life_hours, np.int64) if use_sl else np.zeros(obs.shape[0], np.int64)
    sp, sc, ip = {}, {}, np.full(obs.shape[0], g, float)
    for rs in np.unique(st):
        sv, sel = int(rs), st == rs
        sm = ok & sel[:, None]
        sc[sv] = int(sm.sum())
        sp[sv] = ip[sel] = _phi(obs[sm], pred[sm]) if sc[sv] >= min_obs else g
    rho = estimate_daily_ar1_rho(obs, pred, val_mask=val_mask, phi_per_item=ip)
    return OverdispersionModel(g, sp, sc, stratify_by, ip, rho)


def exact_nb_pmf(
    mu: float, phi: float, max_d: int | None = None, *, tail_prob: float = 1e-6
) -> F64:
    mf, pf = float(mu), max(float(phi), 0.0)
    if mf <= 0.0:
        out = np.zeros(1 if max_d is None else int(max_d) + 1, float)
        out[0] = 1.0
        return out
    hi = (
        max(0, int(max_d))
        if max_d is not None
        else max(1, int(math.ceil(mf + 7.0 * math.sqrt(mf + pf * mf**2) + 8.0)))
    )
    r = (1.0 / pf) if pf > 1e-12 else 0.0
    p_nb = (r / (r + mf)) if r > 0 else 0.0
    while max_d is None and hi < 50_000:
        sf = sp_stats.poisson.sf(hi, mf) if r == 0 else sp_stats.nbinom.sf(hi, r, p_nb)
        if float(sf) <= tail_prob:
            break
        hi = int(hi * 1.5) + 4
    sup = np.arange(0, hi + 1, dtype=np.int64)
    p0 = sp_stats.poisson.pmf(sup, mf) if r == 0 else sp_stats.nbinom.pmf(sup, r, p_nb)
    raw = np.asarray(p0, float)
    pmf = np.maximum(np.where(np.isfinite(raw), raw, 0.0), 0.0)
    pmf[-1] += max(0.0, 1.0 - float(pmf.sum()))
    return np.asarray(pmf / float(pmf.sum()) if float(pmf.sum()) > 0 else pmf, float)


_discrete_nb_pmf = exact_nb_pmf


def convolve_discrete_pmfs(pmfs: Sequence[F64]) -> F64:
    if not pmfs:
        return np.array([1.0], float)
    cl = [
        np.asarray((a := np.maximum(np.asarray(p, float), 0.0)) / float(a.sum()), float)
        for p in pmfs
    ]
    if len(cl) == 1:
        return np.asarray(cl[0].copy(), float)
    tlen = sum(int(p.size) for p in cl) - len(cl) + 1
    nfft = 1 << (tlen - 1).bit_length()
    spec = np.ones(nfft // 2 + 1, np.complex128)
    for p in cl:
        spec *= np.fft.rfft(p, n=nfft)
    out = np.maximum(np.where(np.isfinite(r := np.fft.irfft(spec, n=nfft)[:tlen]), r, 0.0), 0.0)
    return np.asarray(out / float(out.sum()), float)


def convolve_with_common_shock(day_mus: Sequence[float], phi: float, *, n_quad: int = 32) -> F64:
    mt, pf = float(sum(max(float(m), 0.0) for m in day_mus)), max(float(phi), 0.0)
    if mt <= 0.0 or pf <= 1e-12:
        return exact_nb_pmf(mt, 0.0)
    shape, lp, qw = 1.0 / pf, np.ones(1), np.ones(1)
    ok_gl = False
    if 0.0 < shape <= 50.0 and n_quad >= 4:
        try:
            rg, wg = sp_special.roots_genlaguerre(int(n_quad), shape - 1.0)
            rf, wf = np.asarray(rg, float), np.maximum(np.asarray(wg, float), 0.0)
            if bool(np.isfinite(rf).all() and np.isfinite(wf).all()) and float(wf.sum()) > 0:
                lt, wt = np.maximum(rf * pf, 0.0), wf / float(wf.sum())
                m_t, v_ok = float(wt @ lt), max(1e-3, 1e-2 * pf)
                if abs(m_t - 1.0) < 1e-3 and abs(float(wt @ ((lt - m_t) ** 2)) - pf) <= v_ok:
                    lp, qw, ok_gl = lt, wt, True
        except Exception:  # noqa: BLE001
            ok_gl = False
    if not ok_gl:
        nq = max(int(n_quad), 512)
        u = (np.arange(nq, dtype=float) + 0.5) / nq
        q = np.asarray(sp_stats.gamma.ppf(u, a=shape, scale=pf), float)
        lp = np.maximum(np.where(np.isfinite(q), q, 1.0), 0.0)
        lp, qw = lp / max(float(lp.mean()), 1e-12), np.full(nq, 1.0 / nq)
    mr = float(mt * float(lp.max()))
    hi = min(50_000, max(1, int(math.ceil(mr + 6.0 * math.sqrt(max(mr, 1.0)) + 8.0))))
    sup, pmf = np.arange(0, hi + 1, dtype=np.int64), np.zeros(hi + 1, float)
    for lk, wk in zip(lp, qw, strict=True):
        p = np.asarray(sp_stats.poisson.pmf(sup, mt * float(lk)), float)
        pk = np.maximum(np.where(np.isfinite(p), p, 0.0), 0.0)
        pk[-1] += max(0.0, 1.0 - float(pk.sum()))
        pmf += float(wk) * pk
    return np.asarray(pmf / float(pmf.sum()) if float(pmf.sum()) > 0 else pmf, float)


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
    if correlation_mode == "independent_daily" and day_mus:
        pmf = convolve_discrete_pmfs([exact_nb_pmf(float(m), phi) for m in day_mus if float(m) > 0])
    else:
        pmf = exact_nb_pmf(mu_life, phi)
    d = np.arange(0, pmf.shape[0], dtype=float)
    q, tl = (candidates + init_stock_at_arrival).astype(float), float(shelf_life)
    ed, e_s = float(np.dot(d, pmf)), np.minimum(q[:, None], d[None, :]) @ pmf
    qv, dv = q[:, None], d[None, :]
    h2 = np.where(dv <= qv, (2.0 * qv - dv) * tl, (qv**2 / np.maximum(dv, 1.0)) * tl) @ pmf
    ls = weights.lost_sale * ((ed - e_s) + max(0.0, mu_life - ed))
    return np.asarray(price * (ls + weights.waste * (q - e_s) + weights.holding_per_h2 * h2), float)


def _stratified_gamma_multipliers(phi: float, n: int) -> F64:
    if phi <= 1e-12:
        return np.ones(n, float)
    u = (np.arange(n, dtype=float) + 0.5) / n
    raw = np.asarray(sp_stats.gamma.ppf(u, a=1.0 / phi, scale=phi), float)
    m = np.where(np.isfinite(raw) & (raw >= 0.0), raw, 1.0)
    return np.asarray(m / max(float(m.mean()), 1e-12), float)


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
    if phi <= 1e-12 or n_days == 0:
        return np.ones((n_samples, max(n_days, 1)), float)

    def _u(di: int, cnt: int) -> F64:
        if seed is not None and cnt <= 1024:
            sl = ((int(elapsed_hour) & 0x3FFF) * 1024) + (np.arange(0, cnt, dtype=np.int64) & 0x3FF)
            s64, it = int(seed) & ((1 << 64) - 1), item_idx & 0xFFFFF
            return np.asarray(uniforms(s64, Purpose.DAY_ITEM, it, sl, di & 0xFF), float)
        g = rng or np.random.default_rng([int(seed or 0), item_idx, elapsed_hour, di])
        return np.asarray(g.random(cnt), float)

    if correlation_mode == "shared_rollout":
        g0 = gamma_mult[np.argsort(_u(0, n_samples), kind="stable")][:, None]
        return np.broadcast_to(g0, (n_samples, n_days)).copy()
    if correlation_mode == "independent_daily":
        cols = [gamma_mult[np.argsort(_u(d, n_samples), kind="stable")] for d in range(n_days)]
        return np.column_stack(cols)
    rho = min(max(float(ar1_rho), -0.5), 0.9)
    sc, half = math.sqrt(max(1.0 - rho * rho, 0.0)), n_samples // 2
    zh = np.empty((half, n_days), float) if half > 0 else np.zeros((0, n_days), float)
    if half > 0:
        zh[:, 0] = sp_stats.norm.ppf(np.clip(_u(0, half), 1e-6, 1.0 - 1e-6))
        for d in range(1, n_days):
            eps = sp_stats.norm.ppf(np.clip(_u(d, half), 1e-6, 1.0 - 1e-6))
            zh[:, d] = rho * zh[:, d - 1] + sc * eps
    extra = [np.zeros((1, n_days))] if 2 * half < n_samples else []
    z = np.concatenate([zh, -zh, *extra], 0)
    u_g = np.clip(sp_stats.norm.cdf(z), 1e-6, 1.0 - 1e-6)
    raw = np.asarray(sp_stats.gamma.ppf(u_g, a=1.0 / phi, scale=phi), float)
    mult = np.where(np.isfinite(raw) & (raw >= 0.0), raw, 1.0)
    den = np.maximum(mult.mean(axis=0, keepdims=True), 1e-12)
    return np.asarray(mult / den if n_samples >= 16 else mult, float)
