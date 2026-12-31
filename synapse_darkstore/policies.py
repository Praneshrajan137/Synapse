"""Dark-store replenishment, rationing, rebalancing, audit, and markdown policies."""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import TYPE_CHECKING

import numpy as np
import numpy.typing as npt

from synapse_darkstore.engine import TRANSFER_COST_PER_UNIT, DarkStoreObs, PolicyAction
from synapse_darkstore.markdowns import choose_markdown_tier
from synapse_darkstore.shrinkage_evsi import rank_evsi_audits, trailing_zero_sales_streak

if TYPE_CHECKING:
    from synapse_darkstore.world import DarkStoreConfig

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
_EPS = 1e-6
_STD_NORM = NormalDist()


def _norm_inv(p: float) -> float:
    return _STD_NORM.inv_cdf(min(max(float(p), 0.01), 0.99))


def _poisson_sf(k: int, lam: float) -> float:
    if lam <= 0.0:
        return 0.0
    if k < 0:
        return 1.0
    if k > 80:
        return 0.0 if k > lam + 5.0 * math.sqrt(lam) else 0.5
    p = cdf = math.exp(-lam)
    for j in range(1, k + 1):
        p *= lam / j
        cdf += p
        if cdf >= 1.0 - 1e-12:
            return 0.0
    return max(0.0, 1.0 - cdf)


def _estimate_mu_sigma(
    obs: DarkStoreObs, *, use_signals: bool, ignore_phantom_zeros: bool
) -> tuple[F64, F64, F64]:
    """Return ``(mu_today, mu_tomorrow, sigma_tomorrow)`` with cold-start prior (zero NaN)."""
    sn, kn, tlen = obs.book_on_hand.shape[0], obs.book_on_hand.shape[1], obs.sales_history.shape[2]
    base, sd_arr = np.zeros((sn, kn)), np.zeros((sn, kn))
    has = np.zeros((sn, kn), np.bool_)
    for s in range(sn):
        for k in range(kn):
            if bool(obs.intentional_zero_mask[s, k]) or tlen == 0:
                continue
            end = tlen
            if ignore_phantom_zeros and int(obs.book_on_hand[s, k]) > 0:
                st = trailing_zero_sales_streak(obs.sales_history[s, k])
                end = tlen - st if (st >= 2 and tlen > st) else tlen
            win = obs.sales_history[s, k, max(0, end - 14) : end].astype(np.float64)
            if win.size > 0 and float(win.sum()) > 0.0:
                m = float(win.mean())
                base[s, k] = m
                sd_arr[s, k], has[s, k] = max(float(win.std()), math.sqrt(max(m, 0.25))), True
    sku_p = np.full(kn, 4.0)
    aisle_v: dict[str, list[float]] = {}
    for k in range(kn):
        peers = base[has[:, k], k]
        if peers.size > 0:
            sku_p[k] = float(np.median(peers))
            aisle_v.setdefault(obs.aisles[k], []).extend(float(x) for x in peers)
    for s in range(sn):
        for k in range(kn):
            if not bool(obs.intentional_zero_mask[s, k]) and not has[s, k]:
                alt = float(np.median(aisle_v.get(obs.aisles[k], [3.0])))
                m = float(sku_p[k]) if sku_p[k] > 0 else alt
                base[s, k], sd_arr[s, k] = m, math.sqrt(max(m, 0.5)) * 1.15
    mu_t, mu_1, sd_1 = base.copy(), base.copy(), sd_arr.copy()
    if use_signals and obs.promo_known.shape[2] > 0:
        cap = obs.promo_known.shape[2] - 1
        for tgt, idx in ((mu_t, min(obs.day, cap)), (mu_1, min(obs.day + 1, cap))):
            mult = np.where(obs.promo_known[:, :, idx], 1.50, 1.0) * np.where(
                obs.holiday_known[:, :, idx], 1.22, 1.0
            )
            tgt[:] = np.where(obs.intentional_zero_mask, 0.0, tgt * mult)
            if tgt is mu_1:
                sd_1 *= mult
    return (np.nan_to_num(mu_t, nan=0.0, posinf=0.0, neginf=0.0),
            np.nan_to_num(mu_1, nan=0.0, posinf=0.0, neginf=0.0),
            np.nan_to_num(sd_1, nan=0.5, posinf=0.5, neginf=0.5))


def _round_pack(qty: float, pack: int) -> int:
    return 0 if qty <= 0.0 else int(round(qty / max(1, int(pack))) * max(1, int(pack)))


