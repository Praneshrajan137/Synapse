"""Multi-schema CSV ingestion, 90-day shadow diff, and next-day order card.

Auto-detects Generic, post-Stocky Shopify, and Square exports without requiring
``available_at``, ``declared_x_max``, or lot/batch expiry timestamps.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Mapping

CANONICAL_COLUMNS: Final[tuple[str, ...]] = (
    "date", "sku", "store", "sales", "on_hand", "price",
    "cost", "shelf_life_days", "case_pack", "stockout_flag", "promo",
)
DEFAULT_PRICE: Final[float] = 5.0
DEFAULT_COST_RATIO: Final[float] = 0.60
DEFAULT_SHELF_LIFE_DAYS: Final[int] = 3
DEFAULT_CASE_PACK: Final[int] = 1
_SH_QTY: Final[tuple[str, ...]] = ("On hand (current)", "On hand (new)", "Available")
_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    "date": ("date", "day", "order_date", "sale_date"), "sku": ("sku", "item_sku", "product_id", "item_id"),  # noqa: E501
    "store": ("store", "store_id", "location", "site"), "sales": ("sales", "qty", "quantity", "units_sold", "items_sold"),  # noqa: E501
    "on_hand": ("on_hand", "stock", "inventory", "qty_on_hand", "on_hand_qty"), "price": ("price", "unit_price", "retail_price"),  # noqa: E501
    "cost": ("cost", "unit_cost", "default_unit_cost"), "shelf_life_days": ("shelf_life_days", "shelf_life", "expiry_days"),  # noqa: E501
    "case_pack": ("case_pack", "pack_size", "moq_pack"), "stockout_flag": ("stockout_flag", "stockout", "oos_flag"),  # noqa: E501
    "promo": ("promo", "on_promo", "promotion"),
}


@dataclass(frozen=True, slots=True)
class IngestResult:
    """Normalized retail dataframe with honest schema metadata and warnings."""
    df: pd.DataFrame; schema_detected: str; warnings: list[str]; missing_fields: list[str]  # noqa: E702


def _num(s: pd.Series[Any], default: float = 0.0, clip_neg: bool = True) -> pd.Series[float]:
    t = s.astype(str).str.replace(r"[$,\s]", "", regex=True)
    out = pd.to_numeric(t, errors="coerce").fillna(default)
    return out.clip(lower=0.0) if clip_neg else out


def _today() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _col_str(raw: pd.DataFrame, col: str, fb: str) -> pd.Series[str]:
    if col not in raw:
        return pd.Series(fb, index=raw.index)
    return raw[col].fillna(fb).astype(str).str.strip().replace("", fb)


def _dates(s: pd.Series[Any], warn: list[str]) -> pd.Series[str]:
    p = pd.to_datetime(s, errors="coerce", utc=True)
    if p.isna().any():
        warn.append(f"{int(p.isna().sum())} row(s) had missing dates; filled with {_today()}.")
        p = p.fillna(pd.Timestamp(_today(), tz="UTC"))
    return p.dt.strftime("%Y-%m-%d")


def _detect(cols: set[str], cmap: Mapping[str, str] | None) -> str:
    if cmap:
        return "custom_mapped"
    if {"Lineitem sku", "Lineitem quantity"}.issubset(cols):
        return "shopify_orders_inventory" if cols.intersection(_SH_QTY) else "shopify_orders"
    if {"SKU", "Location"}.issubset(cols) and cols.intersection(_SH_QTY):
        return "shopify_inventory"
    has_sq_qty = any(c.startswith("Current Quantity") for c in cols)
    if "SKU" in cols and (has_sq_qty or "Default Unit Cost" in cols or "Item Name" in cols):
        return "square_item_sales" if "Items Sold" in cols else "square_item_library"
    if {"SKU", "Qty", "Gross Sales"}.issubset(cols):
        return "square_item_detail"
    return "square_item_sales" if {"SKU", "Items Sold", "Gross Sales"}.issubset(cols) else "generic"


def _normalize(
    raw: pd.DataFrame, sch: str, cmap: Mapping[str, str] | None, warn: list[str]
) -> tuple[pd.DataFrame, list[str]]:
    if sch == "square_item_library":
        qcols = [c for c in raw.columns if c.startswith("Current Quantity")]
        warn.append("Square Item Library is a snapshot; upload Item Detail CSV for sales history.")
        pr = _num(raw["Price"], DEFAULT_PRICE) if "Price" in raw else DEFAULT_PRICE
        co = _num(raw["Default Unit Cost"], math.nan) if "Default Unit Cost" in raw else math.nan
        tgts = [(c, c.removeprefix("Current Quantity").strip() or "default_store") for c in qcols]
        parts = [pd.DataFrame({"date": _today(), "sku": _col_str(raw, "SKU", ""), "store": loc,
                               "sales": 0.0, "on_hand": _num(raw[qc], 0.0, False) if qc else 0.0,
                               "price": pr, "cost": co})
                 for qc, loc in (tgts or [("", "default_store")])]
        miss = ["date", "sales", "shelf_life_days", "case_pack", "stockout_flag", "promo"]
        if not qcols:
            miss.append("on_hand")
        if "Default Unit Cost" not in raw:
            miss.append("cost")
        return pd.concat(parts, ignore_index=True), miss
    if sch == "shopify_inventory":
        qc = next(c for c in _SH_QTY if c in raw.columns)
        warn.append(f"Shopify Inventory snapshot uses '{qc}' with no daily sales history.")
        return pd.DataFrame({"date": _today(), "sku": _col_str(raw, "SKU", ""),
                             "store": _col_str(raw, "Location", "default_store"), "sales": 0.0,
                             "on_hand": _num(raw[qc], 0.0, False)}), [
            "date", "sales", "price", "cost", "shelf_life_days", "case_pack"]
    if sch.startswith("shopify_"):
        df = raw.copy()
        for col in ("Created at", "Location"):
            if col in df.columns:
                df[col] = df[col].mask(df[col].astype(str).str.strip().isin({"", "nan", "None"})).ffill()  # noqa: E501
        sku_c = "Lineitem sku" if "Lineitem sku" in df.columns else "SKU"
        pr = _num(df["Lineitem price"], DEFAULT_PRICE) if "Lineitem price" in df else DEFAULT_PRICE
        dv: Any = _dates(df["Created at"], warn) if "Created at" in df else _today()
        out = pd.DataFrame({"date": dv, "sku": _col_str(df, sku_c, ""),
                            "store": _col_str(df, "Location", "shopify_main"),
                            "sales": _num(df["Lineitem quantity"], 0.0, False), "price": pr})
        inv_c = next((c for c in _SH_QTY if c in df.columns), None)
        out["on_hand"] = _num(df[inv_c], 0.0, False) if inv_c is not None else 0.0
        miss = ["cost", "shelf_life_days", "case_pack", "stockout_flag", "promo"]
        if inv_c is None:
            miss.append("on_hand")
            warn.append("No on-hand column in Shopify Orders CSV; phantom audit assumes 0 on_hand.")
        return out, miss
    if sch.startswith("square_item_"):
        sales = _num(raw["Qty" if sch == "square_item_detail" else "Items Sold"], 0.0, False)
        gross = _num(raw["Gross Sales"], DEFAULT_PRICE) if "Gross Sales" in raw else sales * 5.0
        dv = _dates(raw["Date"], warn) if "Date" in raw else _today()
        if "Date" not in raw:
            warn.append("No Date column in Square Item Sales Summary; using snapshot date.")
        warn.append("Square sales export omits on-hand inventory; phantom checks assume 0 on_hand.")
        return pd.DataFrame({"date": dv, "sku": _col_str(raw, "SKU", ""),
                             "store": _col_str(raw, "Location", "square_main"), "sales": sales,
                             "on_hand": 0.0, "price": (gross / sales.replace(0.0, math.nan)).fillna(5.0)}), [  # noqa: E501
            "on_hand", "cost", "shelf_life_days", "case_pack", "stockout_flag", "promo"]
    low, out, miss = {c.strip().lower(): c for c in raw.columns}, pd.DataFrame(index=raw.index), []
    for c in CANONICAL_COLUMNS:
        src = cmap.get(c) if cmap else None
        if src and src not in raw.columns:
            warn.append(f"Mapped column '{src}' for '{c}' not found; using default.")
            src = None
        src = src or next((low[a] for a in _ALIASES[c] if a in low), None)
        if src is None:
            miss.append(c)
        elif c == "date":
            out[c] = _dates(raw[src], warn)
        elif c in {"sku", "store"}:
            out[c] = _col_str(raw, src, "default")
        elif c in {"stockout_flag", "promo"}:
            out[c] = raw[src].astype(str).str.strip().str.lower().isin({"1", "true", "yes", "y", "t"})  # noqa: E501
        else:
            out[c] = _num(raw[src], math.nan if c in {"price", "cost", "shelf_life_days", "case_pack"} else 0.0, clip_neg=c not in {"sales", "on_hand"})  # noqa: E501
    return out, miss


def _finalize(df: pd.DataFrame, warn: list[str]) -> pd.DataFrame:
    out = df.copy()
    for k, v in (("date", _today()), ("sku", "UNKNOWN-SKU"), ("store", "default_store")):
        out[k] = out.get(k, v)
    out = out[~out["sku"].astype(str).str.strip().isin({"", "nan", "None"})].copy()
    for c in ("sales", "on_hand"):
        rc = _num(out[c], 0.0, False) if c in out else pd.Series(0.0, index=out.index, dtype=float)
        neg_n = int((rc < 0.0).sum())
        if neg_n > 0:
            kind = "returns" if c == "sales" else "backorders"
            warn.append(f"{neg_n} negative {c} value(s) clamped to 0 ({kind}/adjustments or pre-scaled data).")  # noqa: E501
            if c == "sales" and len(rc) >= 10 and neg_n / len(rc) > 0.15:
                warn.append("High negative sales share (>15%) — input may be z-scored/pre-scaled; dollar & phantom outputs are not meaningful (export raw POS units).")  # noqa: E501
        out[c] = rc.clip(lower=0.0)
    out["price"] = _num(out["price"], DEFAULT_PRICE).replace(0.0, DEFAULT_PRICE) if "price" in out else DEFAULT_PRICE  # noqa: E501
    if "price" not in df:
        warn.append(f"No price column — defaulted unit price to ${DEFAULT_PRICE:.2f}.")
    if "cost" in out:
        cr = pd.to_numeric(out["cost"], errors="coerce")
        if cr.isna().any(): warn.append("Missing unit cost — defaulted to 60% of price (40% margin).")  # noqa: E701,E501
        out["cost"] = cr.fillna(out["price"] * DEFAULT_COST_RATIO).clip(lower=0.0)
    else:
        out["cost"] = out["price"] * DEFAULT_COST_RATIO
        warn.append("No cost column — defaulted unit cost to 60% of price (40% margin).")
    if "shelf_life_days" in out:
        out["shelf_life_days"] = pd.to_numeric(out["shelf_life_days"], errors="coerce").fillna(DEFAULT_SHELF_LIFE_DAYS).clip(lower=1.0)  # noqa: E501
    else:
        out["shelf_life_days"] = float(DEFAULT_SHELF_LIFE_DAYS)
        warn.append("No lot expiry column — using default shelf life (3 days); audit active.")
    cp = pd.to_numeric(out["case_pack"], errors="coerce") if "case_pack" in out else None
    out["case_pack"] = DEFAULT_CASE_PACK if cp is None else cp.fillna(1.0).clip(1.0).round().astype(int)  # noqa: E501
    for c in ("stockout_flag", "promo"):
        out[c] = out[c].astype(bool) if c in out else False
    agg = out.groupby(["date", "sku", "store"], as_index=False).agg(
        sales=("sales", "sum"), on_hand=("on_hand", "last"), price=("price", "mean"), cost=("cost", "mean"),  # noqa: E501
        shelf_life_days=("shelf_life_days", "mean"), case_pack=("case_pack", "max"), stockout_flag=("stockout_flag", "max"), promo=("promo", "max"),  # noqa: E501
    )
    if len(agg) >= 30 and int(agg["sku"].nunique()) == 1:
        warn.append(f"Only 1 SKU across {len(agg)} rows — looks store-aggregated; SKU-level phantom/order alerts may not apply.")  # noqa: E501
    return agg.sort_values(["sku", "store", "date"]).reset_index(drop=True)[list(CANONICAL_COLUMNS)]


def ingest_csv(
    source: bytes | str | io.BytesIO, *, column_map: Mapping[str, str] | None = None
) -> IngestResult:
    """Parse and normalize supported CSV exports without blocking on missing optional fields."""
    buf = source if isinstance(source, io.BytesIO) else io.BytesIO(
        source.encode("utf-8-sig") if isinstance(source, str) else source)
    raw = pd.read_csv(buf, dtype=str, keep_default_na=True)
    raw.columns = [str(c).strip() for c in raw.columns]
    if raw.empty:
        return IngestResult(pd.DataFrame(columns=list(CANONICAL_COLUMNS)), "empty",
                            ["CSV contains zero rows."], list(CANONICAL_COLUMNS))
    sch = _detect(set(raw.columns), column_map)
    warn: list[str] = []
    norm, miss = _normalize(raw, sch, column_map, warn)
    return IngestResult(_finalize(norm, warn), sch, list(dict.fromkeys(warn)), sorted(set(miss)))


def _order(target: float, on_hand: float, pack: int) -> int:
    return 0 if target <= on_hand else math.ceil((target - on_hand) / pack) * pack


def _nb_pmf(mu: float, var: float) -> np.ndarray[Any, np.dtype[np.float64]]:
    """Exact discrete Poisson (near-unit variance) or Negative Binomial PMF."""
    if mu <= 1e-9:
        return np.array([1.0], dtype=np.float64)
    v = max(var, mu)
    if v <= mu * 1.05:
        sd = math.sqrt(mu)
        k_max = max(20, int(mu + 6.0 * sd + 5))
        if mu > 700.0:
            ks = np.arange(k_max + 1, dtype=np.float64)
            p = np.exp(-0.5 * ((ks - mu) / sd) ** 2)
            return np.asarray(p / p.sum(), dtype=np.float64)
        pmf = np.zeros(k_max + 1, dtype=np.float64)
        pmf[0] = math.exp(-mu)
        for k in range(1, k_max + 1):
            pmf[k] = pmf[k - 1] * mu / k
        s = float(pmf.sum())
        return np.asarray(pmf / s, dtype=np.float64) if s > 0.0 else np.array([1.0])
    r = (mu * mu) / (v - mu)
    prob = r / (r + mu)
    k_max = max(20, int(mu + 6.0 * math.sqrt(v) + 5))
    pmf = np.zeros(k_max + 1, dtype=np.float64)
    pmf[0] = math.exp(max(r * math.log(prob), -700.0))
    for k in range(1, k_max + 1):
        pmf[k] = pmf[k - 1] * ((k - 1.0 + r) / k) * (1.0 - prob)
    s = float(pmf.sum())
    return np.asarray(pmf / s, dtype=np.float64) if s > 0.0 else np.array([1.0])


def _fifo_nb_order(
    mu: float, var: float, on_hand: float, cov: int, shelf: int, cu: float, co: float, pack: int
) -> int:
    """Pack-aware discrete NB/Poisson FIFO order minimizing c_u*E[short_L] + c_o*E[waste_S]."""
    ell = max(1, cov)
    s_life = max(ell, shelf)
    pmf_l = _nb_pmf(mu * ell, var * ell)
    pmf_s = _nb_pmf(mu * s_life, var * s_life)
    kl = np.arange(len(pmf_l), dtype=np.float64)
    ks = np.arange(len(pmf_s), dtype=np.float64)
    max_s = max(len(pmf_s), int(on_hand + pack + 1))
    q_cap = max(0, math.ceil(max(0.0, len(pmf_l) - on_hand) / pack) * pack)
    best_q, best_cost = 0, math.inf
    for q in range(0, q_cap + pack, pack):
        inv = on_hand + q
        if inv > max_s and q > 0:
            break
        short = float(np.sum(np.maximum(kl - inv, 0.0) * pmf_l))
        waste = float(np.sum(np.maximum(inv - ks, 0.0) * pmf_s))
        c = cu * short + co * waste
        if c < best_cost:
            best_cost, best_q = c, q
    return best_q


def _econ_pair(price: float, cost: float, tau: float | None) -> tuple[float, float, float]:
    """Return (c_u, c_o, eff_tau) from SKU economics (auto) or explicit slider tau."""
    if tau is None:
        cu = max(0.01, price - cost)
        co = max(0.01, cost)
        return cu, co, cu / (cu + co)
    tc = float(min(0.95, max(0.05, tau)))
    return tc, 1.0 - tc, tc


def _fifo(lots: list[float], pipe: list[float], qty: int, demand: float) -> tuple[float, float]:
    pipe.append(float(qty))
    lots[-1] += pipe.pop(0)
    rem = demand
    for i in range(len(lots)):
        take = min(lots[i], rem)
        lots[i], rem = lots[i] - take, rem - take
        if rem <= 0.0:
            break
    waste = lots.pop(0)
    lots.append(0.0)
    return waste, rem


def run_shadow_diff(
    df: pd.DataFrame, *, tau: float | None = None, lead_time_days: int = 1
) -> dict[str, Any]:
    """Compare static 1.2x rule vs exact pack-aware discrete NB/Poisson FIFO policy (<=90d)."""
    mode = "auto_sku" if tau is None else "manual"
    tc = None if tau is None else float(min(0.95, max(0.05, tau)))
    cov = max(1, lead_time_days)
    if df.empty:
        return {"days_evaluated": 0, "tau": tc, "tau_mode": mode, "avg_sku_tau": None,
                "baseline": {}, "cost_aware": {}, "savings": {}, "daily_deltas": [],
                "low_sample_warning": True}
    db: dict[str, list[float]] = {}
    dc: dict[str, list[float]] = {}
    sku_taus: list[float] = []
    for _, grp in df.sort_values(["sku", "store", "date"]).groupby(["sku", "store"], sort=False):
        g = grp.tail(90).reset_index(drop=True)
        sl = max(1, int(round(float(g["shelf_life_days"].iloc[-1]))))
        pk = max(1, int(g["case_pack"].iloc[-1]))
        lb, lc = [0.0] * sl, [0.0] * sl
        lb[-1] = lc[-1] = float(g["on_hand"].iloc[0])
        pb, pc = [0.0] * max(0, lead_time_days - 1), [0.0] * max(0, lead_time_days - 1)
        hist: list[float] = []
        p_m, c_m = float(g["price"].mean()), float(g["cost"].mean())
        sku_taus.append(_econ_pair(p_m, c_m, tc)[2])
        for idx, row in g.iterrows():
            d, cost = float(row["sales"]), float(row["cost"])
            price = float(row["price"])
            mgn = max(0.01, price - cost)
            cu, co, _ = _econ_pair(price, cost, tc)
            mu = float(np.mean(hist[-28:])) if hist else max(d, 0.0)
            var = float(np.var(hist[-28:], ddof=1)) if len(hist) >= 2 else max(mu, 0.5)
            wb, xb = _fifo(lb, pb, _order(max(1.0, 1.2 * mu * cov), sum(lb) + sum(pb), pk), d)
            qc = _fifo_nb_order(mu, var, sum(lc) + sum(pc), cov, sl, cu, co, pk)
            wc, xc = _fifo(lc, pc, qc, d)
            if idx > 0 or len(g) == 1:
                day = str(row["date"])
                sb, sc = db.setdefault(day, [0.0, 0.0]), dc.setdefault(day, [0.0, 0.0])
                sb[0], sb[1] = sb[0] + wb * cost, sb[1] + xb * mgn
                sc[0], sc[1] = sc[0] + wc * cost, sc[1] + xc * mgn
            if not bool(row["stockout_flag"]) or len(hist) < 3:
                hist.append(d)
    days = sorted(db)
    da = np.array([sum(db[k]) - sum(dc[k]) for k in days], dtype=float)
    if len(da) >= 2:
        rng = np.random.default_rng(20261231)
        boot = da[rng.integers(0, len(da), size=(1000, len(da)))].sum(axis=1)
        lo, hi = float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))
        se = float(np.std(boot, ddof=1))
    else:
        lo = hi = float(da.sum()) if len(da) else 0.0
        se = 0.0
    bw, bl = sum(v[0] for v in db.values()), sum(v[1] for v in db.values())
    cw, cl = sum(v[0] for v in dc.values()), sum(v[1] for v in dc.values())
    avg_tau = round(float(np.mean(sku_taus)), 2) if sku_taus else 0.5
    return {
        "days_evaluated": len(days), "tau": round(tc, 3) if tc is not None else avg_tau,
        "tau_mode": mode, "avg_sku_tau": avg_tau, "low_sample_warning": len(days) < 7,
        "baseline": {"waste_dollars": round(bw, 2), "lost_sales_dollars": round(bl, 2), "total_cost": round(bw + bl, 2)},  # noqa: E501
        "cost_aware": {"waste_dollars": round(cw, 2), "lost_sales_dollars": round(cl, 2), "total_cost": round(cw + cl, 2)},  # noqa: E501
        "savings": {"total_dollars": round(float(da.sum()), 2), "ci95_low": round(lo, 2), "ci95_high": round(hi, 2), "se": round(se, 2)},  # noqa: E501
        "daily_deltas": [{"date": k, "delta": round(float(da[i]), 2)} for i, k in enumerate(days)],
    }


def build_order_card(
    df: pd.DataFrame, *, tau: float | None = None, lead_time_days: int = 1,
    phantom_map: Mapping[tuple[str, str], Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Build editable next-day order quantities with phantom cross-flags & plain-English notes."""
    if df.empty:
        return []
    tc = None if tau is None else float(min(0.95, max(0.05, tau)))
    cov, cards = max(1, lead_time_days), []
    for (sku, store), grp in df.sort_values(["sku", "store", "date"]).groupby(["sku", "store"]):
        t = grp.tail(28)
        use = t[~t["stockout_flag"]] if int((~t["stockout_flag"]).sum()) >= 3 else t
        mu = float(use["sales"].mean())
        var = float(use["sales"].var(ddof=1)) if len(use) >= 2 else max(mu, 0.5)
        last = t.iloc[-1]
        oh, price, cost = float(last["on_hand"]), float(last["price"]), float(last["cost"])
        sl, pk = max(1, int(round(float(last["shelf_life_days"])))), max(1, int(last["case_pack"]))
        cu, co, eff_tau = _econ_pair(price, cost, tc)
        qb = _order(max(1.0, 1.2 * mu * cov), oh, pk)
        qc = _fifo_nb_order(mu, var, oh, cov, sl, cu, co, pk)
        diff = qc - qb
        ph = phantom_map.get((str(sku), str(store))) if phantom_map else None
        p_flag = ph is not None
        p_rate = float(ph["expected_rate_per_day"]) if ph and "expected_rate_per_day" in ph else None  # noqa: E501
        t_lbl = f"SKU margin tau={eff_tau:.2f}" if tc is None else f"tau={eff_tau:.2f}"
        if p_flag:
            z_d = int(ph.get("zero_streak_days", 0)) if ph else 0
            p_note = f"Count shelf before ordering — book qty may be phantom ({z_d}d zero sales)."
            why = f"{p_note} ({t_lbl}; {sl}d shelf life, pack {pk})."
        elif diff > 0:
            p_note = ""
            why = f"Up {diff} vs 1.2x rule: {t_lbl}, {sl}d shelf life, pack {pk}, {cov}d lead time."
        elif diff < 0:
            p_note = ""
            why = f"Down {abs(diff)} vs 1.2x: {t_lbl} trims waste ({sl}d shelf life, pack {pk})."
        else:
            p_note = ""
            why = f"Same as 1.2x rule at {t_lbl} (on hand {oh:.0f}, {sl}d shelf life, pack {pk})."
        cards.append({"sku": str(sku), "store": str(store), "on_hand": round(oh, 1),
                      "avg_daily_sales": round(mu, 2), "sku_tau": round(eff_tau, 2),
                      "baseline_qty": qb, "recommended_qty": qc, "diff_qty": diff,
                      "case_pack": pk, "shelf_life_days": float(sl),
                      "est_unit_cost": round(cost, 2), "est_order_dollars": round(qc * cost, 2),
                      "phantom_flagged": p_flag, "phantom_note": p_note,
                      "expected_rate_per_day": p_rate, "why_differs": why})
    return sorted(cards, key=lambda r: (not bool(r["phantom_flagged"]), -abs(int(r["diff_qty"])), -float(r["est_order_dollars"]), str(r["sku"])))  # noqa: E501
