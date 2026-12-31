"""Core dark-store twin simulator with mass/cash conservation and checkpoint/resume."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from typing import TYPE_CHECKING, Any, Final, Protocol

import numpy as np
import numpy.typing as npt

from synapse_darkstore.markdowns import (
    DEFAULT_CANNIBAL_SHARE,
    FoodSafetyError,
    check_food_safety,
    markdown_demand_multiplier,
    markdown_tier_allowed,
)
from synapse_darkstore.shrinkage_evsi import apply_audit_corrections, compute_audit_walk_cost
from synapse_darkstore.world import (
    ConservationError,
    DarkStoreConfig,
    DarkStoreWorld,
    canon_json,
    check_conserved,
    init_sim_state,
    load_checkpoint,
    save_checkpoint,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
_check_conserved, _init_state = check_conserved, init_sim_state
HOLDING_RATE_PER_DAY: Final[float] = 0.008
TRANSFER_COST_PER_UNIT: Final[float] = 0.35
_MIN_SKU, _MIN_AISLE, _EPS = 1.8, 1.5, 1e-6
__all__ = [
    "ConservationError", "DarkStoreObs", "DarkStorePolicy", "FoodSafetyError",
    "PolicyAction", "RunResult", "load_checkpoint", "run_preset_comparison",
    "save_checkpoint", "simulate",
]


@dataclasses.dataclass(frozen=True)
class DarkStoreObs:
    """Read-only observation (never physical_on_hand or future true_demand)."""

    day: int
    horizon_days: int
    drain_days: int
    book_on_hand: I64
    mw_book: I64
    sales_history: I64
    promo_known: BoolArr
    holiday_known: BoolArr
    stockout_flags: BoolArr
    aisles: tuple[str, ...]
    shelf_life_days: I64
    unit_price: F64
    unit_cost: F64
    unit_m3: F64
    is_chilled: BoolArr
    is_anchor: BoolArr
    case_pack: I64
    sub_partner_idx: I64
    intentional_zero_mask: BoolArr
    expired_to_zero_mask: BoolArr
    book_expiring_qty: I64


@dataclasses.dataclass(frozen=True)
class PolicyAction:
    alloc_qty: I64
    transfers: tuple[tuple[int, int, int, int], ...] = ()
    audit_targets: tuple[tuple[int, int], ...] = ()
    markdown_tiers: F64 | None = None


class DarkStorePolicy(Protocol):
    name: str
    def decide(self, obs: DarkStoreObs, cfg: DarkStoreConfig) -> PolicyAction: ...


@dataclasses.dataclass
class RunResult:
    policy_name: str
    net_profit: float
    revenue: float
    cogs: float
    spoilage_cost: float
    holding_cost: float
    lost_basket_cost: float
    walk_cost: float
    transfer_cost: float
    fill_rate: float
    lost_basket_rate: float
    spoilage_pct: float
    picker_walk_minutes: float
    phantom_recovered: int
    constraint_violations: int
    worst_store_profit: float
    store_profits: list[float]
    cardboard_flags: tuple[str, ...]
    run_digest: str
    conserved: bool
    checkpoint_state: dict[str, Any] | None = None


def _ro(a: npt.NDArray[Any]) -> npt.NDArray[Any]:
    out = np.array(a, copy=True)
    out.setflags(write=False)
    return out


def _take(arr: I64, qty: int, *, lo: int = 0, rev: bool = False) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for r in (range(arr.shape[0] - 1, lo - 1, -1) if rev else range(lo, arr.shape[0])):
        if qty <= 0:
            break
        tk = min(int(arr[r]), qty)
        if tk > 0:
            check_food_safety(r + 1, tk)
            arr[r], qty = arr[r] - tk, qty - tk
            out.append((r, tk))
    return out


def _sync_book(ba_sk: I64, target: int, life: int) -> None:
    cur = int(ba_sk.sum())
    if cur < target:
        ba_sk[min(max(1, life - 1), ba_sk.shape[0] - 1)] += target - cur
    elif cur > target:
        _take(ba_sk, cur - target)


def _build_result(w: DarkStoreWorld, st: dict[str, Any], cp: dict[str, Any] | None) -> RunResult:
    sn, sc, sp, cnt = w.config.n_stores, st["sc"], st["sp"], st["cnt"]
    drag = float(sc["mw_sp"] + sc["mw_hd"]) / sn
    ck = ("cogs", "spoil", "hold", "lb", "walk", "xfer")
    store_p = [float(sp["rev"][s] - sum(sp[k][s] for k in ck) - drag) for s in range(sn)]
    net = float(sc["rev"] - sum(sc[k] for k in ck))
    if abs(sum(store_p) - net) > _EPS:
        raise ConservationError(f"Store profit sum {sum(store_p)} != net {net}")
    td, ts = int(cnt["dem"]), int(cnt["sold"])
    pay = {"w": w.world_digest, "p": st["policy_name"], "net": net,
           "sc": sc, "sp": store_p, "cnt": cnt}
    return RunResult(
        str(st["policy_name"]), net, float(sc["rev"]), float(sc["cogs"]), float(sc["spoil"]),
        float(sc["hold"]), float(sc["lb"]), float(sc["walk"]), float(sc["xfer"]),
        float(ts / td) if td > 0 else 1.0, float(cnt["lb_u"] / td) if td > 0 else 0.0,
        float(cnt["exp"] / max(1, ts + cnt["exp"])), float(sc["mins"]), int(cnt["ph"]),
        int(cnt["viol"]), min(store_p), store_p, w.cardboard_flags,
        hashlib.sha256(canon_json(pay).encode()).hexdigest(), True, cp)


def _chg(st: dict[str, Any], s: int, key: str, val: float) -> None:
    st["sc"][key] += val
    st["sp"][key][s] += val


def _apply_alloc_and_xfer(
    w: DarkStoreWorld, act: PolicyAction, st: dict[str, Any],
    mw: I64, sa: I64, ba: I64, pl: I64, z_col: I64,
) -> tuple[I64, I64, I64]:
    c, sn, kn, cnt = w.config, w.config.n_stores, w.config.n_skus, st["cnt"]
    xi, xo, shp = z_col.copy(), z_col.copy(), z_col.copy()
    for src, dst, k, rq in act.transfers:
        if rq <= 0 or src == dst or not (0 <= src < sn and 0 <= dst < sn and 0 <= k < kn):
            continue
        qty = min(int(rq), int(sa[src, k, 1:].sum()) if sa.shape[2] > 1 else 0)
        if bool(w.is_chilled[k]):
            cc = float((sa[dst].sum(1) * w.unit_m3 * w.is_chilled).sum())
            qty = min(qty, int(max(0.0, c.chiller_cap_m3 - cc) // float(w.unit_m3[k])))
        if qty > 0:
            for r, qr in _take(sa[src, k], qty, lo=1):
                sa[dst, k, r] += qr
            lf = int(w.shelf_life_days[k])
            _sync_book(ba[src, k], max(0, int(ba[src, k].sum()) - qty), lf)
            _sync_book(ba[dst, k], int(ba[dst, k].sum()) + qty, lf)
            xo[src, k], xi[dst, k] = xo[src, k] + qty, xi[dst, k] + qty
            _chg(st, dst, "xfer", qty * TRANSFER_COST_PER_UNIT)
    al = np.maximum(np.asarray(act.alloc_qty, dtype=np.int64), 0)
    for k in range(kn):
        if int(al[:, k].sum()) > int(mw[k].sum()):
            cnt["viol"] += 1
            al[:, k] = np.floor(al[:, k] * (int(mw[k].sum()) / max(1, int(al[:, k].sum()))))
    for s in range(sn):
        cc = float((sa[s].sum(1) * w.unit_m3 * w.is_chilled).sum())
        ic = float((al[s] * w.unit_m3 * w.is_chilled).sum())
        if cc + ic > c.chiller_cap_m3 + _EPS:
            cnt["viol"] += 1
            rs = max(0.0, c.chiller_cap_m3 - cc) / max(ic, _EPS)
            al[s] = np.where(w.is_chilled, np.floor(al[s] * rs), al[s])
        it = float((al[s] * w.unit_m3).sum())
        if it > c.truck_cap_m3 + _EPS:
            cnt["viol"] += 1
            al[s] = np.floor(al[s] * (c.truck_cap_m3 / max(it, _EPS)))
    for k in range(kn):
        for s in range(sn):
            for r, qr in _take(mw[k], int(al[s, k])):
                pl[s, k, r], shp[s, k] = pl[s, k, r] + qr, shp[s, k] + qr
    return xi, xo, shp


def _sell_store_day(
    w: DarkStoreWorld, t: int, s: int, st: dict[str, Any], sa: I64, ba: I64,
    sh: I64, fh: BoolArr, mdt_s: F64, rng: np.random.Generator, mbm: float,
) -> tuple[I64, I64]:
    c, kn, cnt = w.config, w.config.n_skus, st["cnt"]
    dem = w.true_demand[s, :, t].astype(np.int64)
    sf, sm, um = np.zeros(kn, np.int64), np.zeros(kn, np.int64), np.zeros(kn, np.int64)
    rm, rf, ts = np.zeros(kn, np.int64), dem.copy(), np.zeros(kn)
    for k in range(kn):
        tr = float(mdt_s[k])
        e2 = int(sa[s, k, 1]) if sa.shape[2] > 1 and markdown_tier_allowed(tr, 2) else 0
        ea = int(sa[s, k, 0]) + e2
        if tr > 0.0 and ea > 0 and markdown_tier_allowed(tr, 1 if int(sa[s, k, 0]) > 0 else 2):
            ts[k], cn = tr, min(ea, int(round(int(dem[k]) * DEFAULT_CANNIBAL_SHARE)))
            lift = markdown_demand_multiplier(tr, c.markdown_elasticity) - 1.0
            rm[k] = cn + min(ea - cn, int(round(int(dem[k]) * lift)))
            rf[k] = max(0, int(dem[k]) - cn)
    if int(rm.sum() + rf.sum()) > int(c.rider_cap_units):
        rs = float(c.rider_cap_units) / max(1, int(rm.sum() + rf.sum()))
        rm, rf = np.floor(rm * rs).astype(np.int64), np.floor(rf * rs).astype(np.int64)
    for k in range(kn):
        lm = int(rm[k])
        for r in (0, 1):
            if r < sa.shape[2] and lm > 0 and markdown_tier_allowed(float(ts[k]), r + 1):
                tk = min(int(sa[s, k, r]), lm)
                check_food_safety(r + 1, tk)
                sa[s, k, r], sm[k], lm = sa[s, k, r] - tk, sm[k] + tk, lm - tk
        if rf[k] > 0:
            nf = min(int(sa[s, k, 2:].sum()) if sa.shape[2] > 2 else 0,
                     int(round(int(rf[k]) * c.non_fifo_share)))
            sf[k] = sum(q for _, q in _take(sa[s, k], nf, lo=2, rev=True)) + sum(
                q for _, q in _take(sa[s, k], int(rf[k]) - nf)
            )
        sk = int(sf[k] + sm[k])
        um[k] = max(0, int(dem[k]) - sk)
        _chg(st, s, "rev", (sf[k] + sm[k] * (1.0 - float(ts[k]))) * float(w.unit_price[k]))
        _chg(st, s, "cogs", sk * float(w.unit_cost[k]))
        cnt["dem"], cnt["sold"] = cnt["dem"] + int(dem[k]), cnt["sold"] + sk
        _sync_book(ba[s, k], max(0, int(ba[s, k].sum()) - sk), int(w.shelf_life_days[k]))
    for k in range(kn):
        ru, pk = int(um[k]), int(w.sub_partner_idx[k])
        if ru > 0 and pk >= 0 and c.sub_prob > 0.0 and int(sa[s, pk].sum()) > 0:
            got = sum(q for _, q in _take(sa[s, pk], int(rng.binomial(ru, c.sub_prob))))
            if got > 0:
                sf[pk], cnt["sold"], ru = sf[pk] + got, cnt["sold"] + got, ru - got
                _chg(st, s, "rev", got * float(w.unit_price[pk]))
                _chg(st, s, "cogs", got * float(w.unit_cost[pk]))
                _sync_book(ba[s, pk], max(0, int(ba[s, pk].sum()) - got),
                           int(w.shelf_life_days[pk]))
        if bool(w.is_anchor[k]) and ru > 0 and c.lost_basket_mult > 0.0:
            _chg(st, s, "lb", ru * c.lost_basket_mult * mbm)
            cnt["lb_u"] += ru
        sh[s, k, t] = int(sf[k] + sm[k])
        g_so = int(sa[s, k].sum()) == 0 and int(ba[s, k].sum()) == 0 and int(um[k]) > 0
        fh[s, k, t] = g_so or (c.false_flag_rate > 0.0 and rng.random() < c.false_flag_rate)
    return sf, sm


def _step_day(
    w: DarkStoreWorld, t: int, pol: DarkStorePolicy, st: dict[str, Any], mw: I64, sa: I64,
    ba: I64, pl: I64, sh: I64, fh: BoolArr, ez: BoolArr, ph: I64,
    rng: np.random.Generator, mbm: float,
) -> None:
    c, sn, kn = w.config, w.config.n_stores, w.config.n_skus
    tn, sc, sp, cnt = c.horizon_days + c.drain_days, st["sc"], st["sp"], st["cnt"]
    mw_s, sa_s, arr = mw.sum(1).copy(), sa.sum(2).copy(), pl.sum(2)
    sa += pl
    ba += pl
    pl.fill(0)
    ez &= arr == 0
    sup = np.zeros(kn, np.int64)
    if t < c.horizon_days:
        for k in range(kn):
            raw = st["sku_base"][k] * sn * c.mw_supply_ratio * float(w.supplier_fill_frac[k, t])
            q = int(round(raw))
            if q > 0:
                cut = 2 if bool(w.short_receipt_life_mask[k, t]) else 0
                mw[k, min(max(0, int(w.receipt_life_days[k]) - 1 - cut), mw.shape[1] - 1)] += q
                sup[k], sc["proc"] = q, sc["proc"] + q * float(w.unit_cost[k])
    boh, hi, z_col = ba.sum(2), min(t + 2, tn), np.zeros((sn, kn), np.int64)
    bexp = np.stack([ba[:, :, 0], ba[:, :, 1] if ba.shape[2] > 1 else z_col], 2)
    act = pol.decide(DarkStoreObs(
        t, c.horizon_days, c.drain_days, _ro(boh), _ro(mw.sum(1)), _ro(sh[:, :, :t]),
        _ro(w.promo[:, :, :hi]), _ro(w.holiday[:, :, :hi]), _ro(fh[:, :, :t]), w.aisles,
        w.shelf_life_days, w.unit_price, w.unit_cost, w.unit_m3, w.is_chilled, w.is_anchor,
        w.case_pack, w.sub_partner_idx, w.intentional_zero_mask, _ro(ez), _ro(bexp),
    ), c)
    if act.audit_targets:
        dedup = list(dict.fromkeys(
            (int(s), int(k)) for s, k in act.audit_targets if 0 <= s < sn and 0 <= k < kn
        ))
        cnt["viol"] += int(len(dedup) > c.audit_budget_skus)
        dedup = dedup[: c.audit_budget_skus]
        if dedup:
            sc["walk"] += compute_audit_walk_cost(dedup, w.aisles, c.walk_cost_per_sku)
            seen_a: set[tuple[int, str]] = set()
            for s, k in dedup:
                nw = (s, w.aisles[k]) not in seen_a
                seen_a.add((s, w.aisles[k]))
                sp["walk"][s] += c.walk_cost_per_sku * (1.0 if nw else 0.5)
                sc["mins"] += _MIN_SKU + (_MIN_AISLE if nw else 0.0)
            nb, _nf, u_rec = apply_audit_corrections(boh, sa.sum(2), dedup)
            cnt["ph"] += u_rec
            for s, k in dedup:
                ba[s, k], ez[s, k] = sa[s, k], ez[s, k] and int(nb[s, k]) <= 0
    xi, xo, shp = (
        _apply_alloc_and_xfer(w, act, st, mw, sa, ba, pl, z_col)
        if t < c.horizon_days else (z_col, z_col, z_col)
    )
    shr = z_col.copy()
    for s in range(sn):
        for k in range(kn):
            if t == int(ph[s, k]) and int(sa[s, k].sum()) > 0:
                shr[s, k] = int(sa[s, k].sum())
                sa[s, k].fill(0)
            elif (t < c.horizon_days and c.shrinkage_per_day > 0.0
                  and not bool(w.intentional_zero_mask[s, k])
                  and int(sa[s, k].sum()) > 0 and rng.random() < c.shrinkage_per_day):
                _take(sa[s, k], 1, rev=True)
                shr[s, k] = 1
        _chg(st, s, "spoil", float((shr[s] * w.unit_cost).sum()))
    mdt = (z_col.astype(float) if act.markdown_tiers is None
           else np.asarray(act.markdown_tiers, float))
    sf, sm = z_col.copy(), z_col.copy()
    for s in range(sn):
        sf[s], sm[s] = _sell_store_day(w, t, s, st, sa, ba, sh, fh, mdt[s], rng, mbm)
    mwe, se = mw[:, 0].copy(), sa[:, :, 0].copy()
    mw[:, :-1], mw[:, -1], sa[:, :, :-1], sa[:, :, -1] = mw[:, 1:], 0, sa[:, :, 1:], 0
    for s in range(sn):
        for k_idx in np.flatnonzero(se[s] > 0):
            ki = int(k_idx)
            _sync_book(ba[s, ki], max(0, int(ba[s, ki].sum()) - int(se[s, ki])),
                       int(w.shelf_life_days[ki]))
            ez[s, ki] = int(ba[s, ki].sum()) == 0
        _chg(st, s, "spoil", float((se[s] * w.unit_cost).sum()))
        _chg(st, s, "hold",
             float(((sa[s].sum(1) + pl[s].sum(1)) * w.unit_cost * HOLDING_RATE_PER_DAY).sum()))
    if ba.shape[2] > 2:
        ba[:, :, 0] += ba[:, :, 1]
        ba[:, :, 1:-1], ba[:, :, -1] = ba[:, :, 2:], 0
    cnt["exp"] += int(se.sum())
    me = float((mwe * w.unit_cost).sum())
    mh = float((mw.sum(1) * w.unit_cost * HOLDING_RATE_PER_DAY).sum())
    sc["spoil"], sc["hold"] = sc["spoil"] + me, sc["hold"] + mh
    sc["mw_sp"], sc["mw_hd"] = sc["mw_sp"] + me, sc["mw_hd"] + mh
    if not np.array_equal(mw.sum(1), mw_s + sup - shp.sum(0) - mwe):
        raise ConservationError(f"MW mass mismatch at day {t}")
    if not np.array_equal(sa.sum(2), sa_s + arr + xi - xo - sf - sm - shr - se):
        raise ConservationError(f"Store mass mismatch at day {t}")
    cnt["sup"], cnt["shr"], cnt["mw_exp"] = (
        cnt["sup"] + int(sup.sum()), cnt["shr"] + int(shr.sum()), cnt["mw_exp"] + int(mwe.sum())
    )


def simulate(
    world: DarkStoreWorld, policy: DarkStorePolicy, *,
    checkpoint_at: int | None = None, resume_from: Mapping[str, Any] | None = None,
) -> RunResult:
    """Run a dark-store simulation with per-tick mass/cash conservation and checkpoint/resume."""
    tn = world.config.horizon_days + world.config.drain_days
    if resume_from is not None and resume_from.get("world_digest") != world.world_digest:
        raise ValueError("Checkpoint world_digest does not match world")
    src = json.loads(canon_json(dict(resume_from))) if resume_from else init_sim_state(
        world, policy.name)
    st: dict[str, Any] = src
    mw, sa = np.array(st["mw_age"], np.int64), np.array(st["store_age"], np.int64)
    ba, pl = np.array(st["book_age"], np.int64), np.array(st["pipeline"], np.int64)
    sh, fh = np.array(st["sales_h"], np.int64), np.array(st["flags_h"], np.bool_)
    ez, ph = np.array(st["exp_zero"], np.bool_), np.array(st["ph_day"], np.int64)
    rng = np.random.Generator(np.random.PCG64())
    rng.bit_generator.state = st["rng_state"]
    mbm, cp_out = max(2.0, float(np.mean(world.unit_price - world.unit_cost)) * 2.0), None
    for t in range(int(st["next_day"]), tn):
        _step_day(world, t, policy, st, mw, sa, ba, pl, sh, fh, ez, ph, rng, mbm)
        st["next_day"] = t + 1
        st.update(mw_age=mw.tolist(), store_age=sa.tolist(), book_age=ba.tolist(),
                  pipeline=pl.tolist(), sales_h=sh.tolist(), flags_h=fh.tolist(),
                  exp_zero=ez.tolist(), rng_state=rng.bit_generator.state)
        check_conserved(world, st, mw, sa, pl)
        if checkpoint_at is not None and (t + 1) == checkpoint_at:
            cp_out = json.loads(canon_json(st))
    return _build_result(world, st, cp_out)


def run_preset_comparison(
    preset: str, *, seed: int = 20261231, horizon_days: int = 30,
    ablations: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    from synapse_darkstore.eval_suite import run_preset_comparison as _rpc
    return _rpc(preset, seed=seed, horizon_days=horizon_days, ablations=ablations)