def _enforce_caps(alloc: I64, obs: DarkStoreObs, cfg: DarkStoreConfig) -> I64:
    """Clamp allocation matrix to MW stock, chiller cap, and truck cap (0 violations)."""
    out = np.maximum(alloc.astype(np.int64, copy=True), 0)
    sn, kn = out.shape
    for k in range(kn):
        avail, tot = max(0, int(obs.mw_book[k])), int(out[:, k].sum())
        if tot > avail:
            sc = np.floor(out[:, k] * (avail / max(1, tot))).astype(np.int64)
            for s in np.argsort(-(out[:, k] - sc), kind="stable")[: avail - int(sc.sum())]:
                sc[s] += int(sc[s] < out[s, k])
            out[:, k] = sc
    ratios = (obs.unit_price - obs.unit_cost) / np.maximum(obs.unit_m3, 1e-6)
    for s in range(sn):
        cur_c = float((obs.book_on_hand[s] * obs.unit_m3 * obs.is_chilled).sum())
        inc_c = float((out[s] * obs.unit_m3 * obs.is_chilled).sum())
        ex_c = inc_c - max(0.0, cfg.chiller_cap_m3 - cur_c)
        for ex, mask, ord_r in (
            (ex_c, obs.is_chilled, np.where(obs.is_chilled, ratios, 1e18)),
            (float((out[s] * obs.unit_m3).sum()) - cfg.truck_cap_m3, np.ones(kn, np.bool_), ratios),
        ):
            rem = ex
            if rem > _EPS:
                for k in np.argsort(ord_r, kind="stable"):
                    if rem <= 0.0:
                        break
                    if bool(mask[k]) and int(out[s, k]) > 0:
                        drop = min(int(out[s, k]), math.ceil(rem / float(obs.unit_m3[k])))
                        out[s, k] -= drop
                        rem -= drop * float(obs.unit_m3[k])
    return out


def _or_targets(obs: DarkStoreObs, cfg: DarkStoreConfig, mu_1: F64, sd_1: F64) -> I64:
    sn, kn = obs.book_on_hand.shape
    targets = np.zeros((sn, kn), np.int64)
    mbm = max(2.0, float(np.mean(obs.unit_price - obs.unit_cost)) * 2.0)
    for k in range(kn):
        lb = 0.5 * cfg.lost_basket_mult * mbm if bool(obs.is_anchor[k]) else 0.0
        margin = max(0.05, float(obs.unit_price[k] - obs.unit_cost[k])) + lb
        life = float(obs.shelf_life_days[k])
        over = float(obs.unit_cost[k]) * (0.45 + 0.55 / max(1.0, life))
        z = max(-0.5, min(1.8, _norm_inv(margin / (margin + over))))
        cov = 1.0 if int(obs.shelf_life_days[k]) <= 2 else min(life - 0.5, 1.65)
        for s in range(sn):
            if not bool(obs.intentional_zero_mask[s, k]):
                raw = float(mu_1[s, k]) * cov + z * float(sd_1[s, k]) * math.sqrt(cov)
                targets[s, k] = max(0, round(min(raw, float(mu_1[s, k]) * life)))
    return targets


class IndependentStaticPolicy:
    name = "IndependentStatic"

    def decide(self, obs: DarkStoreObs, cfg: DarkStoreConfig) -> PolicyAction:
        mu_t, mu_1, _sd = _estimate_mu_sigma(obs, use_signals=False, ignore_phantom_zeros=False)
        gap = np.maximum(0.0, mu_1 * 1.5 - np.maximum(0.0, obs.book_on_hand - mu_t))
        req = np.zeros_like(obs.book_on_hand)
        for s in range(obs.book_on_hand.shape[0]):
            for k in range(obs.book_on_hand.shape[1]):
                if not bool(obs.intentional_zero_mask[s, k]):
                    req[s, k] = _round_pack(float(gap[s, k]), int(obs.case_pack[k]))
        return PolicyAction(alloc_qty=req)


class IndependentTunedORPolicy:
    """Strong simple Row-1 store-level newsvendor/order-up-to OR baseline."""

    name = "IndependentTunedOR"

    def decide(self, obs: DarkStoreObs, cfg: DarkStoreConfig) -> PolicyAction:
        mu_t, mu_1, sd_1 = _estimate_mu_sigma(obs, use_signals=False, ignore_phantom_zeros=False)
        proj = np.maximum(0.0, obs.book_on_hand - mu_t)
        req = np.maximum(np.rint(_or_targets(obs, cfg, mu_1, sd_1) - proj).astype(np.int64), 0)
        for k in range(obs.book_on_hand.shape[1]):
            for s in range(obs.book_on_hand.shape[0]):
                req[s, k] = _round_pack(float(req[s, k]), int(obs.case_pack[k]))
        return PolicyAction(alloc_qty=_enforce_caps(req, obs, cfg))


