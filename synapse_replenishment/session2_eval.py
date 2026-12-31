"""Cell evaluation & drain-out helpers for lean Session 2 runner."""

from __future__ import annotations

import dataclasses
import importlib.util
import math
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import Weights
from synapse_replenishment.b_opt import (
    CorrelationMode,
    ForecastStochasticOptPolicy,
    OverdispersionModel,
    _cum_hourly,
    fit_overdispersion,
)
from synapse_replenishment.env import (
    DecisionRecord,
    V2Config,
    V2Observation,
    V2Policy,
    initial_stock_from_means,
    run_common_tail_drain,
    run_tape,
)
from synapse_replenishment.eval_stats import assert_same_orders, per_store_rows_for_arm
from synapse_replenishment.manifest import StoreAssumptions
from synapse_replenishment.metrics import StoreMetrics, evaluate_outcome
from synapse_replenishment.policies import (
    DEFAULT_FACTOR_GRID,
    HOURS_PER_DAY,
    BSPLowEWPolicy,
    CappedBaseStockPolicy,
    DualBalancingPolicy,
    EmpiricalNewsvendorPolicy,
    WasteAwareForecastPolicy,
    WasteAwareStaticPolicy,
    _per_item_cost_per_day,
    tune_factors_on_validation,
)
from synapse_replenishment.tape import ScenarioTape, build_store_tape

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_replenishment.censoring import RecoveredDemand
    from synapse_replenishment.forecast import SeasonalMeanBaseline
    from synapse_replenishment.manifest import CohortData

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
_CBS_CAP_GRID: tuple[float, ...] = (1.15, 1.25, 1.40, 1.60)
_TAU_GRID: tuple[float, ...] = (
    0.10, 0.15, 0.20, 0.25, 0.30, 0.38, 0.45, 0.50, 0.55,
    0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90, 0.95,
)


def _slice_obs(obs: V2Observation, idx: I64) -> V2Observation:
    cov = None if obs.covariates is None else {k: v[idx] for k, v in obs.covariates.items()}
    return V2Observation(
        hour_of_day=obs.hour_of_day, day_of_week=obs.day_of_week, deciding=obs.deciding[idx],
        sales=obs.sales[:, idx], receipts=obs.receipts[:, idx], on_hand=obs.on_hand[idx],
        hours_to_expiry=obs.hours_to_expiry[idx], open_qty=obs.open_qty[idx],
        open_age_hours=obs.open_age_hours[idx], landed_lead_hours=obs.landed_lead_hours[idx],
        case_pack=obs.case_pack[idx], data_quality_ok=obs.data_quality_ok[idx], covariates=cov,
    )


class _ByDecisionAdapter:
    """Adapts hourly_forecast-only OR policies (optionally tiered) to causal hourly_by_decision."""

    def __init__(
        self, inner: Any, cbd: dict[int, F64], tiers: tuple[tuple[I64, Any], ...] | None = None
    ) -> None:
        self.inner, self._cbd, self._tiers, self._elapsed = inner, cbd, tiers, 0
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        self._elapsed, self.last_decision_meta = 0, None
        if self._tiers is None:
            self.inner.start(n_items)
        else:
            for idx, pol in self._tiers:
                pol.start(int(idx.size))

    def decide(self, obs: V2Observation) -> I64:
        dt = int(obs.sales.shape[0])
        self._elapsed += dt
        cum = self._cbd[self._elapsed]
        if self._tiers is None:
            self.inner._cum, self.inner._elapsed_hours = cum, -dt
            out: I64 = self.inner.decide(obs)
            self.last_decision_meta = self.inner.last_decision_meta
            return out
        n_it = int(obs.deciding.shape[0])
        out = np.zeros(n_it, dtype=np.int64)
        meta: dict[str, npt.NDArray[Any]] = {}
        for idx, pol in self._tiers:
            pol._cum, pol._elapsed_hours = cum[:, idx], -dt
            out[idx] = pol.decide(_slice_obs(obs, idx))
            if pol.last_decision_meta:
                for mk, mv in pol.last_decision_meta.items():
                    meta.setdefault(mk, np.zeros(n_it, dtype=mv.dtype))[idx] = mv
        self.last_decision_meta = meta or None
        return out


