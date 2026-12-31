"""Frozen C-Residual counterfactual snapshot/training loop (archived snapshot)."""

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
import torch

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_replenishment.b_opt import _cum_hourly as _cum_from_hourly
from synapse_replenishment.b_opt import _norm_factors as _normalize_factor_input
from synapse_replenishment.b_opt import _pad_hourly as _pad_hourly_with_tail
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Config, V2Observation, run_tape
from synapse_replenishment.policies import (
    HOURS_PER_DAY,
    HOURS_PER_WEEK,
    WasteAwareForecastPolicy,
    project_to_case_pack,
    protection_hours_table,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from synapse_replenishment.manifest import SupplierSpec
    from synapse_replenishment.tape import CovariateMode, ScenarioTape


def _load_cr() -> Any:
    name = "synapse_replenishment_archived_c_residual"
    if name in sys.modules:
        return sys.modules[name]
    p = Path(__file__).resolve().with_name("c_residual.py")
    spec = importlib.util.spec_from_file_location(name, p)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


_CR = _load_cr()
DEFAULT_ALPHA_GRID = _CR.DEFAULT_ALPHA_GRID
DeepStockResidualPolicy = _CR.DeepStockResidualPolicy
ResidualPolicyNet = _CR.ResidualPolicyNet
_feature_names_for_mode = _CR._feature_names_for_mode
_update_soldout_ema_state = _CR._update_soldout_ema_state
extract_decision_features = _CR.extract_decision_features

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
_NO_EXPIRY = 1 << 40
DEFAULT_REG_LAMBDAS: tuple[float, ...] = (0.0, 0.05, 0.2, 0.5, 1.0)
DEFAULT_TRAIN_SEEDS: tuple[int, ...] = (101, 202, 303)

@dataclasses.dataclass(frozen=True)
class CounterfactualDataset:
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
class _Snap:
    hour: int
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


class _SnapshotRecorder:
    def __init__(
        self,
        inner: WasteAwareForecastPolicy,
        suppliers: Sequence[SupplierSpec],
        item_sup: I64,
        shelf: I64,
        qr: Mapping[str, F64] | None,
        cov_mode: CovariateMode,
        fit_h: int,
        last_h: int,
    ) -> None:
        self.inner, self.shelf, self.qr, self.cov_mode, self.fit_h, self.last_h = (
            inner,
            np.asarray(shelf, np.int64),
            qr,
            cov_mode,
            fit_h,
            last_h,
        )
        self.leads = np.array([suppliers[int(s)].lead_time_hours for s in item_sup], np.int64)
        self._elapsed, self._has_prev = 0, False
        n = int(item_sup.shape[0])
        self._ema, self._poh = np.zeros(n), np.zeros(n, np.int64)
        self._pq: I64 | None = None
        self._ph: I64 | None = None
        self.snaps: list[_Snap] = []
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None

    def start(self, n_items: int) -> None:
        self.inner.start(n_items)
        self._elapsed, self._has_prev, self._pq, self._ph, self.snaps = 0, False, None, None, []
        self._ema, self._poh = np.zeros(n_items), np.zeros(n_items, np.int64)

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed += int(obs.sales.shape[0])
        self._ema, self._poh, self._pq, self._ph = _update_soldout_ema_state(
            obs,
            zero_ema=self._ema,
            prev_oh=self._poh,
            prev_qty=self._pq,
            prev_hte=self._ph,
            has_prev=self._has_prev,
        )
        self._has_prev = True
        orders = self.inner.decide(obs)
        meta = self.inner.last_decision_meta
        self.last_decision_meta = meta
        if (
            meta is not None
            and self.fit_h <= self._elapsed <= self.last_h
            and bool(obs.deciding.any())
        ):
            dec = np.asarray(obs.deciding, bool)
            cum, sc = self.inner._window_cum_and_start(obs)
            sc = min(max(sc, 0), int(cum.shape[0]) - 1)
            mu_d = np.maximum(cum[min(sc + 24, int(cum.shape[0]) - 1), :] - cum[sc, :], 0.0)
            feats = extract_decision_features(
                obs,
                deciding=dec,
                mu_window=np.asarray(meta["forecast_mu"], float),
                mu_daily_item=mu_d,
                expected_outdating=np.asarray(meta["expected_outdating"], float),
                shelf_life_hours=self.shelf,
                lead_time_hours=self.leads,
                recent_soldout_frac=self._ema,
                quantile_ratios=self.qr,
                covariate_mode=self.cov_mode,
            )
            ix = np.nonzero(dec)[0].astype(np.int64)
            self.snaps.append(
                _Snap(
                    self._elapsed,
                    ix,
                    feats[ix].copy(),
                    obs.on_hand[ix].copy(),
                    obs.hours_to_expiry[ix].copy(),
                    obs.open_qty[ix].copy(),
                    obs.open_age_hours[ix].copy(),
                    np.asarray(meta["forecast_mu"], float)[ix].copy(),
                    np.asarray(meta["expected_outdating"], float)[ix].copy(),
                    self.inner.factors[ix, obs.hour_of_day // 4].copy(),
                    obs.data_quality_ok[ix].copy(),
                    obs.case_pack[ix].copy(),
                )
            )
        return orders


def _rollout_alpha(
    alpha: float,
    fac: F64,
    mu: F64,
    pos: I64,
    outd: F64,
    dq: BoolArr,
    cp: I64,
    waste_aware: bool,
    pack_mode: str,
) -> I64:
    tgt = np.ceil(fac * mu if alpha == 1.0 else alpha * (fac * mu)).astype(np.int64)
    raw = np.maximum(0, np.ceil(tgt - pos + outd) if waste_aware else tgt - pos).astype(np.int64)
    return project_to_case_pack(np.where(dq, raw, 0).astype(np.int64), cp, mode=pack_mode)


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
    """Compute exact train-only counterfactual costs with zero spillover past ``train_end_hour``."""
    from synapse_replenishment.tape import ScenarioTape as _Tape

    if (hourly_forecast is None) == (hourly_by_decision is None):
        raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
    grid = tuple(float(a) for a in alpha_grid)
    max_lt = max(s.lead_time_hours for s in train_tape.suppliers)
    max_sl = int(np.asarray(train_tape.shelf_life_hours, np.int64).max())
    min_req = max_lt + max_sl + HOURS_PER_DAY
    eff_r = max(156, min_req) if rollout_hours is None else int(rollout_hours)
    if eff_r < 1 or (eff_r < min_req and not allow_truncated_rollout):
        raise ValueError(
            f"rollout_hours={eff_r} < {min_req}; pass allow_truncated_rollout=True for diagnostics"
        )
    tot_h = eff_r + ((max_lt + max_sl) if drain_tail else 0)
    full_h, n_items = train_tape.demand.shape
    end_h = full_h if train_end_hour is None else int(train_end_hour)
    if (
        not (0 <= fit_start_hour < end_h <= full_h)
        or end_h % 24 != 0
        or end_h - tot_h < fit_start_hour
    ):
        raise ValueError(f"invalid train rollout window [{fit_start_hour}, {end_h}) for {tot_h}h")
    cov_mode: CovariateMode = (
        train_tape.covariate_mode if covariate_mode is None else covariate_mode
    )
    dem_sl, dq_sl = train_tape.demand[:end_h].copy(), train_tape.data_quality_ok[:end_h].copy()
    shelf, item_sup, prices = (
        train_tape.shelf_life_hours,
        train_tape.item_supplier,
        train_tape.prices,
    )
    leads = np.array([s.lead_time_hours for s in train_tape.suppliers], np.int64)
    fac_mat, prot = (
        _normalize_factor_input(b1_factors, n_items),
        protection_hours_table(train_tape.suppliers, item_sup),
    )
    cutoffs = {j: set(s.cutoff_hours) for j, s in enumerate(train_tape.suppliers)}
    b1_pol = WasteAwareForecastPolicy(
        train_tape.suppliers,
        item_sup,
        hourly_forecast=(hourly_forecast[:end_h] if hourly_forecast is not None else None),
        hourly_by_decision=(
            {k: v for k, v in hourly_by_decision.items() if k < end_h}
            if hourly_by_decision is not None
            else None
        ),
        factors=fac_mat,
        waste_aware=waste_aware,
        pack_mode=pack_mode,
        tail_mean_168=tail_mean_168,
        day_of_week_start=train_tape.day_of_week_start,
    )
    rec = _SnapshotRecorder(
        b1_pol,
        train_tape.suppliers,
        item_sup,
        shelf,
        quantile_ratios,
        cov_mode,
        fit_start_hour,
        end_h - tot_h,
    )
    nd = end_h // 24
    strict_tape = _Tape(
        name=f"{train_tape.name}:strict",
        demand=dem_sl,
        shelf_life_hours=shelf,
        suppliers=train_tape.suppliers,
        item_supplier=item_sup,
        case_pack=train_tape.case_pack,
        item_names=train_tape.item_names,
        store_ids=train_tape.store_ids,
        prices=prices,
        arrival_override=train_tape.arrival_override,
        data_quality_ok=dq_sl,
        day_of_week_start=train_tape.day_of_week_start,
        known_dow=train_tape.known_dow[:nd],
        known_holiday=(
            train_tape.known_holiday[:nd] if train_tape.known_holiday is not None else None
        ),
        known_discount=(
            train_tape.known_discount[:nd] if train_tape.known_discount is not None else None
        ),
        known_activity=(
            train_tape.known_activity[:nd] if train_tape.known_activity is not None else None
        ),
        censoring_mode=train_tape.censoring_mode,
        covariate_mode=train_tape.covariate_mode,
    )
    run_tape(
        strict_tape,
        rec,
        measured_start_hour=fit_start_hour,
        initial_on_hand=initial_on_hand,
        config=V2Config(enforce_case_pack=enforce_case_pack, record_decisions=False),
    )
    if not rec.snaps:
        raise ValueError("no train decision cutoffs fit inside rollout window")
    cum_full = (
        _cum_from_hourly(
            _pad_hourly_with_tail(
                hourly_forecast[:end_h], tail_mean_168, train_tape.day_of_week_start, n_items
            )
        )
        if hourly_forecast is not None
        else None
    )
    cache: dict[int, F64] = {}
    n_slots = (
        max(len(s.delivery_hours) for s in train_tape.suppliers) * (math.ceil(max_sl / 24) + 1) + 4
    )
    n_a, all_f, all_c, all_h, all_i, max_err = len(grid), [], [], [], [], 0.0
    for sn in rec.snaps:
        t0, m = sn.hour, int(sn.item_indices.shape[0])
        nt = m * n_a
        rows, ti = np.arange(nt, dtype=np.int64), np.tile(sn.item_indices, n_a)
        ts, tsl, tcp, tpr = item_sup[ti], shelf[ti], np.tile(sn.case_pack, n_a), prices[ti]
        qty, exp = np.zeros((nt, n_slots), np.int64), np.full((nt, n_slots), _NO_EXPIRY, np.int64)
        head, bat, oh = np.zeros(nt, np.int64), np.zeros(nt, np.int64), np.zeros(nt, np.int64)
        for r in range(m):
            lm = sn.on_hand[r] > 0
            if (nl := int(lm.sum())) > 0:
                rr = r + np.arange(n_a) * m
                qty[rr, :nl], exp[rr, :nl], bat[rr], oh[rr] = (
                    sn.on_hand[r, lm][None, :],
                    (t0 + sn.hours_to_expiry[r, lm])[None, :],
                    nl,
                    int(sn.on_hand[r, lm].sum()),
                )
        active = int(bat.max()) if nt else 0
        arrivals, oq, od = (
            np.zeros((nt, tot_h), np.int64),
            np.zeros((nt, OPEN_ORDER_SLOTS), np.int64),
            np.full((nt, OPEN_ORDER_SLOTS), -1, np.int64),
        )
        for r in range(m):
            sr = int(item_sup[int(sn.item_indices[r])])
            for sl_i in range(OPEN_ORDER_SLOTS):
                if (qv := int(sn.open_qty[r, sl_i])) > 0:
                    ph = t0 - max(int(sn.open_age_hours[r, sl_i]), 0)
                    dh = max(
                        t0 + 1,
                        int(train_tape.arrival_override[(sr, ph)])
                        if (train_tape.arrival_override and (sr, ph) in train_tape.arrival_override)
                        else ph + train_tape.suppliers[sr].lead_time_hours,
                    )
                    rr = r + np.arange(n_a) * m
                    oq[rr, sl_i], od[rr, sl_i] = qv, dh
                    if 0 <= dh - t0 < tot_h:
                        arrivals[rr, dh - t0] += qv
        pos0 = sn.on_hand.sum(-1) + sn.open_qty.sum(-1)
        orders0 = np.concatenate(
            [
                _rollout_alpha(
                    a,
                    sn.b1_factor,
                    sn.mu_window,
                    pos0,
                    sn.outdating,
                    sn.data_quality_ok,
                    sn.case_pack,
                    waste_aware,
                    pack_mode,
                )
                for a in grid
            ]
        )
        ltot, wtot, h2tot, sc_sum = (
            np.zeros(nt, np.int64),
            np.zeros(nt, np.int64),
            np.zeros(nt, np.int64),
            np.zeros(nt, float),
        )
        for rh in range(tot_h):
            ah = t0 + rh
            wh = np.zeros(nt, np.int64)
            while active > 0:
                fi = np.nonzero((bat > 0) & (exp[rows, head] <= ah))[0]
                if fi.size == 0:
                    break
                fh = head[fi]
                wh[fi] += qty[fi, fh]
                oh[fi] -= qty[fi, fh]
                qty[fi, fh], exp[fi, fh], head[fi], bat[fi] = (
                    0,
                    _NO_EXPIRY,
                    (fh + 1) % n_slots,
                    bat[fi] - 1,
                )
                active = int(bat.max())
            wtot += wh
            if (in_i := np.nonzero(arrivals[:, rh])[0]).size:
                pb = (head[in_i] + bat[in_i]) % n_slots
                qty[in_i, pb], exp[in_i, pb], bat[in_i], oh[in_i] = (
                    arrivals[in_i, rh],
                    ah + tsl[in_i],
                    bat[in_i] + 1,
                    oh[in_i] + arrivals[in_i, rh],
                )
                active = int(bat.max())
                dm = od == ah
                oq, od = np.where(dm, 0, oq), np.where(dm, -1, od)
            placed = orders0 if rh == 0 else np.zeros(nt, np.int64)
            if rh > 0 and (ds := [j for j, hrs in cutoffs.items() if ah % 24 in hrs]):
                sub = np.nonzero(np.isin(ts, ds))[0]
                if sub.size:
                    if cum_full is not None:
                        ch, sh = cum_full, ah
                    elif hourly_by_decision is not None and ah in hourly_by_decision:
                        ch, sh = (
                            cache.setdefault(
                                ah, _cum_from_hourly(np.asarray(hourly_by_decision[ah], float))
                            ),
                            0,
                        )
                    else:
                        assert tail_mean_168 is not None
                        sw = (train_tape.day_of_week_start * 24 + ah) % HOURS_PER_WEEK
                        ch, sh = (
                            cache.setdefault(
                                -1 - sw,
                                _cum_from_hourly(
                                    tail_mean_168[
                                        (sw + np.arange(2 * HOURS_PER_WEEK)) % HOURS_PER_WEEK
                                    ]
                                ),
                            ),
                            0,
                        )
                    mt, si = int(ch.shape[0]) - 1, sub
                    sc, sub_it, hod = min(max(sh, 0), mt), ti[si], ah % 24
                    tgt = np.ceil(
                        fac_mat[sub_it, hod // 4]
                        * (ch[np.minimum(sc + prot[sub_it, hod], mt), sub_it] - ch[sc, sub_it])
                    ).astype(np.int64)
                    ip, outd = oh[si] + oq[si].sum(1), np.zeros(si.size)
                    if waste_aware and active > 0:
                        shd, sbt, cons = head[si], bat[si], np.zeros(si.size)
                        for b in range(active):
                            vb, cb = b < sbt, (shd + b) % n_slots
                            qb = np.where(vb, qty[si, cb], 0).astype(float)
                            if bool((qb > 0).any()):
                                eb = np.where(vb, np.maximum(exp[si, cb] - ah, 0), 0)
                                used = np.minimum(
                                    qb,
                                    np.maximum(
                                        0.0,
                                        (ch[np.minimum(sc + eb, mt), sub_it] - ch[sc, sub_it])
                                        - cons,
                                    ),
                                )
                                cons, outd = cons + used, outd + qb - used
                    rs = np.maximum(
                        0, np.ceil(tgt - ip + outd) if waste_aware else tgt - ip
                    ).astype(np.int64)
                    placed[si] = project_to_case_pack(
                        np.where(dq_sl[ah, sub_it], rs, 0).astype(np.int64), tcp[si], mode=pack_mode
                    )
            if (pi := np.nonzero(placed > 0)[0]).size:
                fr = np.argmax(oq[pi] == 0, axis=1)
                oq[pi, fr] = placed[pi]
                da = ah + leads[ts[pi]]
                od[pi, fr] = da
                iw = (da - t0 >= 0) & (da - t0 < tot_h)
                if bool(iw.any()):
                    np.add.at(arrivals, (pi[iw], (da - t0)[iw]), placed[pi[iw]])
            wnt, oh_s = dem_sl[ah, ti], oh
            sld = np.minimum(wnt, oh_s)
            if active > 0 and bool((sld > 0).any()):
                offs = np.arange(active, dtype=np.int64)[None, :]
                ri = (head[:, None] + offs) % n_slots
                vl = offs < bat[:, None]
                lq = np.where(vl, qty[rows[:, None], ri], 0)
                qty[rows[:, None], ri] = np.where(
                    vl,
                    lq - np.clip(sld[:, None] - (np.cumsum(lq, 1) - lq), 0, lq),
                    qty[rows[:, None], ri],
                )
            oh, lh, h2h = oh_s - sld, wnt - sld, oh_s + (oh_s - sld)
            ltot, h2tot = ltot + lh, h2tot + h2h
            sc_sum += tpr * (
                weights.lost_sale * lh + weights.waste * wh + weights.holding_per_h2 * h2h
            )
        exact = tpr * (
            weights.lost_sale * ltot + weights.waste * wtot + weights.holding_per_h2 * h2tot
        )
        err = float(np.max(np.abs(sc_sum - exact))) if nt else 0.0
        max_err = max(max_err, err)
        if err > 1e-9:
            raise AssertionError(f"incremental step cost mismatch {err:.3e}")
        all_f.append(sn.features)
        all_c.append(sc_sum.reshape(n_a, m).T.copy())
        all_h.append(np.full(m, t0, np.int64))
        all_i.append(sn.item_indices)
    costs = np.ascontiguousarray(np.concatenate(all_c, axis=0), float)
    return CounterfactualDataset(
        np.ascontiguousarray(np.concatenate(all_f, 0), float),
        costs,
        np.ascontiguousarray(costs - costs.min(1, keepdims=True), float),
        np.ascontiguousarray(np.concatenate(all_h, 0), np.int64),
        np.ascontiguousarray(np.concatenate(all_i, 0), np.int64),
        grid,
        _feature_names_for_mode(cov_mode),
        cov_mode,
        tot_h,
        fit_start_hour,
        end_h,
        max_err,
    )



@dataclasses.dataclass(frozen=True)
class TrainedResidualBundle:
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
    """Train ``ResidualPolicyNet`` on train counterfactuals with second-moment L2 shrinkage."""
    t0 = time.perf_counter()
    torch.set_num_threads(2)
    n_items, (n_rows, d_in) = int(val_tape.demand.shape[1]), dataset.features.shape
    if n_rows == 0 or int(dataset.decision_hours.max()) + int(dataset.rollout_hours) > int(
        dataset.train_end_hour
    ):
        raise ValueError("empty or spilling counterfactual dataset")
    fm = dataset.features.mean(axis=0)
    fs = np.where(dataset.features.std(axis=0) > 1e-8, dataset.features.std(axis=0), 1.0)
    xt = torch.from_numpy(np.clip((dataset.features - fm) / fs, -8.0, 8.0).astype(np.float32))
    rt = torch.from_numpy(
        (dataset.regrets / max(float(np.mean(np.max(dataset.regrets, 1))), 1e-6)).astype(np.float32)
    )
    at = torch.tensor(dataset.alpha_grid, dtype=torch.float32)
    mdays = (int(val_tape.demand.shape[0]) - int(val_measured_start_hour)) / 24.0
    fac, best_cost, best_lam, best_ep, best_sd, sweep = (
        _normalize_factor_input(b1_factors, n_items),
        math.inf,
        float(reg_lambdas[0]),
        0,
        None,
        [],
    )
    for li, lr in enumerate(reg_lambdas):
        lam, rs = float(lr), int(seed) + li * 9973
        torch.manual_seed(rs)
        rng = np.random.default_rng(rs)
        net = ResidualPolicyNet(
            d_in, len(dataset.alpha_grid), hidden1=hidden1, hidden2=hidden2, dropout=dropout
        )
        opt = torch.optim.Adam(net.parameters(), lr=learning_rate, weight_decay=weight_decay)
        for ep in range(1, epochs + 1):
            net.train()
            perm = torch.from_numpy(rng.permutation(n_rows).astype(np.int64))
            for st in range(0, n_rows, batch_size):
                ix = perm[st : st + batch_size]
                opt.zero_grad()
                probs = torch.softmax(net(xt[ix]), dim=-1)
                loss = (probs * rt[ix]).sum(dim=-1).mean() + lam * (probs * ((at - 1.0) ** 2)).sum(
                    dim=-1
                ).mean()
                loss.backward()  # type: ignore[no-untyped-call]
                torch.nn.utils.clip_grad_norm_(net.parameters(), max_norm=5.0)
                opt.step()
            if ep % eval_every == 0 or ep == epochs:
                net.eval()
                pol = DeepStockResidualPolicy(
                    val_tape.suppliers,
                    val_tape.item_supplier,
                    val_tape.shelf_life_hours,
                    net=net,
                    feat_mean=fm,
                    feat_std=fs,
                    alpha_grid=dataset.alpha_grid,
                    factors=fac,
                    hourly_forecast=val_hourly_forecast,
                    hourly_by_decision=val_hourly_by_decision,
                    quantile_ratios=quantile_ratios,
                    covariate_mode=dataset.covariate_mode,
                    waste_aware=waste_aware,
                    pack_mode=pack_mode,
                    tail_mean_168=val_tail_mean_168,
                    day_of_week_start=val_tape.day_of_week_start,
                )
                out = run_tape(
                    val_tape,
                    pol,
                    measured_start_hour=val_measured_start_hour,
                    initial_on_hand=val_initial_on_hand,
                    config=V2Config(enforce_case_pack=enforce_case_pack, record_decisions=False),
                )
                vc = math.fsum(
                    float(v)
                    for v in (
                        val_tape.prices
                        * (
                            weights.lost_sale * out.lost
                            + weights.waste * out.wasted
                            + weights.holding_per_h2 * out.holding2
                        )
                        / mdays
                    )
                )
                dg = pol.diagnostics()
                sweep.append(
                    {
                        "reg_lambda": lam,
                        "epoch": ep,
                        "val_cost_per_day": vc,
                        "override_rate": float(dg["override_rate"]),
                        "pack_rounded_rate": float(dg["pack_rounded_rate"]),
                        "alpha_bound_rate": float(dg["alpha_bound_rate"]),
                        "alpha_mean": float(dg["alpha_mean"]),
                    }
                )
                if vc < best_cost:
                    best_cost, best_lam, best_ep, best_sd = (
                        vc,
                        lam,
                        ep,
                        {k: v.detach().clone() for k, v in net.state_dict().items()},
                    )
    assert best_sd is not None
    bnet = ResidualPolicyNet(
        d_in, len(dataset.alpha_grid), hidden1=hidden1, hidden2=hidden2, dropout=dropout
    )
    bnet.load_state_dict(best_sd, strict=True)
    bnet.eval()
    return TrainedResidualBundle(
        bnet,
        fm,
        fs,
        dataset.alpha_grid,
        dataset.feature_names,
        dataset.covariate_mode,
        int(seed),
        best_lam,
        best_ep,
        best_cost,
        sweep,
        time.perf_counter() - t0,
        n_rows,
        int(dataset.decision_hours.max()) + int(dataset.rollout_hours),
        dataset.rollout_hours,
    )
