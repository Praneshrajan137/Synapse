"""Generic global stockout-aware GBDT baseline, VN2 arm runner, and Kill Gate evaluator."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.proof.analysis import bootstrap as _bca_bootstrap
from synapse_kernel.proof.analysis import endpoint as _bca_endpoint
from synapse_kernel.proof.analysis import holm as _holm_step_down
from synapse_kernel.release.objective import Weights
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Observation
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.policies import (
    HOURS_PER_WEEK,
    BSPLowEWPolicy,
    CappedBaseStockPolicy,
    DualBalancingPolicy,
    EmpiricalNewsvendorPolicy,
    WasteAwareForecastPolicy,
    WasteAwareStaticPolicy,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from synapse_replenishment.datasets.vn2 import VN2Dataset

    OrderFn = Callable[[int, npt.NDArray[np.int64], npt.NDArray[np.int64]], npt.NDArray[np.int64]]

F64 = npt.NDArray[np.float64]
I64 = npt.NDArray[np.int64]
BoolArr = npt.NDArray[np.bool_]
DEFAULT_TAUS: Final[tuple[float, ...]] = (0.38, 0.50, 0.65)
_DAY_H: Final[int] = 24
_FACTOR_GRID: Final[tuple[float, ...]] = (0.75, 1.0, 1.25, 1.5, 1.75)


def _load_bopt_cls() -> type[Any]:
    try:
        from synapse_replenishment.b_opt import (  # type: ignore[import-not-found]
            ForecastStochasticOptPolicy as Cls,
        )
    except ImportError:
        from synapse_replenishment.learned_policy import ForecastStochasticOptPolicy as Cls
    return Cls  # type: ignore[no-any-return]


def _causal_imputed_sales(sales: F64, oos: BoolArr) -> F64:
    out = np.zeros_like(sales, dtype=np.float64)
    for i in range(sales.shape[0]):
        ema, seen = 0.0, False
        for t in range(sales.shape[1]):
            if not bool(oos[i, t]):
                v = float(sales[i, t])
                ema, seen, out[i, t] = (v if not seen else 0.7 * ema + 0.3 * v), True, v
            else:
                out[i, t] = max(float(sales[i, t]), ema if seen else 0.0)
    return out
def _feat(h: F64, oos: BoolArr, i: int, t: int, sku_c: int, st_c: int) -> list[float]:
    def lag(k: int) -> float:
        return float(h[i, t - k]) if t >= k else float(h[i, 0])
    s4, s12, o4 = h[i, max(0, t - 4) : t], h[i, max(0, t - 12) : t], oos[i, max(0, t - 4) : t]
    m4, ang = (float(s4.mean()) if s4.size else 0.0), 2.0 * math.pi * (t % 52) / 52.0
    return [lag(1), lag(2), lag(4), lag(8), m4, float(s4.std()) if s4.size > 1 else 0.0,
            float(s12.mean()) if s12.size else m4, float(o4.mean()) if o4.size else 0.0,
            math.sin(ang), math.cos(ang), float(sku_c), float(st_c)]
class GlobalStockoutGBDTPolicy:
    """Generic global stockout-aware cross-SKU GBDT target-stock policy (LightGBM / CatBoost)."""

    def __init__(
        self, tau: float, *, backend: str = "lightgbm", seed: int = 20261231,
        min_train_rows: int = 24, n_estimators: int = 60, learning_rate: float = 0.08,
    ) -> None:
        if not (0.0 < tau < 1.0) or backend not in ("lightgbm", "catboost"):
            raise ValueError(f"invalid tau={tau} or backend={backend!r}")
        self.tau, self.backend, self.seed = float(tau), backend, int(seed)
        self.min_train_rows, self.n_estimators = int(min_train_rows), int(n_estimators)
        self.learning_rate, self.active_backend = float(learning_rate), "unfitted"
        self._q_model: Any = None
        self._m_model: Any = None
        self._sku_map: dict[str, int] = {}
        self._store_map: dict[str, int] = {}
    def fit(self, dataset: VN2Dataset, *, train_end: int) -> GlobalStockoutGBDTPolicy:
        hor = dataset.lead_time_weeks + 1
        hist = _causal_imputed_sales(
            dataset.sales[:, :train_end], dataset.stockout_flag[:, :train_end]
        )
        oos = dataset.stockout_flag[:, :train_end]
        self._sku_map = {k: j for j, k in enumerate(sorted(set(dataset.sku_id)))}
        self._store_map = {k: j for j, k in enumerate(sorted(set(dataset.store_id)))}
        rows, targets = [], []
        for t in range(4, train_end - hor + 1):
            for i in range(dataset.n_series):
                if not bool(np.all(oos[i, t : t + hor])):
                    sk, st = self._sku_map[dataset.sku_id[i]], self._store_map[dataset.store_id[i]]
                    rows.append(_feat(hist, oos, i, t, sk, st))
                    targets.append(float(hist[i, t : t + hor].sum()))
        if len(rows) < self.min_train_rows:
            self.active_backend = "fallback_mean_quantile"
            return self
        x_mat, y_vec = np.asarray(rows, float), np.asarray(targets, float)
        if self.backend == "catboost":
            from catboost import CatBoostRegressor  # type: ignore[import-not-found]
            cb = {"iterations": self.n_estimators, "learning_rate": self.learning_rate,
                  "random_seed": self.seed, "verbose": False}
            q_loss = f"Quantile:alpha={self.tau:.4f}"
            self._q_model = CatBoostRegressor(loss_function=q_loss, **cb).fit(x_mat, y_vec)
            self._m_model = CatBoostRegressor(loss_function="RMSE", **cb).fit(x_mat, y_vec)
            self.active_backend = "catboost"
            return self
        try:
            import lightgbm as lgb
        except ImportError:
            self.active_backend = "fallback_mean_quantile"
            return self
        kw: dict[str, Any] = {
            "n_estimators": self.n_estimators, "learning_rate": self.learning_rate,
            "num_leaves": 15, "min_child_samples": max(5, min(20, len(rows) // 4)),
            "random_state": self.seed, "n_jobs": 1, "verbosity": -1, "deterministic": True,
        }
        self._q_model = lgb.LGBMRegressor(objective="quantile", alpha=self.tau, **kw).fit(x_mat, y_vec)  # noqa: E501
        self._m_model = lgb.LGBMRegressor(objective="regression", **kw).fit(x_mat, y_vec)
        self.active_backend = "lightgbm"
        return self
    def predict_target_stock(self, hist: F64, oos: BoolArr, dataset: VN2Dataset, t: int) -> F64:
        feats = np.asarray([
            _feat(hist, oos, i, t, self._sku_map.get(dataset.sku_id[i], -1),
                  self._store_map.get(dataset.store_id[i], -1))
            for i in range(dataset.n_series)
        ], dtype=np.float64)
        if self._q_model is None or self._m_model is None:
            means = np.maximum(0.0, feats[:, 4] * (dataset.lead_time_weeks + 1))
            z = float(np.quantile(np.random.default_rng(self.seed).standard_normal(256), self.tau))
            return np.asarray(np.maximum(0.0, means + z * np.sqrt(np.maximum(means, 1e-6))), float)
        qm, mm = getattr(self._q_model, "booster_", self._q_model), getattr(
            self._m_model, "booster_", self._m_model
        )
        blend = 0.75 * np.maximum(0.0, np.asarray(qm.predict(feats), float)) + 0.25 * np.maximum(
            0.0, np.asarray(mm.predict(feats), float)
        )
        return np.asarray(np.maximum(0.0, blend), dtype=np.float64)


def _weekly_obs(t: int, on_hand: I64, pipe: I64, lead_w: int, n_items: int) -> V2Observation:
    oq = np.zeros((n_items, OPEN_ORDER_SLOTS), dtype=np.int64)
    ld = np.zeros((n_items, OPEN_ORDER_SLOTS), dtype=np.int64)
    for lag in range(min(lead_w, OPEN_ORDER_SLOTS)):
        oq[:, lag], ld[:, lag] = pipe[:, lag], (lag + 1) * _DAY_H
    return V2Observation(
        hour_of_day=0, day_of_week=t % 7, deciding=np.ones(n_items, dtype=bool),
        sales=np.zeros((_DAY_H, n_items), dtype=np.int64),
        receipts=np.zeros((_DAY_H, n_items), dtype=np.int64), on_hand=on_hand[:, None],
        hours_to_expiry=np.full((n_items, 1), 1_000_000, dtype=np.int64),
        open_qty=oq, open_age_hours=np.zeros((n_items, OPEN_ORDER_SLOTS), dtype=np.int64),
        landed_lead_hours=ld, case_pack=np.ones(n_items, dtype=np.int64),
        data_quality_ok=np.ones(n_items, dtype=bool),
    )


def _replay(ds: VN2Dataset, order_fn: OrderFn, *, start: int, c_u: float, c_o: float) -> F64:
    lead = ds.lead_time_weeks
    init_c = start if bool(np.any(ds.on_hand[:, start] > 0.0)) else 0
    oh = np.rint(ds.on_hand[:, init_c]).astype(np.int64)
    pipe = np.rint(ds.in_transit).astype(np.int64).copy()
    costs, dem = np.zeros(ds.n_series), np.rint(np.maximum(0.0, ds.sales)).astype(np.int64)
    for t in range(start, ds.n_weeks):
        if lead > 0:
            oh = oh + pipe[:, 0]
            if lead > 1:
                pipe[:, :-1] = pipe[:, 1:]
            pipe[:, -1] = 0
        pipe[:, -1] += np.maximum(0, order_fn(t, oh, pipe))
        sold = np.minimum(oh, dem[:, t])
        oh = oh - sold
        costs += c_o * oh.astype(np.float64) + c_u * (dem[:, t] - sold).astype(np.float64)
    return costs


def kill_gate_verdict(
    costs_by_tau: Mapping[float, Mapping[str, float]], *,
    required_taus: Sequence[float] = DEFAULT_TAUS, min_gain: float = 0.02,
) -> dict[str, Any]:
    """Flag ``C-Residual: FREEZE`` unless it beats best non-residual arm by >= ``min_gain``."""
    per_tau: dict[str, dict[str, float]] = {}
    all_pass = True
    for tau in required_taus:
        if tau not in costs_by_tau or "C-Residual" not in costs_by_tau[tau]:
            return {"verdict": "C-Residual: FREEZE", "reason": f"absent at {tau:.2f}",
                    "per_tau": per_tau}
        row = costs_by_tau[tau]
        best = min(v for k, v in row.items() if k != "C-Residual")
        gain = (best - row["C-Residual"]) / max(best, 1e-12)
        per_tau[f"{tau:.2f}"] = {"best_baseline": best, "c_residual": row["C-Residual"],
                                 "gain": gain}
        all_pass = all_pass and (gain >= min_gain)
    return {"verdict": "C-Residual: ADVANCE" if all_pass else "C-Residual: FREEZE",
            "min_gain": min_gain, "per_tau": per_tau}
def _paired_ci_holm(
    base: F64, arm_costs: Mapping[str, F64], *, seed: int, resamples: int
) -> dict[str, tuple[float, float, bool]]:
    rng = np.random.Generator(np.random.PCG64(seed))
    boots, out = {}, {}
    for name, vec in arm_costs.items():
        if name == "A":
            continue
        diffs = base - vec
        if diffs.size >= 2 and float(np.std(diffs)) > 0.0:
            idx = rng.integers(0, diffs.size, size=(resamples, diffs.size), dtype=np.int64)
            b = _bca_bootstrap(diffs, idx)
            boots[name] = b
            out[name] = (float(_bca_endpoint(b, 0.025)), float(_bca_endpoint(b, 0.975)))
        else:
            out[name] = (float(diffs.mean()), float(diffs.mean()))
    rej: set[str] = set()
    if boots:
        clears = {n: (lambda g, b=b: float(_bca_endpoint(b, g)) > 0.0) for n, b in boots.items()}
        rej = set(_holm_step_down(clears, alpha=0.025)[0])
    return {n: (lo, hi, n in rej) for n, (lo, hi) in out.items()}


def _build_or_arms(
    tau: float, sup: tuple[SupplierSpec, ...], s_idx: I64, m168: F64, hf: F64,
    resid: F64, x_max: F64, lead_w: int, seed: int,
) -> dict[str, Any]:
    w, f_s = Weights(margin=tau, beyond=0.0, carrying=0.25), min(_FACTOR_GRID, key=lambda f: abs(f - (0.7 + tau)))  # noqa: E501
    n_s, shelf = int(s_idx.shape[0]), np.full(int(s_idx.shape[0]), (lead_w + 2) * _DAY_H, np.int64)
    return {
        "A": WasteAwareStaticPolicy(sup, s_idx, m168, np.full(n_s, f_s), waste_aware=False),
        "B1": WasteAwareForecastPolicy(sup, s_idx, hourly_forecast=hf, factors=f_s, waste_aware=False),  # noqa: E501
        "BSP-low-EW": BSPLowEWPolicy(sup, s_idx, hourly_forecast=hf, factors=f_s),
        "CBS": CappedBaseStockPolicy(sup, s_idx, hourly_forecast=hf, base_stock_factor=f_s),
        "Emp-NV": EmpiricalNewsvendorPolicy(sup, s_idx, hourly_forecast=hf, residual_multipliers=resid, x_max=x_max, weights=w),  # noqa: E501
        "DualBal": DualBalancingPolicy(sup, s_idx, hourly_forecast=hf, weights=w),
        "B-Opt(analytic)": _load_bopt_cls()(sup, s_idx, shelf, hourly_forecast=hf, weights=w, waste_aware=False, use_analytic=True, max_rollout_hours=(lead_w + 5) * _DAY_H, n_samples=16, seed=seed),  # noqa: E501
    }
def evaluate_vn2_arms(
    dataset: VN2Dataset, *, taus: Sequence[float] = DEFAULT_TAUS, eval_weeks: int = 12,
    seed: int = 20261231, resamples: int = 1000, gbdt_backend: str = "lightgbm",
    c_residual_fn: Callable[[float, VN2Dataset, int], OrderFn] | None = None,
) -> dict[str, Any]:
    """Compare OR baselines, ``B-Opt(analytic)``, ``Global-GBDT``, and optional ``C-Residual``."""
    start, n_s, lead = max(4, dataset.n_weeks - eval_weeks), dataset.n_series, dataset.lead_time_weeks  # noqa: E501
    sup = (SupplierSpec("vn2_weekly", delivery_hours=(0,), lead_time_hours=lead * _DAY_H),)
    s_idx = np.zeros(n_s, dtype=np.int64)
    causal = _causal_imputed_sales(dataset.sales, dataset.stockout_flag)
    tr_mu = np.maximum(0.05, causal[:, :start].mean(axis=1))
    m168 = np.broadcast_to(tr_mu[None, :] / _DAY_H, (HOURS_PER_WEEK, n_s)).copy()
    hf_len = (dataset.n_weeks - start + 2 * lead + 8) * _DAY_H
    hf = np.broadcast_to(tr_mu[None, :] / _DAY_H, (hf_len, n_s)).copy()
    resid = np.clip(causal[:, :start] / np.maximum(tr_mu[:, None], 1e-6), 0.0, 5.0).reshape(-1)
    x_max = np.maximum(1.0, (lead + 1) * tr_mu * 4.0)
    costs_by_tau: dict[float, dict[str, float]] = {}
    csv_rows: list[dict[str, Any]] = []
    md = [f"# VN2 Benchmark ({'SYNTHETIC' if dataset.is_synthetic else 'REAL'})", ""]
    for tau in taus:
        c_u, c_o = dataset.unit_lost_sale_cost, dataset.unit_lost_sale_cost * (1.0 - tau) / tau
        arm_costs: dict[str, F64] = {}
        for name, pol in _build_or_arms(tau, sup, s_idx, m168, hf, resid, x_max, lead, seed).items():  # noqa: E501
            pol.start(n_s)
            def _pf(t: int, oh: I64, pp: I64, p: Any = pol) -> I64:
                return np.asarray(p.decide(_weekly_obs(t, oh, pp, lead, n_s)), np.int64)
            arm_costs[name] = _replay(dataset, _pf, start=start, c_u=c_u, c_o=c_o)
        gbdt = GlobalStockoutGBDTPolicy(tau, backend=gbdt_backend, seed=seed)
        gbdt.fit(dataset, train_end=start)
        def _gf(t: int, oh: I64, pp: I64, g: GlobalStockoutGBDTPolicy = gbdt) -> I64:
            tgt = g.predict_target_stock(causal, dataset.stockout_flag, dataset, t)
            return np.asarray(np.maximum(0, np.ceil(tgt - (oh + pp.sum(axis=1)))), np.int64)
        arm_costs["Global-GBDT"] = _replay(dataset, _gf, start=start, c_u=c_u, c_o=c_o)
        if c_residual_fn is not None:
            cr = c_residual_fn(tau, dataset, start)
            arm_costs["C-Residual"] = _replay(dataset, cr, start=start, c_u=c_u, c_o=c_o)
        cis = _paired_ci_holm(arm_costs["A"], arm_costs, seed=seed, resamples=resamples)
        costs_by_tau[float(tau)] = {k: float(v.sum()) for k, v in arm_costs.items()}
        md += [f"## tau={tau:.2f} (c_o={c_o:.3f}, c_u={c_u:.2f}, gbdt={gbdt.active_backend})",
               "| Arm | Total Cost | BCa 95% CI (A-Arm) | Holm Sig |", "| --- | ---: | --- | --- |"]
        for name, vec in arm_costs.items():
            ci = "baseline" if name == "A" else f"[{cis[name][0]:.2f}, {cis[name][1]:.2f}]"
            sig = "n/a" if name == "A" else str(cis[name][2])
            md.append(f"| {name} | {float(vec.sum()):.2f} | {ci} | {sig} |")
            csv_rows += [{"tau": tau, "arm": name, "sku_id": dataset.sku_id[i],
                          "store_id": dataset.store_id[i], "cost": float(vec[i])} for i in range(n_s)]  # noqa: E501
        md.append("")
    gate = kill_gate_verdict(costs_by_tau, required_taus=tuple(float(t) for t in taus))
    md.append(f"**Kill Gate:** `{gate['verdict']}`")
    summary = {"is_synthetic": dataset.is_synthetic, "source_sha256": dataset.source_sha256,
               "costs_by_tau": costs_by_tau, "kill_gate": gate}
    return {"table_markdown": "\n".join(md) + "\n", "json_summary": summary,
            "csv_rows": csv_rows, "by_tau": costs_by_tau, "kill_gate": gate}