def _tune_cbs_tiered(
    va_t: ScenarioTape, va_cbd: dict[int, F64], sups: Any, iv: I64,
    dum: F64, init: I64, w: Weights, wu_v: int,
) -> tuple[F64, F64]:
    n_it = int(va_t.demand.shape[1])
    md = (int(va_t.demand.shape[0]) - wu_v * HOURS_PER_DAY) / HOURS_PER_DAY
    cfg = V2Config(enforce_case_pack=True, record_decisions=False)
    pr, sl = np.asarray(va_t.prices, float), va_t.shelf_life_hours
    pairs = [(float(f), float(c)) for c in _CBS_CAP_GRID for f in DEFAULT_FACTOR_GRID]
    costs = np.empty((len(pairs), n_it), dtype=np.float64)
    for gi, (f, c) in enumerate(pairs):
        pol = _ByDecisionAdapter(
            CappedBaseStockPolicy(sups, iv, hourly_forecast=dum, base_stock_factor=f, cap_factor=c),
            va_cbd,
        )
        out = run_tape(
            va_t, pol, measured_start_hour=wu_v * HOURS_PER_DAY, initial_on_hand=init, config=cfg
        )
        costs[gi] = _per_item_cost_per_day(pr, out.lost, out.wasted, out.holding2, md, w)
    bf, bc = np.empty(n_it, dtype=np.float64), np.empty(n_it, dtype=np.float64)
    for tv in np.unique(sl):
        idx = np.nonzero(sl == tv)[0]
        gi = min(range(len(pairs)), key=lambda k: math.fsum(float(costs[k, i]) for i in idx))
        bf[idx], bc[idx] = pairs[gi]
    return bf, bc


def _precomp_cbd(hbd: Mapping[int, F64]) -> dict[int, F64]:
    return {int(k): _cum_hourly(np.asarray(v, float)) for k, v in hbd.items()}


class _NullResidualAdapter:
    """Zero-torch C-Null wrapper mirroring B1 bit-for-bit with zero override diagnostics."""

    def __init__(self, base: V2Policy) -> None:
        self._base = base

    def start(self, n_items: int) -> None:
        self._base.start(n_items)

    def decide(self, obs: Any) -> I64:
        return self._base.decide(obs)

    @property
    def last_decision_meta(self) -> Any:
        return getattr(self._base, "last_decision_meta", None)

    def diagnostics(self) -> dict[str, float]:
        return {
            "override_rate": 0.0, "pack_rounded_rate": 0.0,
            "alpha_bound_rate": 0.0, "alpha_mean": 1.0,
        }