class ProportionalMWAllocPolicy:
    """Tuned OR demands with proportional MW rationing."""

    name = "ProportionalMWAlloc"

    def decide(self, obs: DarkStoreObs, cfg: DarkStoreConfig) -> PolicyAction:
        mu_t, mu_1, sd_1 = _estimate_mu_sigma(obs, use_signals=False, ignore_phantom_zeros=False)
        proj = np.maximum(0.0, obs.book_on_hand - mu_t)
        req = np.maximum(np.rint(_or_targets(obs, cfg, mu_1, sd_1) - proj).astype(np.int64), 0)
        return PolicyAction(alloc_qty=_enforce_caps(req, obs, cfg))


class SynapseDarkStorePolicy:
    """Full policy: signals, EVSI audits, value/m3 rationing, rebalance, markdowns."""

    name = "SynapseDarkStore"

    def __init__(
        self, *, use_signal_forecast: bool = True, use_evsi_audit: bool = True,
        use_network_alloc: bool = True, use_lateral_rebalance: bool = False,
        use_markdown_opt: bool = True,
    ) -> None:
        self.use_signal_forecast, self.use_evsi_audit = use_signal_forecast, use_evsi_audit
        self.use_network_alloc = use_network_alloc
        self.use_lateral_rebalance, self.use_markdown_opt = use_lateral_rebalance, use_markdown_opt

    def decide(self, obs: DarkStoreObs, cfg: DarkStoreConfig) -> PolicyAction:
        sn, kn = obs.book_on_hand.shape
        mu_t, mu_1, sd_1 = _estimate_mu_sigma(
            obs, use_signals=self.use_signal_forecast, ignore_phantom_zeros=self.use_evsi_audit
        )
        targets = _or_targets(obs, cfg, mu_1, sd_1)
        audits: tuple[tuple[int, int], ...] = ()
        if self.use_evsi_audit and cfg.audit_budget_skus > 0:
            cands = rank_evsi_audits(
                book_on_hand=obs.book_on_hand, sales_history=obs.sales_history,
                stockout_flags=obs.stockout_flags, aisles=obs.aisles, unit_price=obs.unit_price,
                unit_cost=obs.unit_cost, intentional_zero_mask=obs.intentional_zero_mask,
                expired_to_zero_mask=obs.expired_to_zero_mask, expected_rates=mu_t,
                audit_budget_skus=cfg.audit_budget_skus, walk_cost_per_sku=cfg.walk_cost_per_sku,
            )
            audits = tuple((c.store, c.sku) for c in cands)
        eff = obs.book_on_hand.copy()
        proj = np.maximum(0.0, eff - mu_t)
        transfers = (
            _plan_transfers(obs, cfg, eff, proj, targets)
            if (self.use_lateral_rebalance and sn > 1 and obs.day < obs.horizon_days) else []
        )
        raw_req = np.maximum(np.rint(targets - proj).astype(np.int64), 0)
        cap_s = [
            float(((eff[s] + raw_req[s]) * obs.unit_m3 * obs.is_chilled).sum()) > cfg.chiller_cap_m3
            or float((raw_req[s] * obs.unit_m3).sum()) > cfg.truck_cap_m3 for s in range(sn)
        ]
        alloc = (
            _greedy_mw_alloc(obs, cfg, eff, proj, targets, mu_1)
            if (self.use_network_alloc and any(cap_s)) else _enforce_caps(raw_req, obs, cfg)
        )
        md = np.zeros((sn, kn), dtype=np.float64)
        if self.use_markdown_opt:
            tight = obs.mw_book < np.maximum(1, np.rint(mu_1.sum(axis=0) * 1.25).astype(np.int64))
            for s in range(sn):
                if cap_s[s] or float(mu_t[s].sum()) >= 0.85 * float(cfg.rider_cap_units):
                    continue
                for k in range(kn):
                    e1, e2 = (int(x) for x in obs.book_expiring_qty[s, k, :2])
                    rem_d = 1 if e1 > 0 else (2 if (e2 > 0 and not bool(tight[k])) else 0)
                    exp_q = e1 + e2 if rem_d == 1 else e2
                    if rem_d > 0 and exp_q > 0 and not (
                        bool(tight[k]) or float(exp_q) <= float(mu_t[s, k]) * rem_d * 1.15
                    ):
                        md[s, k] = choose_markdown_tier(
                            remaining_days=rem_d, expiring_qty=exp_q,
                            fresh_qty=max(0, int(eff[s, k]) - exp_q),
                            expected_demand=float(mu_t[s, k]), unit_price=float(obs.unit_price[k]),
                            elasticity=cfg.markdown_elasticity, non_fifo_share=cfg.non_fifo_share)
        return PolicyAction(alloc, tuple(transfers), audits, md)


