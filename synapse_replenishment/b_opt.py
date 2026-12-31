"""B-Opt: forecast-conditioned NB stochastic replenishment policy (analytic + CRN)."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_kernel.release.rng import Purpose, uniforms
from synapse_kernel.release.sampling import MAX_MEAN as _PMAX
from synapse_kernel.release.sampling import poisson_inverse
from synapse_replenishment.b_opt_math import (
    F64,
    I64,
    BoolArr,
    CorrelationMode,
    OverdispersionModel,
    _analytic_single_period_costs,
    _cum_hourly,
    _discrete_nb_pmf,
    _norm_factors,
    _pad_hourly,
    _sample_daily_gamma_multipliers,
    _stratified_gamma_multipliers,
    build_causal_hourly_by_decision,
    convolve_discrete_pmfs,
    convolve_with_common_shock,
    estimate_daily_ar1_rho,
    exact_nb_pmf,
    fit_overdispersion,
    quantile_ratios_from_bundle,
)
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
from synapse_replenishment.policies import (
    expected_outdating_from_cum,
    project_to_case_pack,
    protection_hours_table,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from synapse_replenishment.manifest import SupplierSpec

__all__ = [
    "F64",
    "I64",
    "BoolArr",
    "CorrelationMode",
    "ForecastStochasticOptPolicy",
    "OverdispersionModel",
    "_analytic_single_period_costs",
    "_cum_hourly",
    "_discrete_nb_pmf",
    "_norm_factors",
    "_pad_hourly",
    "_sample_daily_gamma_multipliers",
    "_stratified_gamma_multipliers",
    "build_causal_hourly_by_decision",
    "convolve_discrete_pmfs",
    "convolve_with_common_shock",
    "estimate_daily_ar1_rho",
    "exact_nb_pmf",
    "fit_overdispersion",
    "quantile_ratios_from_bundle",
]
_NO_EXP: Final[int] = 1 << 40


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
    hd, rows = np.zeros(nt, np.int64), np.arange(0, nt, dtype=np.int64)
    bat, act = np.full(nt, iq.size, np.int64), int(iq.size)
    oh = np.full(nt, int(iq.sum()), np.int64)
    if iq.size:
        qty[:, : iq.size], exp[:, : iq.size] = iq[None, :], ih[None, :]
    tiled = np.repeat(cands, ns)
    pend: dict[int, I64] = {lead: tiled.copy()}
    olist: list[tuple[int, I64]] = [(lead, tiled.copy())]
    for q, d in zip(oq, od, strict=True):
        arr = np.full(nt, q, np.int64)
        olist.append((d, arr))
        pend[d] = pend[d] + q if d in pend else arr
    lost, waste, h2 = np.zeros(nt), np.zeros(nt), np.zeros(nt)
    cpa, mt = np.full(nt, cp, np.int64), int(ci.shape[0]) - 1
    for iv in range(len(ev) - 1):
        h0, h1 = ev[iv], ev[iv + 1]
        while h0 > 0 and act > 0 and (fi := np.nonzero((bat > 0) & (exp[rows, hd] <= h0))[0]).size:
            fh = hd[fi]
            waste[fi], oh[fi] = waste[fi] + qty[fi, fh], oh[fi] - qty[fi, fh]
            qty[fi, fh], exp[fi, fh], hd[fi], bat[fi] = 0, _NO_EXP, (fh + 1) % nsl, bat[fi] - 1
            act = int(bat.max())
        if h0 in pend and (ri := np.nonzero((aq := pend.pop(h0)) > 0)[0]).size:
            col = (hd[ri] + bat[ri]) % nsl
            qty[ri, col], exp[ri, col] = aq[ri], h0 + sl
            bat[ri], oh[ri] = bat[ri] + 1, oh[ri] + aq[ri]
            act = int(bat.max())
        olist = [(d, q) for d, q in olist if d > h0]
        if h0 in fc:
            ip = oh + sum((q for _, q in olist), np.zeros(nt, np.int64))
            outd, si, cons = np.zeros(nt), min(max(sc + h0, 0), mt), np.zeros(nt)
            for b in range(act):
                vb, cb = b < bat, (hd + b) % nsl
                qb = np.where(vb, qty[rows, cb], 0).astype(float)
                if bool((qb > 0).any()):
                    eb = np.maximum(np.where(vb, exp[rows, cb] - h0, 0), 0)
                    rem = (ci[np.minimum(si + eb, mt)] - float(ci[si])) - cons
                    u = np.minimum(qb, np.maximum(0.0, rem))
                    cons, outd = cons + u, outd + qb - u
            raw_o = np.maximum(0, np.ceil(ct[h0] - ip + outd)).astype(np.int64)
            pq = project_to_case_pack(raw_o, cpa, pm)
            if bool((pq > 0).any()):
                ar = fc[h0]
                pend[ar] = pend[ar] + pq if ar in pend else pq
                olist.append((ar, pq))
        dem, oh_s = np.tile(dp[:, iv], nc), oh
        sold = np.minimum(dem, oh_s)
        if act > 0 and bool((sold > 0).any()):
            offs = np.arange(0, act, dtype=np.int64)[None, :]
            r2, vl = (hd[:, None] + offs) % nsl, offs < bat[:, None]
            lq = np.where(vl, qty[rows[:, None], r2], 0)
            used = np.clip(sold[:, None] - (np.cumsum(lq, 1) - lq), 0, lq)
            qty[rows[:, None], r2] = np.where(vl, lq - used, qty[rows[:, None], r2])
        oh, dt = oh_s - sold, float(h1 - h0)
        lost += dem - sold
        h2_par = oh_s.astype(float) ** 2 / np.maximum(dem, 1.0)
        h2 += np.where(dem <= oh_s, (oh_s + oh) * dt, h2_par * dt)
    tot = price * (w.lost_sale * lost + w.waste * waste + w.holding_per_h2 * h2)
    return np.asarray(tot.reshape(nc, ns).mean(1), float)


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
        self.item_supplier = sup_idx.copy()
        self.shelf_life_hours = np.asarray(shelf_life_hours, np.int64).copy()
        self.protection = protection_hours_table(self.suppliers, sup_idx)
        self.weights = weights
        self.prices = np.ones(n) if prices is None else np.asarray(prices, float).copy()
        self.continuation_factors = _norm_factors(continuation_factors, n)
        self.n_samples, self.max_rollout_hours = int(n_samples), int(max_rollout_hours)
        self.seed = int(seed)
        self.max_candidates: int | None = None if not max_candidates else int(max_candidates)
        self._offset = self._elapsed = int(sim_start_offset)
        self.pack_mode, self.correlation_mode = pack_mode, correlation_mode
        an_def = bool(use_analytic_when_exact)
        self.use_analytic_when_exact = an_def if use_analytic is None else bool(use_analytic)
        self._hbd = hourly_by_decision
        hbd_map = hourly_by_decision is not None and not callable(hourly_by_decision)
        self._cbd = (
            {int(k): _cum_hourly(np.asarray(v, float)) for k, v in hourly_by_decision.items()}
            if (hbd_map and isinstance(hourly_by_decision, Mapping))
            else None
        )
        pad = (
            _pad_hourly(hourly_forecast, tail_mean_168, day_of_week_start, n)
            if (hourly_forecast is not None)
            else None
        )
        self._cum = _cum_hourly(pad) if pad is not None else None
        if isinstance(overdispersion, OverdispersionModel):
            self.item_phi = np.maximum(overdispersion.item_phi.copy(), 0.0)
            rho = overdispersion.daily_ar1_rho if ar1_rho is None else float(ar1_rho)
        else:
            is_num = isinstance(overdispersion, (int, float))
            vals = (
                np.full(n, float(overdispersion)) if is_num else np.asarray(overdispersion, float)
            )
            self.item_phi = np.maximum(vals.copy(), 0.0)
            rho = 0.0 if ar1_rho is None else float(ar1_rho)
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
        self._elapsed, self.analytic_evals, self.crn_evals = self._offset, 0, 0
        self.last_decision_meta = None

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
        fac = self.continuation_factors[:, obs.hour_of_day // 4]
        pos = (obs.on_hand.sum(-1) + obs.open_qty.sum(-1)).astype(np.int64)
        outd = expected_outdating_from_cum(cum, sc, obs.on_hand, obs.hours_to_expiry)
        cp_a = np.asarray(obs.case_pack, np.int64)
        fb = dec & (~np.asarray(obs.data_quality_ok, bool))
        raw_b1 = np.maximum(0, np.ceil(np.where(dec, np.ceil(fac * mu_p), 0) - pos + outd))
        pb1 = np.where(dec, project_to_case_pack(raw_b1.astype(np.int64), cp_a, self.pack_mode), 0)
        pb1 = pb1.astype(np.int64)
        chosen, hod = np.zeros(self._n, np.int64), obs.hour_of_day
        for ri in np.nonzero(dec)[0]:
            i = int(ri)
            if bool(fb[i]):
                continue
            sp, sl = self.suppliers[int(self.item_supplier[i])], int(self.shelf_life_hours[i])
            cp, qb1 = int(cp_a[i]), int(pb1[i])
            mu, phi = float(mu_p[i]), float(self.item_phi[i])
            lead = sp.lead_time_hours
            hor = max(min(self.max_rollout_hours, int(hrs[i]) + sl + 24), lead + sl + 1)
            lm = obs.on_hand[i] > 0
            iq = np.asarray(obs.on_hand[i, lm], np.int64)
            ih = np.maximum(np.asarray(obs.hours_to_expiry[i, lm], np.int64), 0)
            oq_od = [
                (int(obs.open_qty[i, s]), d)
                for s in range(OPEN_ORDER_SLOTS)
                if int(obs.open_qty[i, s]) > 0
                and (d := max(1, lead - max(int(obs.open_age_hours[i, s]), 0))) <= hor
            ]
            oq, od = [x[0] for x in oq_od], [x[1] for x in oq_od]
            ev_s = {
                0,
                hor,
                *(h for h in (lead, lead + sl, *(int(x) for x in ih), *od) if 0 < h <= hor),
            }
            if self.correlation_mode != "shared_rollout":
                ev_s.update(rh for rh in range(1, hor) if (hod + rh) % 24 == 0)
            cs, fc = set(sp.cutoff_hours), {}
            for rh in range(1, hor):
                if (hod + rh) % 24 in cs:
                    fc[rh] = arr = rh + lead
                    ev_s.update([rh, *(x for x in (arr, arr + sl) if x <= hor)])
            ev, ci = sorted(ev_s), cum[:, i]
            if sc + ev[-1] > mt:
                raise ValueError(
                    f"forecast horizon too short for B-Opt item {i}: "
                    f"need {sc + ev[-1]}h, have {mt}h"
                )
            ih_ok = not bool((iq > 0).any()) or bool(
                np.all(ih[iq > 0] == sl if lead == 0 else ih[iq > 0] <= lead)
            )
            no_ov = (
                not any(0 < d < lead + sl and d + sl > lead for d in od)
                and not any(lead < a < lead + sl for a in fc.values())
                and ih_ok
            )
            an_mode = self.correlation_mode in ("shared_rollout", "independent_daily")
            if self.use_analytic_when_exact and float(self.ar1_rho) == 0.0 and no_ov and an_mode:
                ml = max(0.0, float(ci[sc + lead + sl] - ci[sc + lead]))
                ia = int((iq[ih == sl] if lead == 0 else iq[ih > lead]).sum()) + sum(
                    q for q, d in zip(oq, od, strict=True) if d == lead
                )
                hi_c = int(math.ceil((ml + 4.0 * math.sqrt(max(ml + phi * ml**2, 1.0))) / cp)) * cp
                cands = np.arange(0, max(qb1 + 2 * cp, hi_c) + cp, cp, dtype=np.int64)
                dmus: list[float] | None = None
                if self.correlation_mode == "independent_daily":
                    dmus, ch = [], lead
                    while ch < lead + sl:
                        nh = min(lead + sl, ch + (24 - ((hod + ch) % 24)))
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
                hi_f = int(math.ceil(max(qb1 + 2.0 * cp, max(qb1, mu) + 4.0 * std) / cp)) * cp
                full = np.arange(0, hi_f + cp, cp, dtype=np.int64)
                if not self.max_candidates or full.size <= self.max_candidates:
                    cands = full
                else:
                    idx = np.linspace(0, full.size - 1, num=self.max_candidates, dtype=np.int64)
                    cands = np.unique(np.append(full[idx], [0, qb1, int(full[-1])]))
                ct: dict[int, int] = {}
                for rh in fc:
                    fh = (hod + rh) % 24
                    ph = int(self.protection[i, fh])
                    if sc + rh + ph <= mt:
                        mu_r = max(0.0, float(ci[sc + rh + ph] - ci[sc + rh]))
                        ct[rh] = int(math.ceil(float(self.continuation_factors[i, fh // 4]) * mu_r))
                if len(ct) != len(fc):
                    raise ValueError(f"forecast horizon too short for continuation item {i}")
                d_ids = [(hod + ev[iv]) // 24 for iv in range(len(ev) - 1)]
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
                dp = np.zeros((self.n_samples, len(ev) - 1), np.int64)
                su, frng = int(self.seed) & ((1 << 64) - 1), None
                sv = ((int(self._elapsed) & 0x3FFF) * 1024) + (
                    np.arange(0, self.n_samples, dtype=np.int64) & 0x3FF
                )
                for iv in range(len(ev) - 1):
                    if (mi := max(0.0, float(ci[sc + ev[iv + 1]] - ci[sc + ev[iv]]))) > 0:
                        rates = np.maximum(mi * dm[:, d_ids[iv]], 0.0)
                        if (
                            float(rates.max()) <= min(40.0, _PMAX)
                            and iv < 128
                            and self.n_samples <= 1024
                        ):
                            u = uniforms(su, Purpose.DEMAND, i & 0xFFFFF, sv, 128 + iv)
                            dp[:, iv] = poisson_inverse(u, rates)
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
            keep = bm.size and float(costs[int(bm[0])]) <= float(costs.min()) + 1e-12
            chosen[i] = qb1 if keep else int(cands[int(np.argmin(costs))])
        self.last_decision_meta = {
            "raw_order": chosen.copy(),
            "used_fallback": fb.copy(),
            "forecast_mu": np.where(dec, mu_p, 0.0).astype(float),
            "forecast_q": np.where(dec, fac * mu_p, 0.0).astype(float),
            "expected_outdating": np.where(dec, outd, 0.0).astype(float),
        }
        return chosen