def _load_c_residual() -> Any:
    name = "synapse_replenishment_archived_c_residual"
    if name in sys.modules:
        return sys.modules[name]
    path = Path(__file__).resolve().parents[1] / "archive/replenishment_benchmarks/c_residual.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _drain_tape(tape: ScenarioTape, tail_168: F64, drain_h: int) -> ScenarioTape:
    d_days = max(1, math.ceil(drain_h / HOURS_PER_DAY))
    ext_h, n_it, sh = d_days * HOURS_PER_DAY, tape.demand.shape[1], int(tape.demand.shape[0])
    idx = (tape.day_of_week_start * HOURS_PER_DAY + sh + np.arange(ext_h)) % 168
    t_dem = np.rint(np.maximum(tail_168[idx, :], 0.0)).astype(np.int64)
    t_dow = ((tape.day_of_week_start + sh // HOURS_PER_DAY) + np.arange(d_days)) % 7
    tb = np.zeros((ext_h, n_it), dtype=bool)
    sf = np.concatenate([tape.stockout_flags, tb], 0) if tape.stockout_flags is not None else None
    cm = np.concatenate([tape.censored_mask, tb], 0) if tape.censored_mask is not None else None
    return dataclasses.replace(
        tape, name=f"{tape.name}_drain", demand=np.concatenate([tape.demand, t_dem], 0),
        data_quality_ok=np.concatenate([tape.data_quality_ok, np.ones((ext_h, n_it), bool)], 0),
        known_dow=np.concatenate([tape.known_dow, t_dow.astype(np.int64)], 0),
        known_holiday=None, known_discount=None, known_activity=None,
        stockout_flags=sf, censored_mask=cm, covariate_mode="history_only",
    )


def _eval_drain(
    ev_t: ScenarioTape, dr_t: ScenarioTape, pfn: Callable[[], V2Policy],
    tfn: Callable[[], V2Policy], start_h: int, mdays: float, init: I64,
    cfg: V2Config, w: Weights,
) -> dict[int, float]:
    dh = max(s.lead_time_hours for s in ev_t.suppliers) + int(ev_t.shelf_life_hours.max())
    out = run_common_tail_drain(
        dr_t, pfn(), tfn(), measured_start_hour=start_h, initial_on_hand=init,
        decision_end_hour=int(ev_t.demand.shape[0]), drain_hours=dh,
        config=dataclasses.replace(cfg, record_decisions=False),
    )
    if not out.conserved:
        raise RuntimeError(f"Conservation failure in drain-out for {ev_t.name}")
    p = np.asarray(dr_t.prices, float)
    wt = w.lost_sale * out.lost + w.waste * out.wasted + w.holding_per_h2 * out.holding2
    pi = p * wt / mdays
    stores = sorted({int(s) for s in dr_t.store_ids})
    return {
        sid: math.fsum(float(pi[int(i)]) for i in np.nonzero(dr_t.store_ids == sid)[0])
        for sid in stores
    }


def _build_base_arm_factories(
    *,
    eval_tape: ScenarioTape,
    baseline: SeasonalMeanBaseline,
    k_a: F64,
    k_b1: F64,
    k_oracle: F64,
    eval_by_dec: dict[int, F64],
    or_eval_hourly: F64 | None = None,
    oracle_eval_h: F64,
    q_ratios: dict[str, F64],
    overdisp: OverdispersionModel,
    emp_resids: F64,
    emp_x_max: F64,
    weights: Weights,
    bopt_samples: int,
    bopt_corr_mode: CorrelationMode,
    bopt_use_analytic: bool,
    seed: int,
    k_bsp: F64 | None = None,
    cbs_factor: float = 1.15,
    cbs_cap: float = 1.25,
    emp_weights: Weights | None = None,
    dual_weights: Weights | None = None,
    cbs_factors: F64 | None = None,
    cbs_caps: F64 | None = None,
    emp_taus: F64 | None = None,
    dual_taus: F64 | None = None,
) -> list[tuple[str, Callable[[], V2Policy]]]:
    """Build all base arms with B1-aligned causal forecasts for all 4 OR baselines."""
    _ = or_eval_hourly
    phi_g, sups, isup = float(overdisp.global_phi), eval_tape.suppliers, eval_tape.item_supplier
    sl, m168 = eval_tape.shelf_life_hours, baseline.mean_table_168
    dow0, pr = eval_tape.day_of_week_start, eval_tape.prices
    n_it, ev_cbd = int(eval_tape.demand.shape[1]), _precomp_cbd(eval_by_dec)
    dum = np.zeros((1, n_it), dtype=np.float64)
    bsp_f = 1.0 if k_bsp is None else k_bsp
    ew = weights if emp_weights is None else emp_weights
    dw = weights if dual_weights is None else dual_weights

    def _c_null() -> V2Policy:
        return _NullResidualAdapter(WasteAwareForecastPolicy(
            sups, isup, hourly_by_decision=eval_by_dec, factors=k_b1,
        ))

    def _wt(
        keys: Sequence[tuple[float, ...]], mk: Callable[[I64, tuple[float, ...]], Any]
    ) -> V2Policy:
        grp: dict[tuple[float, ...], list[int]] = {}
        for i, k in enumerate(keys):
            grp.setdefault(k, []).append(i)
        if len(grp) == 1:
            return _ByDecisionAdapter(mk(np.arange(n_it, dtype=np.int64), next(iter(grp))), ev_cbd)
        tiers = tuple(
            (np.asarray(ii, dtype=np.int64), mk(np.asarray(ii, dtype=np.int64), k))
            for k, ii in grp.items()
        )
        return _ByDecisionAdapter(tiers[0][1], ev_cbd, tiers=tiers)

    cbs_k = (
        [(float(cbs_factors[i]), float(cbs_caps[i])) for i in range(n_it)]
        if (cbs_factors is not None and cbs_caps is not None) else [(cbs_factor, cbs_cap)] * n_it
    )
    emp_k = (
        [(float(emp_taus[i]),) for i in range(n_it)]
        if emp_taus is not None else [(ew.margin,)] * n_it
    )
    dw_k = (
        [(float(dual_taus[i]),) for i in range(n_it)]
        if dual_taus is not None else [(dw.margin,)] * n_it
    )
    return [
        ("A", lambda: WasteAwareStaticPolicy(sups, isup, m168, k_a, waste_aware=True)),
        ("B1", lambda: WasteAwareForecastPolicy(
            sups, isup, hourly_by_decision=eval_by_dec, factors=k_b1)),
        ("BSP-low-EW", lambda: _ByDecisionAdapter(BSPLowEWPolicy(
            sups, isup, hourly_forecast=dum, factors=bsp_f, overdispersion=phi_g), ev_cbd)),
        ("CBS", lambda: _wt(cbs_k, lambda idx, k: CappedBaseStockPolicy(
            sups, isup[idx], hourly_forecast=dum[:, idx],
            base_stock_factor=k[0], cap_factor=k[1]))),
        ("Emp-NV", lambda: _wt(emp_k, lambda idx, k: EmpiricalNewsvendorPolicy(
            sups, isup[idx], hourly_forecast=dum[:, idx], residual_multipliers=emp_resids,
            x_max=emp_x_max[idx],
            weights=(Weights(margin=k[0], beyond=0.0, carrying=weights.carrying)
                     if emp_taus is not None else ew),
            overdispersion=phi_g))),
        ("DualBal", lambda: _wt(dw_k, lambda idx, k: DualBalancingPolicy(
            sups, isup[idx], hourly_forecast=dum[:, idx],
            weights=(Weights(margin=k[0], beyond=0.0, carrying=weights.carrying)
                     if dual_taus is not None else dw),
            overdispersion=phi_g))),
        ("C-Null", _c_null),
        ("B-Opt", lambda: ForecastStochasticOptPolicy(
            sups, isup, sl, overdispersion=overdisp, hourly_by_decision=eval_by_dec,
            prices=pr, weights=weights, continuation_factors=k_b1, n_samples=bopt_samples,
            max_candidates=0, seed=seed, correlation_mode=bopt_corr_mode,
            use_analytic_when_exact=bopt_use_analytic)),
        ("O-Oracle", lambda: WasteAwareForecastPolicy(
            sups, isup, hourly_forecast=oracle_eval_h, factors=k_oracle,
            tail_mean_168=m168, day_of_week_start=dow0)),
    ]


def _run_cell(
    key: str,
    mode: str,
    pack: int,
    c_raw: CohortData,
    rec: RecoveredDemand,
    base: SeasonalMeanBaseline,
    b2_h: F64,
    va_d: dict[int, F64],
    ev_d: dict[int, F64],
    or_v: F64,
    or_e: F64,
    q_rat: dict[str, F64],
    v_obs: F64,
    v_pred: F64,
    v_msk: npt.NDArray[np.bool_],
    emp_r: F64,
    cc: dict[str, Any],
) -> tuple[
    dict[str, StoreMetrics],
    dict[str, tuple[DecisionRecord, ...]],
    dict[str, Any],
    dict[str, dict[int, float]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
    dict[str, float],
    StoreAssumptions,
    ScenarioTape,
]:
    sups, w, seed = cc["sups"], cc["w"], int(cc["seed"])
    wu_v, wu_e = int(cc["wu_v"]), int(cc["wu_e"])
    max_lt, max_sl = int(cc["max_lt"]), int(cc["max_sl"])
    do_drain, ckpt = bool(cc["do_drain"]), cc["ckpt"]
    cov_mode = str(cc.get("covariate_mode", "history_only"))
    tape_cov = "promo_known_hypothetical" if cov_mode == "weather_lag1_ablation" else cov_mode
    sp = c_raw.splits
    ev_md = sp.total_days - sp.eval_start - wu_e
    asmp = StoreAssumptions(
        suppliers=sups, shelf_life_hours_grid=cc["shelf_grid"], price=float(cc["price"]),
        margin=w.margin, beyond=w.beyond, carrying=w.carrying, case_pack=pack,
    )
    tkw: dict[str, Any] = {"covariate_mode": tape_cov, "seed": seed}
    va_t = build_store_tape(
        c_raw, rec, asmp, start_day=sp.val_start, end_day=sp.eval_start, name=f"va_{key}", **tkw
    )
    ev_t = build_store_tape(
        c_raw, rec, asmp, start_day=sp.eval_start, end_day=sp.total_days, name=f"ev_{key}", **tkw
    )
    init = initial_stock_from_means(sups, ev_t.item_supplier, base.mean_table_168)
    ev_cfg = V2Config(enforce_case_pack=(pack > 1), record_decisions=True)
    m168 = base.mean_table_168
    vkw: dict[str, Any] = {
        "measured_start_hour": wu_v * 24, "initial_on_hand": init,
        "grid": DEFAULT_FACTOR_GRID, "tier_by": va_t.shelf_life_hours, "weights": w,
    }
    iv = va_t.item_supplier
    k_a = tune_factors_on_validation(
        va_t, lambda f: WasteAwareStaticPolicy(sups, iv, m168, f, waste_aware=True), **vkw
    )
    k_b1 = tune_factors_on_validation(
        va_t,
        lambda f: WasteAwareForecastPolicy(sups, iv, hourly_by_decision=va_d, factors=f), **vkw
    )
    k_or = tune_factors_on_validation(
        va_t,
        lambda f: WasteAwareForecastPolicy(
            sups, va_t.item_supplier, hourly_forecast=or_v, factors=f,
            tail_mean_168=m168, day_of_week_start=va_t.day_of_week_start,
        ),
        **vkw,
    )
    _ = b2_h
    od = fit_overdispersion(
        v_obs, v_pred, val_mask=(v_msk if int(v_msk.sum()) >= 30 else None),
        shelf_life_hours=ev_t.shelf_life_hours,
    )
    phi_g, va_cbd = float(od.global_phi), _precomp_cbd(va_d)
    dum = np.zeros((1, int(va_t.demand.shape[1])), dtype=np.float64)
    emp_x = np.maximum(
        np.ceil(base.daily_rate * (ev_t.shelf_life_hours / 24.0 + max_lt / 24.0) * 4.0),
        ev_t.case_pack.astype(float),
    )
    vkw_t: dict[str, Any] = {**vkw, "grid": _TAU_GRID}

    def _wt(t: float) -> Weights:
        return Weights(margin=float(t), beyond=0.0, carrying=w.carrying)

    def _tv(fn: Callable[[F64], Any], kw: dict[str, Any]) -> F64:
        return tune_factors_on_validation(va_t, lambda f: _ByDecisionAdapter(fn(f), va_cbd), **kw)

    k_bsp = _tv(
        lambda f: BSPLowEWPolicy(sups, iv, hourly_forecast=dum, factors=f, overdispersion=phi_g),
        vkw,
    )
    cbs_f, cbs_c = _tune_cbs_tiered(va_t, va_cbd, sups, iv, dum, init, w, wu_v)
    emp_t = _tv(lambda f: EmpiricalNewsvendorPolicy(
        sups, iv, hourly_forecast=dum, residual_multipliers=emp_r, x_max=emp_x,
        weights=_wt(float(f[0])), overdispersion=phi_g,
    ), vkw_t)
    dw_t = _tv(lambda f: DualBalancingPolicy(
        sups, iv, hourly_forecast=dum, weights=_wt(float(f[0])), overdispersion=phi_g
    ), vkw_t)
    dr_t = _drain_tape(ev_t, m168, max_lt + max_sl) if do_drain else None
    arms = _build_base_arm_factories(
        eval_tape=ev_t, baseline=base, k_a=k_a, k_b1=k_b1, k_oracle=k_or,
        eval_by_dec=ev_d, or_eval_hourly=None, oracle_eval_h=or_e, q_ratios=q_rat,
        overdisp=od, emp_resids=emp_r, emp_x_max=emp_x, weights=w,
        bopt_samples=int(cc["bopt_m"]), bopt_corr_mode=cc["bopt_corr"],
        bopt_use_analytic=bool(cc["use_an"]), seed=seed,
        k_bsp=k_bsp, cbs_factor=float(cbs_f[0]), cbs_cap=float(cbs_c[0]),
        emp_weights=_wt(float(emp_t[0])), dual_weights=_wt(float(dw_t[0])),
        cbs_factors=cbs_f, cbs_caps=cbs_c, emp_taus=emp_t, dual_taus=dw_t,
    )
    s_arms: list[str] = []
    if ckpt is not None:
        s_arms.append("C-Residual")
        arms.append(("C-Residual", lambda: _load_c_residual().make_residual_policy_from_checkpoint(
            ckpt, suppliers=sups, item_supplier=ev_t.item_supplier,
            shelf_life_hours=ev_t.shelf_life_hours, factors=k_b1,
            hourly_by_decision=ev_d, quantile_ratios=q_rat,
        )))

    def _dtail() -> V2Policy:
        return WasteAwareStaticPolicy(sups, ev_t.item_supplier, m168, k_a, waste_aware=True)

    ma, da, co, cd, diags, st_rows, ep_rows, bopt_st = {}, {}, {}, {}, {}, [], [], {}
    for a_id, pfn in arms:
        pol, ta = pfn(), time.perf_counter()
        out = run_tape(
            ev_t, pol, measured_start_hour=wu_e * 24, initial_on_hand=init, config=ev_cfg
        )
        if not out.conserved:
            raise RuntimeError(f"Conservation failure arm={a_id} cell={key}")
        met = evaluate_outcome(
            ev_t, out, arm=a_id, measured_days=ev_md, weights=w, expected_daily_rate=base.daily_rate
        )
        ams = (time.perf_counter() - ta) * 1000.0
        dr = (
            _eval_drain(ev_t, dr_t, pfn, _dtail, wu_e * 24, float(ev_md), init, ev_cfg, w)
            if dr_t is not None else None
        )
        if dr is not None:
            cd[a_id] = dr
        if isinstance(pol, ForecastStochasticOptPolicy):
            bopt_st[f"{key}:{a_id}"] = {
                "analytic_evals": pol.analytic_evals, "crn_evals": pol.crn_evals,
            }
        pa: Any = pol
        is_res = type(pol).__name__ in {"DeepStockResidualPolicy", "_NullResidualAdapter"}
        di: dict[str, Any] = pa.diagnostics() if is_res else {}
        if di:
            diags[a_id] = di
        ma[a_id], da[a_id], co[a_id] = met, out.decisions, (ev_t, out, float(ev_md))
        st_rows.extend(per_store_rows_for_arm(
            ev_t, out, cell=key, seed=seed, arm=a_id, measured_days=float(ev_md),
            weights=w, drain_by_store=dr, arm_latency_ms=ams,
        ))
        diag_cols = {
            k: (f"{float(di[k]):.6f}" if di else "")
            for k in ("override_rate", "pack_rounded_rate", "alpha_bound_rate", "alpha_mean")
        }
        ep_rows.append({
            "mode": mode, "case_pack": pack, "arm": a_id,
            "total_cost_per_day": f"{met.total_cost_per_day:.6f}",
            "terminal_adj_cost_zero_salvage": f"{met.terminal_adj_cost_zero_salvage:.6f}",
            "waste_units": met.waste_units, "waste_share": f"{met.waste_share:.6f}",
            "lost_units": met.lost_units, "fill_rate": f"{met.fill_rate:.6f}",
            "osa_rate": f"{met.osa_rate:.6f}", "fallback_count": met.fallback_count,
            "constraint_violations": met.constraint_violations, **diag_cols,
        })
    assert_same_orders(da["B1"], da["C-Null"], f"{key}:C-Null==B1")
    od_m = {"global_phi": float(od.global_phi), "daily_ar1_rho": float(od.daily_ar1_rho)}
    info = {"s_arms": s_arms, "diags": diags, "bopt_st": bopt_st}
    return ma, da, co, cd, st_rows, ep_rows, info, od_m, asmp, ev_t
