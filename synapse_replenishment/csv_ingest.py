"""Multi-schema CSV ingestion, 90-day shadow diff, and next-day order card.

Auto-detects Generic, post-Stocky Shopify, and Square exports without requiring
``available_at``, ``declared_x_max``, or lot/batch expiry timestamps.
"""

from __future__ import annotations

import io
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import NormalDist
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
_Z: Final[NormalDist] = NormalDist()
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


def _num(s: pd.Series[Any], default: float = 0.0) -> pd.Series[float]:
    t = s.astype(str).str.replace(r"[$,\s]", "", regex=True)
    return pd.to_numeric(t, errors="coerce").fillna(default).clip(lower=0.0)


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
                               "sales": 0.0, "on_hand": _num(raw[qc], 0.0) if qc else 0.0,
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
                             "on_hand": _num(raw[qc], 0.0)}), [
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
                            "sales": _num(df["Lineitem quantity"], 0.0), "price": pr})
        inv_c = next((c for c in _SH_QTY if c in df.columns), None)
        out["on_hand"] = _num(df[inv_c], 0.0) if inv_c is not None else 0.0
        miss = ["cost", "shelf_life_days", "case_pack", "stockout_flag", "promo"]
        if inv_c is None:
            miss.append("on_hand")
            warn.append("No on-hand column in Shopify Orders CSV; phantom audit assumes 0 on_hand.")
        return out, miss
    if sch.startswith("square_item_"):
        sales = _num(raw["Qty" if sch == "square_item_detail" else "Items Sold"], 0.0)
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
            out[c] = _num(raw[src], math.nan if c in {"price", "cost", "shelf_life_days", "case_pack"} else 0.0)  # noqa: E501
    return out, miss


def _finalize(df: pd.DataFrame, warn: list[str]) -> pd.DataFrame:
    out = df.copy()
    for k, v in (("date", _today()), ("sku", "UNKNOWN-SKU"), ("store", "default_store")):
        out[k] = out.get(k, v)
    out = out[~out["sku"].astype(str).str.strip().isin({"", "nan", "None"})].copy()
    for c in ("sales", "on_hand"):
        out[c] = _num(out[c], 0.0) if c in out else 0.0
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


def _ca_target(mu: float, sig: float, z: float, cov: float, shelf: float, pack: int) -> float:
    return min(mu * max(shelf, cov + 1.0) + pack, max(0.0, mu * cov + z * sig * math.sqrt(cov)))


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


