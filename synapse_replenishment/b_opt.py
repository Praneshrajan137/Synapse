"""B-Opt: forecast-conditioned NB stochastic replenishment policy (analytic + CRN)."""

from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np
import numpy.typing as npt
import scipy.special as sp_special
import scipy.stats as sp_stats

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_kernel.release.rng import Purpose, uniforms
from synapse_kernel.release.sampling import MAX_MEAN as _PMAX
from synapse_kernel.release.sampling import poisson_inverse
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
from synapse_replenishment.policies import (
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

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
CorrelationMode = Literal["independent_daily", "ar1_daily", "shared_rollout"]
_NO_EXP: Final[int] = 1 << 40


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
        need = max(
            need,
            max(mp, max(s.lead_time_hours for s in suppliers))
            + int(np.asarray(shelf_life_hours).max())
            + 24
            + mp,
        )
    wlen, out = max(HOURS_PER_WEEK, need), {}
    for rd in range(n_days):
        cd = start_day + rd
        for hod in cuts:
            rh = rd * 24 + hod
            if rh >= n_h:
                continue
            parts = [np.asarray(bundle_gap1.hourly_table[cd, hod:, :], float)]
            used = int(parts[0].shape[0])
            if cd + 1 < bundle_gap2.hourly_table.shape[0]:
                parts.append(np.asarray(bundle_gap2.hourly_table[cd + 1, :, :], float))
                used += 24
            if (tn := max(0, wlen - used)) > 0:
                parts.append(
                    np.asarray(
                        tail_mean_168[
                            ((day_of_week_start * 24 + rh + used) % HOURS_PER_WEEK + np.arange(tn))
                            % HOURS_PER_WEEK
                        ],
                        float,
                    )
                )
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
        object.__setattr__(
            self, "daily_ar1_rho", min(max(rho if math.isfinite(rho) else 0.0, -0.5), 0.9)
        )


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
    r = (
        float(np.mean((z0 - float(z0.mean())) * (z1 - float(z1.mean()))) / den)
        if den > 1e-18
        else 0.0
    )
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

    g, st = (
        _phi(obs[ok], pred[ok]),
        (
            np.asarray(shelf_life_hours, np.int64)
            if (stratify_by == "shelf_life" and shelf_life_hours is not None)
            else np.zeros(obs.shape[0], np.int64)
        ),
    )
    sp, sc, ip = {}, {}, np.full(obs.shape[0], g, float)
    for rs in np.unique(st):
        sv, sel = int(rs), st == rs
        sm = ok & sel[:, None]
        sc[sv] = int(sm.sum())
        sp[sv] = ip[sel] = _phi(obs[sm], pred[sm]) if sc[sv] >= min_obs else g
    return OverdispersionModel(
        g,
        sp,
        sc,
        stratify_by,
        ip,
        estimate_daily_ar1_rho(obs, pred, val_mask=val_mask, phi_per_item=ip),
    )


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
    while (
        max_d is None
        and hi < 50_000
        and float(sp_stats.poisson.sf(hi, mf) if r == 0 else sp_stats.nbinom.sf(hi, r, p_nb))
        > tail_prob
    ):
        hi = int(hi * 1.5) + 4
    sup = np.arange(0, hi + 1, dtype=np.int64)
    raw = np.asarray(
        sp_stats.poisson.pmf(sup, mf) if r == 0 else sp_stats.nbinom.pmf(sup, r, p_nb), float
    )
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
                m_t = float(wt @ lt)
                if abs(m_t - 1.0) < 1e-3 and abs(float(wt @ ((lt - m_t) ** 2)) - pf) <= max(
                    1e-3, 1e-2 * pf
                ):
                    lp, qw, ok_gl = lt, wt, True
        except Exception:  # noqa: BLE001
            ok_gl = False
    if not ok_gl:
        nq = max(int(n_quad), 512)
        q = np.asarray(
            sp_stats.gamma.ppf((np.arange(nq, dtype=float) + 0.5) / nq, a=shape, scale=pf), float
        )
        lp = np.maximum(np.where(np.isfinite(q), q, 1.0), 0.0)
        lp, qw = lp / max(float(lp.mean()), 1e-12), np.full(nq, 1.0 / nq)
    mr = float(mt * float(lp.max()))
    sup = np.arange(
        0,
        min(50_000, max(1, int(math.ceil(mr + 6.0 * math.sqrt(max(mr, 1.0)) + 8.0)))) + 1,
        dtype=np.int64,
    )
    pmf = np.zeros(sup.size, float)
    for lk, wk in zip(lp, qw, strict=True):
        pk = np.maximum(
            np.where(
                np.isfinite(p := np.asarray(sp_stats.poisson.pmf(sup, mt * float(lk)), float)),
                p,
                0.0,
            ),
            0.0,
        )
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
    pmf = (
        convolve_discrete_pmfs([exact_nb_pmf(float(m), phi) for m in day_mus if float(m) > 0])
        if (correlation_mode == "independent_daily" and day_mus)
        else exact_nb_pmf(mu_life, phi)
    )
    d, q, tl = (
        np.arange(0, pmf.shape[0], dtype=float),
        (candidates + init_stock_at_arrival).astype(float),
        float(shelf_life),
    )
    ed, e_s = float(np.dot(d, pmf)), np.minimum(q[:, None], d[None, :]) @ pmf
    h2 = (
        np.where(
            d[None, :] <= q[:, None],
            (2.0 * q[:, None] - d[None, :]) * tl,
            (q[:, None] ** 2 / np.maximum(d[None, :], 1.0)) * tl,
        )
        @ pmf
    )
    return np.asarray(
        price
        * (
            weights.lost_sale * ((ed - e_s) + max(0.0, mu_life - ed))
            + weights.waste * (q - e_s)
            + weights.holding_per_h2 * h2
        ),
        float,
    )


def _stratified_gamma_multipliers(phi: float, n: int) -> F64:
    if phi <= 1e-12:
        return np.ones(n, float)
    raw = np.asarray(
        sp_stats.gamma.ppf((np.arange(n, dtype=float) + 0.5) / n, a=1.0 / phi, scale=phi), float
    )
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
            return np.asarray(
                uniforms(
                    int(seed) & ((1 << 64) - 1), Purpose.DAY_ITEM, item_idx & 0xFFFFF, sl, di & 0xFF
                ),
                float,
            )
        return np.asarray(
            (rng or np.random.default_rng([int(seed or 0), item_idx, elapsed_hour, di])).random(
                cnt
            ),
            float,
        )

    if correlation_mode == "shared_rollout":
        return np.broadcast_to(
            gamma_mult[np.argsort(_u(0, n_samples), kind="stable")][:, None], (n_samples, n_days)
        ).copy()
    if correlation_mode == "independent_daily":
        return np.column_stack(
            [gamma_mult[np.argsort(_u(d, n_samples), kind="stable")] for d in range(n_days)]
        )
    rho = min(max(float(ar1_rho), -0.5), 0.9)
    sc, half = math.sqrt(max(1.0 - rho * rho, 0.0)), n_samples // 2
    zh = np.empty((half, n_days), float) if half > 0 else np.zeros((0, n_days), float)
    if half > 0:
        zh[:, 0] = sp_stats.norm.ppf(np.clip(_u(0, half), 1e-6, 1.0 - 1e-6))
        for d in range(1, n_days):
            zh[:, d] = rho * zh[:, d - 1] + sc * sp_stats.norm.ppf(
                np.clip(_u(d, half), 1e-6, 1.0 - 1e-6)
            )
    z = np.concatenate([zh, -zh, *([np.zeros((1, n_days))] if 2 * half < n_samples else [])], 0)
    raw = np.asarray(
        sp_stats.gamma.ppf(np.clip(sp_stats.norm.cdf(z), 1e-6, 1.0 - 1e-6), a=1.0 / phi, scale=phi),
        float,
    )
    mult = np.where(np.isfinite(raw) & (raw >= 0.0), raw, 1.0)
    return np.asarray(
        mult / np.maximum(mult.mean(axis=0, keepdims=True), 1e-12) if n_samples >= 16 else mult,
        float,
    )


def _sim_crn(
    cands: I64,
    dp: I64,
    ev: list[int],
    fc: dict[int, int],
    lead: int,
    sl: int,
    iq: I64,
    ih: I64,
    oq: list[int],
    od: list[int],
    ct: dict[int, int],
    ci: F64,
    sc: int,
    cp: int,
    pm: str,
    price: float,
    w: Weights,
) -> F64:
    ns, nc = int(dp.shape[0]), int(cands.shape[0])
    nt, nsl = nc * ns, max(1, iq.size + len(od) + len(fc) + 4)
    qty, exp = np.zeros((nt, nsl), np.int64), np.full((nt, nsl), _NO_EXP, np.int64)
    hd, rows, bat, act, oh = (
        np.zeros(nt, np.int64),
        np.arange(0, nt, dtype=np.int64),
        np.full(nt, iq.size, np.int64),
        int(iq.size),
        np.full(nt, int(iq.sum()), np.int64),
    )
    if iq.size:
        qty[:, : iq.size], exp[:, : iq.size] = iq[None, :], ih[None, :]
    tiled = np.repeat(cands, ns)
    pend: dict[int, I64] = {lead: tiled.copy()}
    olist: list[tuple[int, I64]] = [
        (lead, tiled.copy()),
        *((d, np.full(nt, q, np.int64)) for q, d in zip(oq, od, strict=True)),
    ]
    for q, d in zip(oq, od, strict=True):
        pend[d] = pend[d] + q if d in pend else np.full(nt, q, np.int64)
    lost, waste, h2, cpa, mt = (
        np.zeros(nt),
        np.zeros(nt),
        np.zeros(nt),
        np.full(nt, cp, np.int64),
        int(ci.shape[0]) - 1,
    )
    for iv in range(len(ev) - 1):
        h0, h1 = ev[iv], ev[iv + 1]
        while h0 > 0 and act > 0 and (fi := np.nonzero((bat > 0) & (exp[rows, hd] <= h0))[0]).size:
            fh = hd[fi]
            waste[fi], oh[fi] = waste[fi] + qty[fi, fh], oh[fi] - qty[fi, fh]
            qty[fi, fh], exp[fi, fh], hd[fi], bat[fi] = 0, _NO_EXP, (fh + 1) % nsl, bat[fi] - 1
            act = int(bat.max())
        if h0 in pend and (ri := np.nonzero((aq := pend.pop(h0)) > 0)[0]).size:
            col = (hd[ri] + bat[ri]) % nsl
            qty[ri, col], exp[ri, col], bat[ri], oh[ri] = (
                aq[ri],
                h0 + sl,
                bat[ri] + 1,
                oh[ri] + aq[ri],
            )
            act = int(bat.max())
        olist = [(d, q) for d, q in olist if d > h0]
        if h0 in fc:
            ip, outd, si, cons = (
                oh + sum((q for _, q in olist), np.zeros(nt, np.int64)),
                np.zeros(nt),
                min(max(sc + h0, 0), mt),
                np.zeros(nt),
            )
            for b in range(act):
                vb, cb = b < bat, (hd + b) % nsl
                qb = np.where(vb, qty[rows, cb], 0).astype(float)
                if bool((qb > 0).any()):
                    eb = np.maximum(np.where(vb, exp[rows, cb] - h0, 0), 0)
                    u = np.minimum(
                        qb, np.maximum(0.0, (ci[np.minimum(si + eb, mt)] - float(ci[si])) - cons)
                    )
                    cons, outd = cons + u, outd + qb - u
            if bool(
                (
                    (
                        pq := project_to_case_pack(
                            np.maximum(0, np.ceil(ct[h0] - ip + outd)).astype(np.int64), cpa, pm
                        )
                    )
                    > 0
                ).any()
            ):
                ar = fc[h0]
                pend[ar] = pend[ar] + pq if ar in pend else pq
                olist.append((ar, pq))
        dem, oh_s = np.tile(dp[:, iv], nc), oh
        sold = np.minimum(dem, oh_s)
        if act > 0 and bool((sold > 0).any()):
            offs = np.arange(0, act, dtype=np.int64)[None, :]
            r2 = (hd[:, None] + offs) % nsl
            vl = offs < bat[:, None]
            lq = np.where(vl, qty[rows[:, None], r2], 0)
            qty[rows[:, None], r2] = np.where(
                vl,
                lq - np.clip(sold[:, None] - (np.cumsum(lq, 1) - lq), 0, lq),
                qty[rows[:, None], r2],
            )
        oh, dt = oh_s - sold, float(h1 - h0)
        lost += dem - sold
        h2 += np.where(
            dem <= oh_s, (oh_s + oh) * dt, (oh_s.astype(float) ** 2 / np.maximum(dem, 1.0)) * dt
        )
    return np.asarray(
        (price * (w.lost_sale * lost + w.waste * waste + w.holding_per_h2 * h2))
        .reshape(nc, ns)
        .mean(1),
        float,
    )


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
        sup_idx = np.asarray(item_supplier, np.int64)
        n = int(sup_idx.shape[0])
        self._n, self._items, self.suppliers = n, np.arange(0, n, dtype=np.int64), tuple(suppliers)
        self.item_supplier, self.shelf_life_hours = (
            sup_idx.copy(),
            np.asarray(shelf_life_hours, np.int64).copy(),
        )
        self.protection = protection_hours_table(self.suppliers, sup_idx)
        self.weights, self.prices = (
            weights,
            (np.ones(n) if prices is None else np.asarray(prices, float).copy()),
        )
        self.continuation_factors = _norm_factors(continuation_factors, n)
        self.n_samples, self.max_rollout_hours, self.seed = (
            int(n_samples),
            int(max_rollout_hours),
            int(seed),
        )
        self.max_candidates: int | None = None if not max_candidates else int(max_candidates)
        self._offset, self._elapsed, self.pack_mode, self.correlation_mode = (
            int(sim_start_offset),
            int(sim_start_offset),
            pack_mode,
            correlation_mode,
        )
        self.use_analytic_when_exact = (
            bool(use_analytic_when_exact) if use_analytic is None else bool(use_analytic)
        )
        self._hbd = hourly_by_decision
        self._cbd = (
            {int(k): _cum_hourly(np.asarray(v, float)) for k, v in hourly_by_decision.items()}
            if (hourly_by_decision is not None and not callable(hourly_by_decision))
            else None
        )
        self._cum = (
            _cum_hourly(_pad_hourly(hourly_forecast, tail_mean_168, day_of_week_start, n))
            if hourly_forecast is not None
            else None
        )
        if isinstance(overdispersion, OverdispersionModel):
            self.item_phi, rho = (
                np.maximum(overdispersion.item_phi.copy(), 0.0),
                (overdispersion.daily_ar1_rho if ar1_rho is None else float(ar1_rho)),
            )
        else:
            vals = (
                np.full(n, float(overdispersion))
                if isinstance(overdispersion, (int, float))
                else np.asarray(overdispersion, float)
            )
            self.item_phi, rho = (
                np.maximum(vals.copy(), 0.0),
                (0.0 if ar1_rho is None else float(ar1_rho)),
            )
        self.ar1_rho = min(max(float(rho), -0.5), 0.9)
        self._gcache = {
            float(v): _stratified_gamma_multipliers(float(v), self.n_samples)
            for v in np.unique(self.item_phi)
        }
        self.analytic_evals = self.crn_evals = 0
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n:
            raise ValueError(f"expected {self._n} items, got {n_items}")
        self._elapsed, self.analytic_evals, self.crn_evals, self.last_decision_meta = (
            self._offset,
            0,
            0,
            None,
        )

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed += int(obs.sales.shape[0])
        dec = np.asarray(obs.deciding, bool)
        hrs = np.where(dec, self.protection[:, obs.hour_of_day], 0)
        if self._cum is not None:
            cum, sc = self._cum, self._elapsed
        elif self._cbd is not None:
            cum, sc = self._cbd[self._elapsed], 0
        else:
            assert callable(self._hbd)
            cum, sc = _cum_hourly(np.asarray(self._hbd(self._elapsed, obs), float)), 0
        mt = int(cum.shape[0]) - 1
        sc = min(max(sc, 0), mt)
        mu_p = cum[np.minimum(sc + hrs, mt), self._items] - cum[sc, self._items]
        fac, pos = (
            self.continuation_factors[:, obs.hour_of_day // 4],
            (obs.on_hand.sum(-1) + obs.open_qty.sum(-1)).astype(np.int64),
        )
        outd = expected_outdating_from_cum(cum, sc, obs.on_hand, obs.hours_to_expiry)
        cp_a, fb = (
            np.asarray(obs.case_pack, np.int64),
            dec & (~np.asarray(obs.data_quality_ok, bool)),
        )
        pb1 = np.where(
            dec,
            project_to_case_pack(
                np.maximum(0, np.ceil(np.where(dec, np.ceil(fac * mu_p), 0) - pos + outd)).astype(
                    np.int64
                ),
                cp_a,
                self.pack_mode,
            ),
            0,
        ).astype(np.int64)
        chosen = np.zeros(self._n, np.int64)
        for ri in np.nonzero(dec)[0]:
            i = int(ri)
            if bool(fb[i]):
                continue
            sp, sl, cp, qb1, mu, phi = (
                self.suppliers[int(self.item_supplier[i])],
                int(self.shelf_life_hours[i]),
                int(cp_a[i]),
                int(pb1[i]),
                float(mu_p[i]),
                float(self.item_phi[i]),
            )
            lead, hor = (
                sp.lead_time_hours,
                max(
                    min(self.max_rollout_hours, int(hrs[i]) + sl + 24), sp.lead_time_hours + sl + 1
                ),
            )
            lm = obs.on_hand[i] > 0
            iq, ih = (
                np.asarray(obs.on_hand[i, lm], np.int64),
                np.maximum(np.asarray(obs.hours_to_expiry[i, lm], np.int64), 0),
            )
            oq_od = [
                (int(obs.open_qty[i, s]), max(1, lead - max(int(obs.open_age_hours[i, s]), 0)))
                for s in range(OPEN_ORDER_SLOTS)
                if int(obs.open_qty[i, s]) > 0
                and max(1, lead - max(int(obs.open_age_hours[i, s]), 0)) <= hor
            ]
            oq, od = [x[0] for x in oq_od], [x[1] for x in oq_od]
            ev_s = {
                0,
                hor,
                *(h for h in (lead, lead + sl, *(int(x) for x in ih), *od) if 0 < h <= hor),
            }
            if self.correlation_mode != "shared_rollout":
                ev_s.update(rh for rh in range(1, hor) if (obs.hour_of_day + rh) % 24 == 0)
            cs, fc = set(sp.cutoff_hours), {}
            for rh in range(1, hor):
                if (obs.hour_of_day + rh) % 24 in cs:
                    fc[rh] = arr = rh + lead
                    ev_s.update([rh, *(x for x in (arr, arr + sl) if x <= hor)])
            ev, ci = sorted(ev_s), cum[:, i]
            if sc + ev[-1] > mt:
                raise ValueError(
                    f"forecast horizon too short for B-Opt item {i}: "
                    f"need {sc + ev[-1]}h, have {mt}h"
                )
            no_ov = (
                not any(0 < d < lead + sl and d + sl > lead for d in od)
                and not any(lead < a < lead + sl for a in fc.values())
                and (
                    not bool((iq > 0).any())
                    or bool(np.all(ih[iq > 0] == sl if lead == 0 else ih[iq > 0] <= lead))
                )
            )
            if (
                self.use_analytic_when_exact
                and float(self.ar1_rho) == 0.0
                and no_ov
                and self.correlation_mode in ("shared_rollout", "independent_daily")
            ):
                ml = max(0.0, float(ci[sc + lead + sl] - ci[sc + lead]))
                ia = int((iq[ih == sl] if lead == 0 else iq[ih > lead]).sum()) + sum(
                    q for q, d in zip(oq, od, strict=True) if d == lead
                )
                cands = np.arange(
                    0,
                    max(
                        qb1 + 2 * cp,
                        int(math.ceil((ml + 4.0 * math.sqrt(max(ml + phi * ml**2, 1.0))) / cp))
                        * cp,
                    )
                    + cp,
                    cp,
                    dtype=np.int64,
                )
                dmus: list[float] | None = None
                if self.correlation_mode == "independent_daily":
                    dmus, ch = [], lead
                    while ch < lead + sl:
                        nh = min(lead + sl, ch + (24 - ((obs.hour_of_day + ch) % 24)))
                        dmus.append(max(0.0, float(ci[sc + nh] - ci[sc + ch])))
                        ch = nh
                costs = _analytic_single_period_costs(
                    candidates=cands,
                    mu_life=ml,
                    phi=phi,
                    shelf_life=sl,
                    init_stock_at_arrival=ia,
                    price=float(self.prices[i]),
                    weights=self.weights,
                    day_mus=dmus,
                    correlation_mode=self.correlation_mode,
                )
                self.analytic_evals += 1
            else:
                std = math.sqrt(max(mu + phi * mu**2, 1.0))
                full = np.arange(
                    0,
                    int(math.ceil(max(qb1 + 2.0 * cp, max(qb1, mu) + 4.0 * std) / cp)) * cp + cp,
                    cp,
                    dtype=np.int64,
                )
                cands = (
                    full
                    if (not self.max_candidates or full.size <= self.max_candidates)
                    else np.unique(
                        np.append(
                            full[
                                np.linspace(
                                    0, full.size - 1, num=self.max_candidates, dtype=np.int64
                                )
                            ],
                            [0, qb1, int(full[-1])],
                        )
                    )
                )
                ct = {
                    rh: int(
                        math.ceil(
                            float(self.continuation_factors[i, ((obs.hour_of_day + rh) % 24) // 4])
                            * max(
                                0.0,
                                float(
                                    ci[
                                        sc
                                        + rh
                                        + int(self.protection[i, (obs.hour_of_day + rh) % 24])
                                    ]
                                    - ci[sc + rh]
                                ),
                            )
                        )
                    )
                    for rh in fc
                    if sc + rh + int(self.protection[i, (obs.hour_of_day + rh) % 24]) <= mt
                }
                if len(ct) != len(fc):
                    raise ValueError(f"forecast horizon too short for continuation item {i}")
                d_ids = [(obs.hour_of_day + ev[iv]) // 24 for iv in range(len(ev) - 1)]
                dm = _sample_daily_gamma_multipliers(
                    rng=None,
                    n_days=max(d_ids, default=0) + 1,
                    n_samples=self.n_samples,
                    phi=phi,
                    gamma_mult=self._gcache[phi],
                    correlation_mode=self.correlation_mode,
                    ar1_rho=self.ar1_rho,
                    seed=self.seed,
                    item_idx=i,
                    elapsed_hour=self._elapsed,
                )
                dp, su, sv, frng = (
                    np.zeros((self.n_samples, len(ev) - 1), np.int64),
                    int(self.seed) & ((1 << 64) - 1),
                    ((int(self._elapsed) & 0x3FFF) * 1024)
                    + (np.arange(0, self.n_samples, dtype=np.int64) & 0x3FF),
                    None,
                )
                for iv in range(len(ev) - 1):
                    if (mi := max(0.0, float(ci[sc + ev[iv + 1]] - ci[sc + ev[iv]]))) > 0:
                        rates = np.maximum(mi * dm[:, d_ids[iv]], 0.0)
                        if (
                            float(rates.max()) <= min(40.0, _PMAX)
                            and iv < 128
                            and self.n_samples <= 1024
                        ):
                            dp[:, iv] = poisson_inverse(
                                uniforms(su, Purpose.DEMAND, i & 0xFFFFF, sv, 128 + iv), rates
                            )
                        else:
                            frng = frng or np.random.default_rng([self.seed, i, self._elapsed])
                            dp[:, iv] = frng.poisson(rates)
                costs = _sim_crn(
                    cands,
                    dp,
                    ev,
                    fc,
                    lead,
                    sl,
                    iq,
                    ih,
                    oq,
                    od,
                    ct,
                    ci,
                    sc,
                    cp,
                    self.pack_mode,
                    float(self.prices[i]),
                    self.weights,
                )
                self.crn_evals += 1
            bm = np.nonzero(cands == qb1)[0]
            chosen[i] = (
                qb1
                if (bm.size and float(costs[int(bm[0])]) <= float(costs.min()) + 1e-12)
                else int(cands[int(np.argmin(costs))])
            )
        self.last_decision_meta = {
            "raw_order": chosen.copy(),
            "used_fallback": fb.copy(),
            "forecast_mu": np.where(dec, mu_p, 0.0).astype(float),
            "forecast_q": np.where(dec, fac * mu_p, 0.0).astype(float),
            "expected_outdating": np.where(dec, outd, 0.0).astype(float),
        }
        return chosen