def _plan_transfers(
    obs: DarkStoreObs, cfg: DarkStoreConfig, eff: I64, proj: F64, targets: I64
) -> list[tuple[int, int, int, int]]:
    sn, kn = eff.shape
    cur_c = np.array([float((eff[s] * obs.unit_m3 * obs.is_chilled).sum()) for s in range(sn)])
    out: list[tuple[int, int, int, int]] = []
    for k in range(kn):
        if (int(obs.shelf_life_days[k]) < 3 or bool(obs.is_anchor[k])
                or float(obs.unit_price[k] - obs.unit_cost[k]) <= TRANSFER_COST_PER_UNIT + 0.5):
            continue
        donors = [
            s for s in range(sn) if float(proj[s, k]) > float(targets[s, k]) + 3.0
            and (obs.sales_history.shape[2] == 0
                 or trailing_zero_sales_streak(obs.sales_history[s, k]) < 2)
        ]
        recvs = [s for s in range(sn) if not bool(obs.intentional_zero_mask[s, k])
                 and float(proj[s, k]) < 0.45 * float(targets[s, k])]
        for dst in recvs:
            need = int(math.floor(float(targets[dst, k]) - float(proj[dst, k])))
            for src in donors:
                spare = int(math.floor(float(proj[src, k]) - float(targets[src, k]) - 2.0))
                qty = min(need, spare, max(0, int(eff[src, k]) - 1))
                if bool(obs.is_chilled[k]):
                    qty = min(qty, int(max(0.0, cfg.chiller_cap_m3 - float(cur_c[dst]))
                                       // float(obs.unit_m3[k])))
                if qty > 0:
                    out.append((src, dst, k, qty))
                    need -= qty
                    eff[src, k], eff[dst, k] = eff[src, k] - qty, eff[dst, k] + qty
                    proj[src, k], proj[dst, k] = proj[src, k] - qty, proj[dst, k] + qty
                    if bool(obs.is_chilled[k]):
                        dv = qty * float(obs.unit_m3[k])
                        cur_c[src], cur_c[dst] = cur_c[src] - dv, cur_c[dst] + dv
    return out


def _greedy_mw_alloc(
    obs: DarkStoreObs, cfg: DarkStoreConfig, eff: I64, proj: F64, targets: I64, mu_1: F64
) -> I64:
    sn, kn = eff.shape
    alloc, mw_rem = np.zeros((sn, kn), np.int64), np.maximum(obs.mw_book.copy(), 0)
    ch_rem = np.array([
        max(0.0, cfg.chiller_cap_m3 - float((eff[s] * obs.unit_m3 * obs.is_chilled).sum()))
        for s in range(sn)])
    tr_rem = np.full(sn, max(0.0, float(cfg.truck_cap_m3)))
    mbm = max(2.0, float(np.mean(obs.unit_price - obs.unit_cost)) * 2.0)
    scored: list[tuple[float, int, int]] = []
    for s in range(sn):
        for k in range(kn):
            if bool(obs.intentional_zero_mask[s, k]) or int(mw_rem[k]) == 0:
                continue
            uv = float(obs.unit_price[k] - obs.unit_cost[k]) + (
                cfg.lost_basket_mult * mbm if bool(obs.is_anchor[k]) else 0.0)
            ov = float(obs.unit_cost[k]) * (0.45 + 0.55 / max(1.0, float(obs.shelf_life_days[k])))
            vol = max(float(obs.unit_m3[k]), 1e-4)
            lam = float(mu_1[s, k]) * min(float(obs.shelf_life_days[k]), 1.65)
            for step in range(max(0, int(round(float(targets[s, k]) - float(proj[s, k]))))):
                p_so = _poisson_sf(int(math.floor(float(proj[s, k]))) + step, lam)
                mv = (p_so * uv - (1.0 - p_so) * ov * 0.35) / vol
                if mv > 0.0:
                    scored.append((mv, s, k))
    for _mv, s, k in sorted(scored, key=lambda it: (-it[0], it[1], it[2])):
        vol = float(obs.unit_m3[k])
        if (int(mw_rem[k]) > 0 and vol <= tr_rem[s] + _EPS
                and (not bool(obs.is_chilled[k]) or vol <= ch_rem[s] + _EPS)):
            alloc[s, k], mw_rem[k], tr_rem[s] = alloc[s, k] + 1, mw_rem[k] - 1, tr_rem[s] - vol
            if bool(obs.is_chilled[k]):
                ch_rem[s] -= vol
    return _enforce_caps(alloc, obs, cfg)
