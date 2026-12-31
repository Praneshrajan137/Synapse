"""B-Opt: forecast-conditioned, overdispersion-aware stochastic replenishment policy."""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np
import numpy.typing as npt
import scipy.special as scipy_special
import scipy.stats as scipy_stats

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_kernel.release.rng import Purpose, uniforms
from synapse_kernel.release.sampling import MAX_MEAN as _POISSON_MAX_MEAN
from synapse_kernel.release.sampling import poisson_inverse
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
from synapse_replenishment.policies import (
    HOURS_PER_DAY,
    HOURS_PER_WEEK,
    _normalize_factors,
    expected_outdating_from_cum,
    project_to_case_pack,
    protection_hours_table,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_replenishment.forecast import ForecastBundle
    from synapse_replenishment.manifest import SupplierSpec

__all__ = [
    "CorrelationMode",
    "ForecastStochasticOptPolicy",
    "OverdispersionModel",
    "build_causal_hourly_by_decision",
    "convolve_discrete_pmfs",
    "convolve_with_common_shock",
    "estimate_daily_ar1_rho",
    "exact_nb_pmf",
    "fit_overdispersion",
    "quantile_ratios_from_bundle",
]
I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
CorrelationMode = Literal["independent_daily", "ar1_daily", "shared_rollout"]
_NO_EXPIRY: Final[int] = 1 << 40
_MIN_OBS: Final[int] = 30
_MAX_PHI: Final[float] = 5.0
_MIN_RHO: Final[float] = -0.50
_MAX_RHO: Final[float] = 0.90
_TAIL_PROB: Final[float] = 1e-6


def _norm_factors(factors: F64 | float, n_items: int) -> F64:
    arr = np.full(n_items, float(factors)) if isinstance(factors, (int, float)) else np.asarray(factors, float)
    return _normalize_factors(arr, n_items)


def _pad_hourly(hf: F64, tail_168: F64 | None, dow_start: int, n_items: int) -> F64:
    arr = np.asarray(hf, dtype=np.float64)
    if arr.ndim != 2 or arr.shape[1] != n_items:
        raise ValueError(f"hourly_forecast shape {arr.shape} != (*, {n_items})")
    if tail_168 is None:
        return arr
    tail = np.asarray(tail_168, dtype=np.float64)
    sw = (dow_start * HOURS_PER_DAY + arr.shape[0]) % HOURS_PER_WEEK
    idx = (sw + np.arange(2 * HOURS_PER_WEEK)) % HOURS_PER_WEEK
    return np.ascontiguousarray(np.concatenate([arr, tail[idx]], axis=0), dtype=np.float64)


def _cum_hourly(hourly: F64) -> F64:
    z = np.zeros((1, hourly.shape[1]), dtype=np.float64)
    return np.ascontiguousarray(np.concatenate([z, np.cumsum(hourly, axis=0)], axis=0))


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
    """Build per-decision-hour causal hourly forecast windows for ``[start_day, end_day)``."""
    n_days = end_day - start_day
    if n_days <= 0:
        raise ValueError(f"empty window [{start_day}, {end_day})")
    n_h = n_days * HOURS_PER_DAY
    cutoffs = sorted({h for s in suppliers for h in s.cutoff_hours})
    max_prot = max((s.lead_time_hours + s.review_hours for s in suppliers), default=0)
    need = int(max_horizon_hours) + max_prot
    if shelf_life_hours is not None and suppliers:
        max_lead = max(s.lead_time_hours for s in suppliers)
        need = max(need, max(max_prot, max_lead) + int(np.asarray(shelf_life_hours).max()) + 24 + max_prot)
    win_len = max(HOURS_PER_WEEK, need)
    out: dict[int, F64] = {}
    for rd in range(n_days):
        cd = start_day + rd
        for hod in cutoffs:
            rh = rd * 24 + hod
            if rh >= n_h:
                continue
            parts = [np.asarray(bundle_gap1.hourly_table[cd, hod:, :], float)]
            used = int(parts[0].shape[0])
            if cd + 1 < bundle_gap2.hourly_table.shape[0]:
                parts.append(np.asarray(bundle_gap2.hourly_table[cd + 1, :, :], float))
                used += 24
            if (tn := max(0, win_len - used)) > 0:
                sw = (day_of_week_start * 24 + rh + used) % HOURS_PER_WEEK
                parts.append(np.asarray(tail_mean_168[(sw + np.arange(tn)) % HOURS_PER_WEEK], float))
            out[rh] = np.ascontiguousarray(np.concatenate(parts, axis=0), dtype=np.float64)
    return out


def quantile_ratios_from_bundle(
    bundle: ForecastBundle, *, keys: tuple[str, ...] = ("q30", "q50", "q90")
) -> dict[str, F64]:
    ms = bundle.mean.sum(axis=1)
    safe = np.where(ms > 1e-12, ms, 1.0)
    return {k: np.where(ms > 1e-12, bundle.quantiles[k].sum(axis=1) / safe, 1.0).astype(float) for k in keys}


@dataclasses.dataclass(frozen=True)
class OverdispersionModel:
    """Validation-fitted Gamma-Poisson overdispersion ``phi >= 0`` and daily AR(1) ``rho``."""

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
        fr = np.ascontiguousarray(self.item_phi, float).copy()
        fr.setflags(write=False)
        object.__setattr__(self, "item_phi", fr)
        rho = float(self.daily_ar1_rho)
        object.__setattr__(self, "daily_ar1_rho", min(max(rho if math.isfinite(rho) else 0.0, _MIN_RHO), _MAX_RHO))


def estimate_daily_ar1_rho(
    obs_daily: F64,
    pred_daily: F64,
    *,
    val_mask: BoolArr | None = None,
    phi_per_item: F64 | None = None,
    min_pairs: int = 20,
) -> float:
    obs, pred = np.asarray(obs_daily, float), np.asarray(pred_daily, float)
    if obs.shape[1] < 2:
        return 0.0
    mask = np.ones(obs.shape, bool) if val_mask is None else np.asarray(val_mask, bool)
    phi_a = np.zeros((obs.shape[0], 1)) if phi_per_item is None else np.maximum(np.asarray(phi_per_item, float), 0.0)[:, None]
    ok = mask & np.isfinite(obs) & np.isfinite(pred) & (pred > 1e-6)
    z = np.where(ok, (obs - pred) / np.sqrt(np.maximum(pred + phi_a * pred**2, 1e-6)), 0.0)
    pair = ok[:, :-1] & ok[:, 1:]
    if int(pair.sum()) < min_pairs:
        return 0.0
    z0, z1 = z[:, :-1][pair], z[:, 1:][pair]
    s0, s1 = float(np.std(z0)), float(np.std(z1))
    if s0 <= 1e-9 or s1 <= 1e-9:
        return 0.0
    r = float(np.mean((z0 - float(z0.mean())) * (z1 - float(z1.mean()))) / (s0 * s1))
    return float(min(max(r if math.isfinite(r) else 0.0, _MIN_RHO), _MAX_RHO))


def _est_phi(obs: F64, pred: F64) -> float:
    if obs.size == 0:
        return 0.0
    num, den = float(np.sum((obs - pred) ** 2 - pred)), float(np.sum(pred**2))
    return float(min(max(num / den, 0.0), _MAX_PHI)) if (math.isfinite(num) and math.isfinite(den) and den > 1e-12) else 0.0


def fit_overdispersion(
    val_obs_daily: F64,
    val_pred_daily: F64,
    *,
    val_mask: BoolArr | None = None,
    shelf_life_hours: I64 | None = None,
    stratify_by: str = "shelf_life",
    min_obs: int = _MIN_OBS,
) -> OverdispersionModel:
    obs, pred = np.asarray(val_obs_daily, float), np.asarray(val_pred_daily, float)
    n = obs.shape[0]
    mask = np.ones(obs.shape, bool) if val_mask is None else np.asarray(val_mask, bool)
    ok = mask & np.isfinite(obs) & np.isfinite(pred) & (pred > 1e-6)
    g_phi = _est_phi(obs[ok], pred[ok])
    strata = np.asarray(shelf_life_hours, np.int64) if (stratify_by == "shelf_life" and shelf_life_hours is not None) else np.zeros(n, np.int64)
    s_phi, s_cnt, i_phi = {}, {}, np.full(n, g_phi, float)
    for rs in np.unique(strata):
        sv, sel = int(rs), strata == rs
        sm = ok & sel[:, None]
        s_cnt[sv] = int(sm.sum())
        ps = _est_phi(obs[sm], pred[sm]) if s_cnt[sv] >= min_obs else g_phi
        s_phi[sv], i_phi[sel] = ps, ps
    rho = estimate_daily_ar1_rho(obs, pred, val_mask=val_mask, phi_per_item=i_phi)
    mf = float(1.0 - float(mask.mean())) if (val_mask is not None and obs.size) else 0.0
    return OverdispersionModel(g_phi, s_phi, s_cnt, stratify_by, i_phi, None, rho, mf > 0.0, mf, int(ok.sum()))


def exact_nb_pmf(mu: float, phi: float, max_d: int | None = None, *, tail_prob: float = _TAIL_PROB) -> F64:
    mu_f, phi_f = float(mu), max(float(phi), 0.0)
    if mu_f <= 0.0:
        out = np.zeros(1 if max_d is None else int(max_d) + 1, float)
        out[0] = 1.0
        return out
    if max_d is not None:
        hi = max(0, int(max_d))
    else:
        hi = max(1, int(math.ceil(mu_f + 7.0 * math.sqrt(mu_f + phi_f * mu_f**2) + 8.0)))
        if phi_f <= 1e-12:
            while float(scipy_stats.poisson.sf(hi, mu_f)) > tail_prob and hi < 50_000:
                hi = int(hi * 1.5) + 4
        else:
            r = 1.0 / phi_f
            while float(scipy_stats.nbinom.sf(hi, r, r / (r + mu_f))) > tail_prob and hi < 50_000:
                hi = int(hi * 1.5) + 4
    sup = np.arange(hi + 1, dtype=np.int64)
    raw = scipy_stats.poisson.pmf(sup, mu_f) if phi_f <= 1e-12 else scipy_stats.nbinom.pmf(sup, 1.0 / phi_f, (1.0 / phi_f) / ((1.0 / phi_f) + mu_f))
    pmf = np.maximum(np.where(np.isfinite(arr := np.asarray(raw, float)), arr, 0.0), 0.0)
    pmf[-1] += max(0.0, 1.0 - float(pmf.sum()))
    tot = float(pmf.sum())
    return np.asarray(pmf / tot if tot > 0.0 else pmf, dtype=np.float64)


def _discrete_nb_pmf(mu: float, phi: float, tail_prob: float = _TAIL_PROB) -> F64:
    return exact_nb_pmf(mu, phi, tail_prob=tail_prob)


def convolve_discrete_pmfs(pmfs: Sequence[F64]) -> F64:
    if not pmfs:
        return np.array([1.0], float)
    cl = [np.maximum(np.asarray(p, float), 0.0) / float(np.maximum(np.asarray(p, float), 0.0).sum()) for p in pmfs]
    if len(cl) == 1:
        return np.asarray(cl[0].copy(), dtype=np.float64)
    tlen = sum(int(p.size) for p in cl) - len(cl) + 1
    nfft = 1 << (tlen - 1).bit_length()
    spec = np.ones(nfft // 2 + 1, np.complex128)
    for p in cl:
        spec *= np.fft.rfft(p, n=nfft)
    res = np.fft.irfft(spec, n=nfft)[:tlen]
    out = np.maximum(np.where(np.isfinite(res), res, 0.0), 0.0)
    return np.asarray(out / float(out.sum()), float)


def convolve_with_common_shock(day_mus: Sequence[float], phi: float, *, n_quad: int = 32) -> F64:
    mu_t, phi_f = float(sum(max(float(m), 0.0) for m in day_mus)), max(float(phi), 0.0)
    if mu_t <= 0.0:
        return np.array([1.0], float)
    if phi_f <= 1e-12:
        return exact_nb_pmf(mu_t, 0.0)
    shape = 1.0 / phi_f
    used_gl, lam_pts, quad_w = False, np.ones(1), np.ones(1)
    if 0.0 < shape <= 50.0 and n_quad >= 4:
        try:
            r_gl, w_gl = scipy_special.roots_genlaguerre(int(n_quad), shape - 1.0)
            rf, wf = np.asarray(r_gl, float), np.maximum(np.asarray(w_gl, float), 0.0)
            if bool(np.isfinite(rf).all() and np.isfinite(wf).all()) and float(wf.sum()) > 0.0:
                lt, wt = np.maximum(rf * phi_f, 0.0), wf / float(wf.sum())
                mt = float(wt @ lt)
                if abs(mt - 1.0) < 1e-3 and abs(float(wt @ ((lt - mt) ** 2)) - phi_f) <= max(1e-3, 1e-2 * phi_f):
                    lam_pts, quad_w, used_gl = lt, wt, True
        except Exception:  # noqa: BLE001
            used_gl = False
    if not used_gl:
        nq = max(int(n_quad), 512)
        probs = (np.arange(nq, dtype=float) + 0.5) / float(nq)
        q_raw = np.asarray(scipy_stats.gamma.ppf(probs, a=shape, scale=phi_f), float)
        lam_pts = np.maximum(np.where(np.isfinite(q_raw), q_raw, 1.0), 0.0)
        lam_pts = lam_pts / max(float(lam_pts.mean()), 1e-12)
        quad_w = np.full(nq, 1.0 / float(nq), float)
    mr = float(mu_t * float(lam_pts.max()))
    hi = min(50_000, max(1, int(math.ceil(mr + 6.0 * math.sqrt(max(mr, 1.0)) + 8.0))))
    sup = np.arange(hi + 1, dtype=np.int64)
    pmf = np.zeros(hi + 1, float)
    for lk, wk in zip(lam_pts, quad_w, strict=True):
        if float(wk) > 0.0:
            pk = np.maximum(np.where(np.isfinite(p := np.asarray(scipy_stats.poisson.pmf(sup, mu_t * float(lk)), float)), p, 0.0), 0.0)
            pk[-1] += max(0.0, 1.0 - float(pk.sum()))
            pmf += float(wk) * pk
    return pmf / float(pmf.sum()) if float(pmf.sum()) > 0.0 else pmf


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
    if float(ar1_rho) != 0.0 or correlation_mode != "shared_rollout":
        return False
    end = lead_time + shelf_life
    if any(0 < d < end and (d + shelf_life) > lead_time for d in open_due_init):
        return False
    if any(lead_time < a < end for a in future_cutoffs.values()):
        return False
    live = init_qty > 0
    return (not bool(live.any())) or bool(np.all(init_hte[live] == shelf_life if lead_time == 0 else init_hte[live] <= lead_time))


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
    pmf = convolve_discrete_pmfs([exact_nb_pmf(float(m), phi) for m in day_mus if float(m) > 0.0]) if (correlation_mode == "independent_daily" and day_mus is not None) else exact_nb_pmf(mu_life, phi)
    d = np.arange(pmf.shape[0], dtype=float)
    ed = float(np.dot(d, pmf))
    q = (candidates + init_stock_at_arrival).astype(float)
    tl = float(shelf_life)
    e_sold = np.minimum(q[:, None], d[None, :]) @ pmf
    hold2 = np.where(d[None, :] <= q[:, None], (2.0 * q[:, None] - d[None, :]) * tl, (q[:, None] ** 2 / np.maximum(d[None, :], 1.0)) * tl) @ pmf
    return np.asarray(price * (weights.lost_sale * ((ed - e_sold) + max(0.0, mu_life - ed)) + weights.waste * (q - e_sold) + weights.holding_per_h2 * hold2), float)


def _stratified_gamma_multipliers(phi: float, n_samples: int) -> F64:
    if phi <= 1e-12:
        return np.ones(n_samples, float)
    raw = np.asarray(scipy_stats.gamma.ppf((np.arange(n_samples, dtype=float) + 0.5) / float(n_samples), a=1.0 / phi, scale=phi), float)
    mult = np.where(np.isfinite(raw) & (raw >= 0.0), raw, 1.0)
    return mult / max(float(mult.mean()), 1e-12)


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
            sl = ((int(elapsed_hour) & 0x3FFF) * 1024) + (np.arange(cnt, dtype=np.int64) & 0x3FF)
            return np.asarray(uniforms(int(seed) & ((1 << 64) - 1), Purpose.DAY_ITEM, item_idx & 0xFFFFF, sl, di & 0xFF), float)
        return np.asarray((rng or np.random.default_rng([int(seed or 0), item_idx, elapsed_hour, di])).random(cnt), float)

    if correlation_mode == "shared_rollout":
        return np.broadcast_to(gamma_mult[np.argsort(_u(0, n_samples), kind="stable")][:, None], (n_samples, n_days)).copy()
    if correlation_mode == "independent_daily":
        return np.column_stack([gamma_mult[np.argsort(_u(d, n_samples), kind="stable")] for d in range(n_days)])
    rho = min(max(float(ar1_rho), _MIN_RHO), _MAX_RHO)
    sc, half = math.sqrt(max(1.0 - rho * rho, 0.0)), n_samples // 2
    zh = np.empty((half, n_days), float) if half > 0 else np.zeros((0, n_days), float)
    if half > 0:
        zh[:, 0] = scipy_stats.norm.ppf(np.clip(_u(0, half), 1e-6, 1.0 - 1e-6))
        for d in range(1, n_days):
            zh[:, d] = rho * zh[:, d - 1] + sc * scipy_stats.norm.ppf(np.clip(_u(d, half), 1e-6, 1.0 - 1e-6))
    extra = [np.zeros((1, n_days), float)] if 2 * half < n_samples else []
    z = np.concatenate([zh, -zh, *extra], axis=0)
    raw = np.asarray(scipy_stats.gamma.ppf(np.clip(scipy_stats.norm.cdf(z), 1e-6, 1.0 - 1e-6), a=1.0 / phi, scale=phi), float)
    mult = np.where(np.isfinite(raw) & (raw >= 0.0), raw, 1.0)
    return mult / np.maximum(mult.mean(axis=0, keepdims=True), 1e-12) if n_samples >= 16 else mult


def _event_grid(spec: SupplierSpec, hod0: int, init_hte: I64, open_due: list[int], sl: int, hor: int, split_days: bool) -> tuple[list[int], dict[int, int]]:
    ev = {0, hor, *(h for h in (spec.lead_time_hours, spec.lead_time_hours + sl, *(int(x) for x in init_hte), *open_due) if 0 < h <= hor)}
    if split_days:
        ev.update(rh for rh in range(1, hor) if (hod0 + rh) % 24 == 0)
    cs, fc = set(spec.cutoff_hours), {}
    for rh in range(1, hor):
        if (hod0 + rh) % 24 in cs:
            fc[rh] = arr = rh + spec.lead_time_hours
            ev.add(rh)
            if arr <= hor:
                ev.add(arr)
                if arr + sl <= hor:
                    ev.add(arr + sl)
    return sorted(ev), fc


def _cand_grid(qb1: int, cp: int, mu: float, max_c: int | None, phi: float) -> I64:
    cp = max(1, cp)
    q0 = max(0, (qb1 // cp) * cp)
    std = math.sqrt(max(max(mu, 0.0) + max(phi, 0.0) * max(mu, 0.0) ** 2, 1.0))
    hi = int(math.ceil(max(q0 + 2.0 * cp, max(q0, mu) + 4.0 * std) / cp)) * cp
    full = np.arange(0, hi + cp, cp, dtype=np.int64)
    full = np.unique(np.append(full, np.int64(q0))) if (q0 > 0 and q0 not in full) else full
    if not max_c or full.size <= max_c:
        return full
    keep = {0, q0, int(full[-1]), *(int(full[j]) for j in np.unique(np.linspace(0, full.size - 1, num=max_c, dtype=np.int64)))}
    while len(keep) > max_c:
        sk = sorted(keep)
        keep.remove(min((v for v in sk if v not in (0, q0, int(full[-1]))), key=lambda v: min(v - sk[sk.index(v) - 1], sk[sk.index(v) + 1] - v)))
    return np.asarray(sorted(keep), dtype=np.int64)


def _sim_crn(
    cands: I64, dp: I64, ev: list[int], fcut: dict[int, int], lead: int, sl: int, iq: I64, ih: I64,
    oq_i: list[int], od_i: list[int], ct: dict[int, int], ci: F64, sc: int, cp: int, pm: str, wa: bool, price: float, w: Weights,
) -> F64:
    ns, nc = int(dp.shape[0]), int(cands.shape[0])
    nt, nsl = nc * ns, max(1, iq.size + len(od_i) + len(fcut) + 4)
    qty, exp = np.zeros((nt, nsl), np.int64), np.full((nt, nsl), _NO_EXPIRY, np.int64)
    head, rows, bat, act, oh = np.zeros(nt, np.int64), np.arange(0, nt, dtype=np.int64), np.full(nt, iq.size, np.int64), int(iq.size), np.full(nt, int(iq.sum()), np.int64)
    if iq.size:
        qty[:, : iq.size], exp[:, : iq.size] = iq[None, :], ih[None, :]
    tiled = np.repeat(cands, ns)
    pending: dict[int, I64] = {lead: tiled.copy()}
    olist: list[tuple[int, I64]] = [(lead, tiled.copy()), *((d, np.full(nt, q, np.int64)) for q, d in zip(oq_i, od_i, strict=True))]
    for q, d in zip(oq_i, od_i, strict=True):
        pending[d] = pending[d] + q if d in pending else np.full(nt, q, np.int64)
    lost, waste, hold2, cp_a, mt = np.zeros(nt), np.zeros(nt), np.zeros(nt), np.full(nt, cp, np.int64), int(ci.shape[0]) - 1
    for iv in range(len(ev) - 1):
        h0, h1 = ev[iv], ev[iv + 1]
        while h0 > 0 and act > 0 and (fi := np.nonzero((bat > 0) & (exp[rows, head] <= h0))[0]).size:
            fh = head[fi]
            waste[fi], oh[fi] = waste[fi] + qty[fi, fh], oh[fi] - qty[fi, fh]
            qty[fi, fh], exp[fi, fh], head[fi], bat[fi] = 0, _NO_EXPIRY, (fh + 1) % nsl, bat[fi] - 1
            act = int(bat.max())
        if h0 in pending:
            aq = pending.pop(h0)
            if (ri := np.nonzero(aq > 0)[0]).size:
                if bool((bat[ri] >= nsl).any()):
                    raise ValueError("B-Opt batch slot overflow")
                col = (head[ri] + bat[ri]) % nsl
                qty[ri, col], exp[ri, col], bat[ri], oh[ri] = aq[ri], h0 + sl, bat[ri] + 1, oh[ri] + aq[ri]
                act = int(bat.max())
            olist = [(d, q) for d, q in olist if d > h0]
        if h0 in fcut:
            ip, outd = oh + sum((q for _, q in olist), np.zeros(nt, np.int64)), np.zeros(nt)
            if wa and act > 0:
                si, cons = min(max(sc + h0, 0), mt), np.zeros(nt)
                for b in range(act):
                    vb, cb = b < bat, (head + b) % nsl
                    qb = np.where(vb, qty[rows, cb], 0).astype(float)
                    if bool((qb > 0).any()):
                        eb = np.maximum(np.where(vb, exp[rows, cb] - h0, 0), 0)
                        used = np.minimum(qb, np.maximum(0.0, (ci[np.minimum(si + eb, mt)] - float(ci[si])) - cons))
                        cons, outd = cons + used, outd + qb - used
            raw = np.maximum(0, np.ceil(ct[h0] - ip + outd) if wa else ct[h0] - ip).astype(np.int64)
            pq = project_to_case_pack(raw, cp_a, pm)
            if bool((pq > 0).any()):
                ar = fcut[h0]
                pending[ar] = pending[ar] + pq if ar in pending else pq
                olist.append((ar, pq))
        dem, oh_s = np.tile(dp[:, iv], nc), oh
        sold = np.minimum(dem, oh_s)
        if act > 0 and bool((sold > 0).any()):
            offs = np.arange(0, act, dtype=np.int64)[None, :]
            ri2 = (head[:, None] + offs) % nsl
            vl = offs < bat[:, None]
            lq = np.where(vl, qty[rows[:, None], ri2], 0)
            qty[rows[:, None], ri2] = np.where(vl, lq - np.clip(sold[:, None] - (np.cumsum(lq, 1) - lq), 0, lq), qty[rows[:, None], ri2])
        oh = oh_s - sold
        lost += dem - sold
        hold2 += np.where(dem <= oh_s, (oh_s + oh) * float(h1 - h0), (oh_s.astype(float) ** 2 / np.maximum(dem, 1.0)) * float(h1 - h0))
    return np.asarray((price * (w.lost_sale * lost + w.waste * waste + w.holding_per_h2 * hold2)).reshape(nc, ns).mean(axis=1), float)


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
    ) -> None:
        if (hourly_forecast is None) == (hourly_by_decision is None):
            raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
        if n_samples < 4 or correlation_mode not in ("independent_daily", "ar1_daily", "shared_rollout"):
            raise ValueError("invalid n_samples or correlation_mode")
        sup_idx, sl = np.asarray(item_supplier, np.int64), np.asarray(shelf_life_hours, np.int64)
        n = int(sup_idx.shape[0])
        self._n_items, self._items = n, np.arange(n)
        self.suppliers, self.item_supplier, self.shelf_life_hours = tuple(suppliers), sup_idx.copy(), sl.copy()
        self.protection = protection_hours_table(self.suppliers, self.item_supplier)
        self.weights = weights
        self.prices = np.ones(n) if prices is None else np.asarray(prices, float).copy()
        self.continuation_factors = _norm_factors(continuation_factors, n)
        self.n_samples, self.max_rollout_hours, self.seed = int(n_samples), int(max_rollout_hours), int(seed)
        self.max_candidates: int | None = None if not max_candidates else int(max_candidates)
        self._sim_start_offset, self._elapsed_hours = int(sim_start_offset), int(sim_start_offset)
        self.waste_aware, self.pack_mode, self.correlation_mode = bool(waste_aware), pack_mode, correlation_mode
        self.use_analytic_when_exact = bool(use_analytic_when_exact) if use_analytic is None else bool(use_analytic)
        self._hourly_by_decision = hourly_by_decision
        self._cum_by_decision = {int(k): _cum_hourly(np.asarray(v, float)) for k, v in hourly_by_decision.items()} if (hourly_by_decision is not None and not callable(hourly_by_decision)) else None
        self._cum = _cum_hourly(_pad_hourly(hourly_forecast, tail_mean_168, day_of_week_start, n)) if hourly_forecast is not None else None
        if isinstance(overdispersion, OverdispersionModel):
            self.item_phi = np.maximum(overdispersion.item_phi.copy(), 0.0)
            rho = overdispersion.daily_ar1_rho if ar1_rho is None else float(ar1_rho)
        elif isinstance(overdispersion, (int, float)):
            self.item_phi, rho = np.full(n, max(0.0, float(overdispersion)), float), (0.0 if ar1_rho is None else float(ar1_rho))
        else:
            self.item_phi, rho = np.maximum(np.asarray(overdispersion, float).copy(), 0.0), (0.0 if ar1_rho is None else float(ar1_rho))
        self.ar1_rho = min(max(float(rho), _MIN_RHO), _MAX_RHO)
        self._gcache = {float(v): _stratified_gamma_multipliers(float(v), self.n_samples) for v in np.unique(self.item_phi)}
        self.analytic_evals, self.crn_evals = 0, 0
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours, self.analytic_evals, self.crn_evals, self.last_decision_meta = self._sim_start_offset, 0, 0, None

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        dec = np.asarray(obs.deciding, bool)
        hrs = np.where(dec, self.protection[:, obs.hour_of_day], 0)
        if self._cum is not None:
            cum, sc = self._cum, self._elapsed_hours
        elif self._cum_by_decision is not None:
            cum, sc = self._cum_by_decision[self._elapsed_hours], 0
        else:
            assert callable(self._hourly_by_decision)
            cum, sc = _cum_hourly(np.asarray(self._hourly_by_decision(self._elapsed_hours, obs), float)), 0
        mt = int(cum.shape[0]) - 1
        sc = min(max(sc, 0), mt)
        mu_p = cum[np.minimum(sc + hrs, mt), self._items] - cum[sc, self._items]
        fac = self.continuation_factors[:, obs.hour_of_day // 4]
        pos = (obs.on_hand.sum(-1) + obs.open_qty.sum(-1)).astype(np.int64)
        outd = expected_outdating_from_cum(cum, sc, obs.on_hand, obs.hours_to_expiry) if self.waste_aware else np.zeros(self._n_items)
        tgt = np.where(dec, np.ceil(fac * mu_p), 0)
        raw_b1 = np.maximum(0, np.ceil(tgt - pos + outd) if self.waste_aware else tgt - pos).astype(np.int64)
        cp_a, fb = np.asarray(obs.case_pack, np.int64), dec & (~np.asarray(obs.data_quality_ok, bool))
        proj_b1 = np.where(dec, project_to_case_pack(raw_b1, cp_a, self.pack_mode), 0).astype(np.int64)
        chosen, raw_out = np.zeros(self._n_items, np.int64), np.zeros(self._n_items, np.int64)
        for ri in np.nonzero(dec)[0]:
            i = int(ri)
            if bool(fb[i]):
                continue
            sp, sl_i, cp_i, qb1 = self.suppliers[int(self.item_supplier[i])], int(self.shelf_life_hours[i]), int(cp_a[i]), int(proj_b1[i])
            mu_i, phi_i, lead = float(mu_p[i]), float(self.item_phi[i]), sp.lead_time_hours
            hor = max(min(self.max_rollout_hours, int(hrs[i]) + sl_i + 24), lead + sl_i + 1)
            lm = obs.on_hand[i] > 0
            iq, ih = np.asarray(obs.on_hand[i, lm], np.int64), np.maximum(np.asarray(obs.hours_to_expiry[i, lm], np.int64), 0)
            oq_i, od_i = [], []
            for s in range(OPEN_ORDER_SLOTS):
                q, d = int(obs.open_qty[i, s]), max(1, lead - max(int(obs.open_age_hours[i, s]), 0))
                if q > 0 and d <= hor:
                    oq_i.append(q)
                    od_i.append(d)
            ev, fcut = _event_grid(sp, obs.hour_of_day, ih, od_i, sl_i, hor, self.correlation_mode != "shared_rollout")
            ci = cum[:, i]
            if sc + ev[-1] > mt:
                raise ValueError(f"forecast horizon too short for B-Opt item {i}: need {sc + ev[-1]}h, have {mt}h")
            use_sh = self.use_analytic_when_exact and _can_use_analytic_single_period(lead_time=lead, shelf_life=sl_i, init_qty=iq, init_hte=ih, open_due_init=od_i, future_cutoffs=fcut, ar1_rho=self.ar1_rho, correlation_mode=self.correlation_mode)
            use_id = self.use_analytic_when_exact and self.correlation_mode == "independent_daily" and _can_use_analytic_single_period(lead_time=lead, shelf_life=sl_i, init_qty=iq, init_hte=ih, open_due_init=od_i, future_cutoffs=fcut, ar1_rho=self.ar1_rho, correlation_mode="shared_rollout")
            if use_sh or use_id:
                ml = max(0.0, float(ci[sc + lead + sl_i] - ci[sc + lead]))
                i_arr = int((iq[ih == sl_i] if lead == 0 else iq[ih > lead]).sum()) + sum(q for q, d in zip(oq_i, od_i, strict=True) if d == lead)
                cands = np.arange(0, max(qb1 + 2 * cp_i, int(math.ceil((ml + 4.0 * math.sqrt(max(ml + phi_i * ml**2, 1.0))) / cp_i)) * cp_i) + cp_i, cp_i, dtype=np.int64)
                dmus: list[float] | None = None
                if use_id:
                    dmus, ch = [], lead
                    while ch < lead + sl_i:
                        nh = min(lead + sl_i, ch + (24 - ((obs.hour_of_day + ch) % 24)))
                        dmus.append(max(0.0, float(ci[sc + nh] - ci[sc + ch])))
                        ch = nh
                costs = _analytic_single_period_costs(candidates=cands, mu_life=ml, phi=phi_i, shelf_life=sl_i, init_stock_at_arrival=i_arr, price=float(self.prices[i]), weights=self.weights, day_mus=dmus, correlation_mode=("independent_daily" if use_id else "shared_rollout"))
                self.analytic_evals += 1
            else:
                cands = _cand_grid(qb1, cp_i, mu_i, self.max_candidates, phi_i)
                ct: dict[int, int] = {}
                for rh in fcut:
                    hod_f = (obs.hour_of_day + rh) % 24
                    e_idx = sc + rh + int(self.protection[i, hod_f])
                    if e_idx > mt:
                        raise ValueError(
                            f"forecast horizon too short for continuation item {i}: "
                            f"need {e_idx}h, have {mt}h"
                        )
                    ct[rh] = int(
                        math.ceil(
                            float(self.continuation_factors[i, hod_f // 4])
                            * max(0.0, float(ci[e_idx] - ci[sc + rh]))
                        )
                    )
                d_ids = [(obs.hour_of_day + ev[iv]) // 24 for iv in range(len(ev) - 1)]
                dm = _sample_daily_gamma_multipliers(rng=None, n_days=max(d_ids, default=0) + 1, n_samples=self.n_samples, phi=phi_i, gamma_mult=self._gcache[phi_i], correlation_mode=self.correlation_mode, ar1_rho=self.ar1_rho, seed=self.seed, item_idx=i, elapsed_hour=self._elapsed_hours)
                dp = np.zeros((self.n_samples, len(ev) - 1), np.int64)
                su, sv, frng = int(self.seed) & ((1 << 64) - 1), ((int(self._elapsed_hours) & 0x3FFF) * 1024) + (np.arange(self.n_samples, dtype=np.int64) & 0x3FF), None
                for iv in range(len(ev) - 1):
                    if (mi := max(0.0, float(ci[sc + ev[iv + 1]] - ci[sc + ev[iv]]))) > 0.0:
                        rates = np.maximum(mi * dm[:, d_ids[iv]], 0.0)
                        if float(rates.max()) <= min(40.0, _POISSON_MAX_MEAN) and iv < 128 and self.n_samples <= 1024:
                            dp[:, iv] = poisson_inverse(uniforms(su, Purpose.DEMAND, i & 0xFFFFF, sv, 128 + iv), rates)
                        else:
                            frng = frng or np.random.default_rng([self.seed, i, self._elapsed_hours])
                            dp[:, iv] = frng.poisson(rates)
                costs = _sim_crn(cands, dp, ev, fcut, lead, sl_i, iq, ih, oq_i, od_i, ct, ci, sc, cp_i, self.pack_mode, self.waste_aware, float(self.prices[i]), self.weights)
                self.crn_evals += 1
            bm = np.nonzero(cands == qb1)[0]
            chosen[i] = raw_out[i] = qb1 if (bm.size and float(costs[int(bm[0])]) <= float(costs.min()) + 1e-12) else int(cands[int(np.argmin(costs))])
        self.last_decision_meta = {"raw_order": raw_out.copy(), "used_fallback": fb.copy(), "forecast_mu": np.where(dec, mu_p, 0.0).astype(float), "forecast_q": np.where(dec, fac * mu_p, 0.0).astype(float), "expected_outdating": np.where(dec, outd, 0.0).astype(float)}
        return chosen