def run_shadow_diff(df: pd.DataFrame, *, tau: float = 0.50, lead_time_days: int = 1) -> dict[str, Any]:  # noqa: E501
    """Compare static 1.2x rule vs cost-aware fractile policy over <=90 days."""
    tc, cov, z = float(min(0.95, max(0.05, tau))), float(max(1, lead_time_days)), _Z.inv_cdf(min(0.95, max(0.05, tau)))  # noqa: E501
    if df.empty:
        return {"days_evaluated": 0, "tau": tc, "baseline": {}, "cost_aware": {},
                "savings": {}, "daily_deltas": [], "low_sample_warning": True}
    db: dict[str, list[float]] = {}
    dc: dict[str, list[float]] = {}
    for _, grp in df.sort_values(["sku", "store", "date"]).groupby(["sku", "store"], sort=False):
        g = grp.tail(90).reset_index(drop=True)
        sl, pk = max(1, int(round(float(g["shelf_life_days"].iloc[-1])))), max(1, int(g["case_pack"].iloc[-1]))  # noqa: E501
        lb, lc = [0.0] * sl, [0.0] * sl
        lb[-1] = lc[-1] = float(g["on_hand"].iloc[0])
        pb, pc = [0.0] * max(0, lead_time_days - 1), [0.0] * max(0, lead_time_days - 1)
        hist: list[float] = []
        for idx, row in g.iterrows():
            d, cost, mgn = float(row["sales"]), float(row["cost"]), max(0.0, float(row["price"]) - float(row["cost"]))  # noqa: E501
            mu = float(np.mean(hist[-28:])) if hist else max(d, 0.0)
            sig = float(np.std(hist[-28:])) if len(hist) >= 2 else max(0.5 * math.sqrt(mu), 0.5)
            wb, xb = _fifo(lb, pb, _order(max(1.0, 1.2 * mu * cov), sum(lb) + sum(pb), pk), d)
            wc, xc = _fifo(lc, pc, _order(_ca_target(mu, sig, z, cov, float(sl), pk), sum(lc) + sum(pc), pk), d)  # noqa: E501
            if idx > 0 or len(g) == 1:
                day = str(row["date"])
                sb, sc = db.setdefault(day, [0.0, 0.0]), dc.setdefault(day, [0.0, 0.0])
                sb[0], sb[1], sc[0], sc[1] = sb[0] + wb * cost, sb[1] + xb * mgn, sc[0] + wc * cost, sc[1] + xc * mgn  # noqa: E501
            if not bool(row["stockout_flag"]) or len(hist) < 3:
                hist.append(d)
    days = sorted(db)
    da = np.array([sum(db[k]) - sum(dc[k]) for k in days], dtype=float)
    if len(da) >= 2:
        boot = da[np.random.default_rng(20261231).integers(0, len(da), size=(1000, len(da)))].sum(axis=1)  # noqa: E501
        lo, hi, se = float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5)), float(np.std(boot, ddof=1))  # noqa: E501
    else:
        lo, hi, se = float(da.sum()) if len(da) else 0.0, float(da.sum()) if len(da) else 0.0, 0.0
    bw, bl = sum(v[0] for v in db.values()), sum(v[1] for v in db.values())
    cw, cl = sum(v[0] for v in dc.values()), sum(v[1] for v in dc.values())
    return {
        "days_evaluated": len(days), "tau": round(tc, 3), "low_sample_warning": len(days) < 7,
        "baseline": {"waste_dollars": round(bw, 2), "lost_sales_dollars": round(bl, 2), "total_cost": round(bw + bl, 2)},  # noqa: E501
        "cost_aware": {"waste_dollars": round(cw, 2), "lost_sales_dollars": round(cl, 2), "total_cost": round(cw + cl, 2)},  # noqa: E501
        "savings": {"total_dollars": round(float(da.sum()), 2), "ci95_low": round(lo, 2), "ci95_high": round(hi, 2), "se": round(se, 2)},  # noqa: E501
        "daily_deltas": [{"date": k, "delta": round(float(da[i]), 2)} for i, k in enumerate(days)],
    }


def build_order_card(df: pd.DataFrame, *, tau: float = 0.50, lead_time_days: int = 1) -> list[dict[str, Any]]:  # noqa: E501
    """Build editable next-day order quantities with plain-English diff notes."""
    if df.empty:
        return []
    tc, cov, z, cards = float(min(0.95, max(0.05, tau))), float(max(1, lead_time_days)), _Z.inv_cdf(min(0.95, max(0.05, tau))), []  # noqa: E501
    for (sku, store), grp in df.sort_values(["sku", "store", "date"]).groupby(["sku", "store"]):
        t = grp.tail(28)
        use = t[~t["stockout_flag"]] if int((~t["stockout_flag"]).sum()) >= 3 else t
        mu = float(use["sales"].mean())
        sig = float(use["sales"].std(ddof=0)) if len(use) >= 2 else max(0.5 * math.sqrt(mu), 0.5)
        last = t.iloc[-1]
        oh, cost, sl, pk = float(last["on_hand"]), float(last["cost"]), max(1.0, float(last["shelf_life_days"])), max(1, int(last["case_pack"]))  # noqa: E501
        qb, qc = _order(max(1.0, 1.2 * mu * cov), oh, pk), _order(_ca_target(mu, sig, z, cov, sl, pk), oh, pk)  # noqa: E501
        diff = qc - qb
        why = (f"+{diff} vs 1.2x: tau={tc:.2f} raises buffer ({lead_time_days}d LT, pk {pk})." if diff > 0  # noqa: E501
               else f"{diff} vs 1.2x: tau={tc:.2f} trims waste ({sl:.0f}d life, pk {pk})." if diff < 0  # noqa: E501
               else f"Matches 1.2x at tau={tc:.2f} (avg {mu:.1f}/d, oh {oh:.0f}, pk {pk}).")
        cards.append({"sku": str(sku), "store": str(store), "on_hand": round(oh, 1),
                      "avg_daily_sales": round(mu, 2), "baseline_qty": qb, "recommended_qty": qc,
                      "diff_qty": diff, "case_pack": pk, "shelf_life_days": round(sl, 1),
                      "est_unit_cost": round(cost, 2), "est_order_dollars": round(qc * cost, 2),
                      "why_differs": why})
    return sorted(cards, key=lambda r: (-abs(int(r["diff_qty"])), -float(r["est_order_dollars"]), str(r["sku"])))  # noqa: E501
