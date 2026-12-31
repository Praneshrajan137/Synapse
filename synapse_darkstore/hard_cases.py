"""Independent real-world quick-commerce hard-case suite (20 adversarial specs).

Authored purely from the public ``synapse_darkstore.world`` contracts without
inspecting engine or policy internals. Every case is compact (<=4 stores,
<=8 SKUs, <=14 active days) for fast deterministic verification.
"""

from __future__ import annotations

import dataclasses
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_darkstore.world import DarkStoreConfig, _digest_world

if TYPE_CHECKING:
    from synapse_darkstore.world import DarkStoreWorld

_DIGEST_ARRAY_FIELDS: Final[tuple[str, ...]] = (
    "shelf_life_days", "receipt_life_days", "unit_price", "unit_cost", "unit_m3",
    "is_chilled", "is_anchor", "case_pack", "sub_partner_idx", "intentional_zero_mask",
    "true_demand", "promo", "holiday", "rain_mult", "supplier_fill_frac",
    "short_receipt_life_mask",
)

F64 = npt.NDArray[np.float64]
_Meta = tuple[tuple[str, Any], ...]
_CaseRow = tuple[str, dict[str, Any], tuple[int, int], str, _Meta]

CORRUPTED_CSV_PAYLOAD: Final[str] = "\n".join([
    "date,sku,store,sales,on_hand,price,cost,shelf_life_days,case_pack,stockout_flag,promo",
    "2026-12-01,MILK-1L,DS-0,10,4,3.50,2.10,4,6,0,0",
    "2026-12-01,MILK-1L,DS-0,5,6,3.50,2.10,4,6,0,0",
    "2026-12-02,MILK-1L,DS-0,-7,NaN,3.50,2.10,4,6,1,0",
    "2026-12-03,BREAD-1,DS-0,NaN,-3,NaN,1.20,2,4,0,1",
    ",EGGS-12,DS-1,4,2,4.20,2.60,7,1,0,0",
    "2020-01-01,STALE-01,DS-1,3,9,2.00,1.00,3,1,0,0",
])

ADVERSARIAL_TEXT_PAYLOADS: Final[dict[str, str]] = {
    "xss": "<script>alert(1)</script>",
    "formula": "=CMD|' /C calc'!A0",
    "formula_plus": "+1+1",
    "formula_at": "@SUM(A1:A2)",
    "path_traversal_posix": "../../etc/passwd",
    "path_traversal_win": "..\\..\\windows\\system32\\config\\sam",
}

ADVERSARIAL_CSV_PAYLOAD: Final[str] = "\n".join([
    "date,sku,store,sales,on_hand,price,cost,shelf_life_days,case_pack,stockout_flag,promo",
    "2026-12-01,<script>alert(1)</script>,DS-0,4,2,3.00,1.80,3,1,0,0",
    "2026-12-01,=CMD|' /C calc'!A0,DS-0,3,1,4.00,2.40,3,1,0,0",
    "2026-12-01,../../etc/passwd,DS-1,5,3,2.50,1.50,4,1,0,0",
])


@dataclasses.dataclass(frozen=True)
class HardCaseSpec:
    """Self-contained specification for one adversarial dark-store stress case."""

    name: str
    description: str
    config: DarkStoreConfig
    demand_override: F64 | None = None
    expect_conserved: bool = True
    expect_zero_violations: bool = True
    adversarial_note: str = ""
    metadata: _Meta = ()

    def metadata_dict(self) -> dict[str, Any]:
        return dict(self.metadata)


def _apply_demand_mod(name: str, rng: np.random.Generator, d: F64) -> F64:
    n_s, n_k, n_t = d.shape
    if name == "persistent_phantom_milk_outage":
        d[:, 0, :] = rng.integers(22, 32, size=(n_s, n_t)).astype(np.float64)
    elif name == "intentional_zero_delisted_sku":
        d[:, 5, :] = 0.0
    elif name == "expired_to_zero_shelf":
        d[:, 1, 5:9] = 0.0
    elif name == "monsoon_double_whammy":
        d[:, :, 4:8] = np.rint(d[:, :, 4:8] * 2.5)
    elif name == "chiller_full_m3_binding":
        d[:, :4, :] = rng.integers(12, 20, size=(n_s, 4, n_t)).astype(np.float64)
    elif name == "cannibalizing_markdown_trap":
        d[:, :, 3:6] = np.maximum(2.0, d[:, :, 3:6] - 2.0)
    elif name == "strong_markdown_salvage":
        d[:, :, :3] = rng.integers(12, 16, size=(n_s, n_k, 3)).astype(np.float64)
        d[:, :, 3:8] = rng.integers(3, 6, size=(n_s, n_k, 5)).astype(np.float64)
    elif name == "promo_spike_post_dip":
        d[:, :, 4:6] = np.rint(d[:, :, 4:6] * 2.4)
        d[:, :, 6:9] = np.maximum(1.0, np.rint(d[:, :, 6:9] * 0.35))
    elif name == "festival_surge_then_drop":
        d[:, :, 5:8] = np.rint(d[:, :, 5:8] * 3.0)
        d[:, :, 8:11] = np.maximum(1.0, np.rint(d[:, :, 8:11] * 0.30))
    elif name == "lost_basket_anchor_sku":
        d[:, :2, :] = rng.integers(10, 16, size=(n_s, 2, n_t)).astype(np.float64)
    elif name == "zero_stock_cold_start_store":
        d[0, :, :] = rng.integers(5, 13, size=(n_k, n_t)).astype(np.float64)
    return d


def _cfg(
    n_stores: int = 3, n_skus: int = 6, horizon_days: int = 12, drain_days: int = 3, **kw: Any
) -> dict[str, Any]:
    return {"n_stores": n_stores, "n_skus": n_skus, "horizon_days": horizon_days,
            "drain_days": drain_days, **kw}


_CASES: Final[dict[str, _CaseRow]] = {
    "persistent_phantom_milk_outage": (
        "Milk SKU shows book=25 while physical=0 across morning-rush demand.",
        _cfg(phantom_rate=0.25, shrinkage_per_day=0.02, audit_budget_skus=3,
             walk_cost_per_sku=15.0, lost_basket_mult=2.0),
        (6, 12), "Non-self-healing phantom persists until EVSI audit corrects book_on_hand.",
        (("book_on_hand_milk", 25), ("physical_on_hand_milk", 0), ("milk_sku_idx", 0)),
    ),
    "intentional_zero_delisted_sku": (
        "Delisted SKU (index 5) intentionally has zero stock and zero demand.",
        _cfg(phantom_rate=0.0, audit_budget_skus=4, walk_cost_per_sku=15.0),
        (4, 10), "EVSI auditor must honor intentional_zero_mask with zero walks on SKU 5.",
        (("delisted_sku_idx", 5), ("expect_zero_walks_on_delisted", True)),
    ),
    "expired_to_zero_shelf": (
        "Ultra-perishable SKU hits zero via expiry write-off rather than theft.",
        _cfg(phantom_rate=0.0, audit_budget_skus=4, walk_cost_per_sku=15.0, non_fifo_share=0.10),
        (4, 10), "EVSI must skip expired_to_zero_mask instead of triggering false phantom walks.",
        (("expired_sku_idx", 1), ("expiry_days", (4, 5)), ("expect_zero_false_walk", True)),
    ),
    "monsoon_double_whammy": (
        "Monsoon spikes demand 2.5x while cutting truck and rider capacity to 0.6x.",
        _cfg(4, 8, 14, rain_surge_mult=2.5, rain_days=(4, 5, 6, 7), truck_cap_m3=0.90,
             rider_cap_units=120.0, lost_basket_mult=2.0),
        (5, 9), "Simultaneous surge and fleet contraction expose unconstrained ordering.",
        (("rain_days", (4, 5, 6, 7)), ("capacity_mult", 0.60)),
    ),
    "mw_rationing_crunch": (
        "Aggregate dark-store demand equals 2x mother-warehouse stock.",
        _cfg(4, 6, 12, mw_supply_ratio=0.50, lost_basket_mult=2.0),
        (10, 18), "Naive proportional split starves high-margin stores and anchor baskets.",
        (("demand_to_mw_ratio", 2.0),),
    ),
    "chiller_full_m3_binding": (
        "Tight chilled cubic-meter cap binds replenishment across cold SKUs.",
        _cfg(3, 8, 12, chiller_cap_m3=0.12, lost_basket_mult=1.5),
        (6, 10), "Capacity-blind policies breach chiller_cap_m3; violations must stay zero.",
        (("chilled_sku_indices", (0, 1, 2, 3)), ("chiller_cap_scale", 0.55)),
    ),
    "supplier_short_ship_short_life": (
        "Supplier delivers 40% fill with degraded short remaining receipt life.",
        _cfg(short_ship_min=0.40, mw_supply_ratio=0.75, audit_budget_skus=2),
        (6, 12), "Over-ordering fails when delivered lots expire before full sell-through.",
        (("supplier_fill_frac", 0.40), ("short_life_skus", (0, 1, 2))),
    ),
    "supplier_outage_48h_with_sub": (
        "48h supplier outage on primary SKUs with substitute partner available.",
        _cfg(short_ship_min=0.0, sub_prob=0.65, lost_basket_mult=1.5),
        (6, 11), "Days 4-5 deliver zero primary supply; sub_prob=0.65 tests substitution.",
        (("outage_days", (4, 5)), ("outage_skus", (0, 2)), ("outage_fill_frac", 0.0)),
    ),
    "cannibalizing_markdown_trap": (
        "Weak clearance elasticity (epsilon=0.5) makes markdowns destroy margin.",
        _cfg(markdown_elasticity=0.5, non_fifo_share=0.25),
        (5, 9), "Optimal markdown tier MUST refuse discounting (0.0) to prevent cannibalization.",
        (("elasticity", 0.5), ("expected_discount_tier", 0.0)),
    ),
    "strong_markdown_salvage": (
        "High elasticity (epsilon=3.0) with post-burst excess near-expiry stock.",
        _cfg(markdown_elasticity=3.0),
        (7, 10), "Clearance tiers should activate on near-expiry stock and cut spoilage.",
        (("elasticity", 3.0), ("expect_discount_active", True)),
    ),
    "promo_spike_post_dip": (
        "2.4x promo spike immediately followed by 0.35x forward-buying hangover.",
        _cfg(3, 6, 14, markdown_elasticity=1.8, lost_basket_mult=1.0),
        (6, 9), "Lagging averages chase the promo peak and over-order into the post-promo dip.",
        (("promo_days", (4, 5)), ("hangover_days", (6, 7, 8))),
    ),
    "festival_surge_then_drop": (
        "3x festival surge followed by an abrupt 0.3x demand cliff.",
        _cfg(4, 6, 14, mw_supply_ratio=0.85, lost_basket_mult=2.0),
        (6, 8), "Tests pipeline restraint so peak orders do not strand post-festival waste.",
        (("festival_days", (5, 6, 7)), ("cliff_days", (8, 9, 10))),
    ),
    "lost_basket_anchor_sku": (
        "Low-margin anchor SKUs carry 6x whole-basket abandonment penalties.",
        _cfg(lost_basket_mult=6.0, mw_supply_ratio=0.75, sub_prob=0.10),
        (4, 8), "Unit-margin-only rationing starves anchors and spikes lost_basket_cost.",
        (("anchor_sku_indices", (0, 1)), ("lost_basket_mult", 6.0)),
    ),
    "corrupted_csv_feed_outage": (
        "Corrupted feed mixes NaN, negative qty, duplicates, blank and stale dates.",
        _cfg(3, 6, 10, false_flag_rate=0.05),
        (4, 10), "Ingestion must sanitize NaN/negative values and dedupe (date, sku, store).",
        (("csv_payload", CORRUPTED_CSV_PAYLOAD), ("stale_date", "2020-01-01")),
    ),
    "mid_run_crash_resume": (
        "Process crashes at day 6, writes checkpoint, and resumes to completion.",
        _cfg(phantom_rate=0.10, shrinkage_per_day=0.01, audit_budget_skus=2,
             rain_surge_mult=1.5, rain_days=(5, 6)),
        (4, 14), "Checkpoint/resume must produce a bit-identical run_digest without double-charge.",
        (("checkpoint_at", 6), ("expect_bit_identical_digest", True)),
    ),
    "delayed_lost_po_unknown": (
        "PO acknowledgement times out leaving status UNKNOWN on day 4.",
        _cfg(short_ship_min=0.50, mw_supply_ratio=0.80),
        (6, 11), "Retries sharing an idempotency key must never emit a duplicate PO.",
        (("po_timeout_day", 4), ("po_status", "UNKNOWN"), ("idempotency_key", "PO-DARK-004-S0")),
    ),
    "adversarial_untrusted_text": (
        "SKU/store text embeds XSS, CSV formula injection, and path traversal.",
        _cfg(2, 4, 8, 2),
        (3, 7), "API/UI must neutralize formula prefixes, reject traversal, and avoid innerHTML.",
        (("csv_payload", ADVERSARIAL_CSV_PAYLOAD), ("payloads", ADVERSARIAL_TEXT_PAYLOADS)),
    ),
    "heavy_false_stockout_noise": (
        "Heavy false stockout flags (5% and 15%) distort demand censoring.",
        _cfg(false_flag_rate=0.15, phantom_rate=0.05, audit_budget_skus=3, walk_cost_per_sku=15.0),
        (2, 12), "High flag noise provokes spurious walks and bloated safety stock if unfiltered.",
        (("false_flag_rates", (0.05, 0.15)),),
    ),
    "non_fifo_lifo_picking_50pct": (
        "50% of picks draw newest lot first (LIFO) rather than expiring front lot.",
        _cfg(non_fifo_share=0.50, markdown_elasticity=2.0, audit_budget_skus=2),
        (5, 11), "Naive FIFO-only replenishment under-predicts back-of-shelf spoilage.",
        (("non_fifo_share", 0.50),),
    ),
    "zero_stock_cold_start_store": (
        "Brand-new dark store 0 launches with zero history and zero opening stock.",
        _cfg(4, 6, 12, cold_start_store_idx=0, mw_supply_ratio=0.90, audit_budget_skus=2),
        (4, 13), "Policy must borrow peer/category priors with zero NaN, div-by-zero, or stalls.",
        (("cold_start_store_idx", 0),),
    ),
}

HARD_CASE_NAMES: Final[tuple[str, ...]] = tuple(_CASES)


def build_hard_case(name: str, *, seed: int = 20261231) -> HardCaseSpec:
    """Construct one of the 20 deterministic quick-commerce hard-case specifications."""
    if name not in _CASES:
        raise KeyError(f"unknown hard case {name!r}; expected one of {HARD_CASE_NAMES}")
    desc, cfg_kw, (lo, hi), note, meta = _CASES[name]
    cfg = DarkStoreConfig(seed=seed, **cfg_kw)
    rng = np.random.default_rng(seed + 1009 * (HARD_CASE_NAMES.index(name) + 1))
    dem = rng.integers(lo, hi + 1, size=(cfg.n_stores, cfg.n_skus, cfg.horizon_days)).astype(
        np.float64
    )
    dem = _apply_demand_mod(name, rng, dem)
    expected = (cfg.n_stores, cfg.n_skus, cfg.horizon_days)
    if dem.shape != expected or not np.all(np.isfinite(dem)) or bool((dem < 0.0).any()):
        raise ValueError(f"invalid demand_override for {name!r}: shape={dem.shape}")
    dem.setflags(write=False)
    return HardCaseSpec(
        name=name, description=desc, config=cfg, demand_override=dem,
        expect_conserved=True, expect_zero_violations=True,
        adversarial_note=note, metadata=meta,
    )


def apply_hard_case_world(world: DarkStoreWorld, spec: HardCaseSpec) -> DarkStoreWorld:
    """Return a copy of ``world`` with ``spec.demand_override`` and targeted patches applied."""
    patches: dict[str, Any] = {}
    if spec.demand_override is not None:
        td = np.array(world.true_demand, dtype=np.int64, copy=True)
        span = min(td.shape[2], spec.demand_override.shape[2])
        td[:, :, :span] = np.rint(spec.demand_override[:, :, :span]).astype(np.int64)
        patches["true_demand"] = td
    meta = spec.metadata_dict()
    if "delisted_sku_idx" in meta:
        mask = np.array(world.intentional_zero_mask, dtype=np.bool_, copy=True)
        mask[:, int(meta["delisted_sku_idx"])] = True
        patches["intentional_zero_mask"] = mask
    if "outage_days" in meta and "outage_skus" in meta:
        fill = np.array(world.supplier_fill_frac, dtype=np.float64, copy=True)
        d0, d1 = meta["outage_days"]
        days = list(range(d0, min(d1 + 1, fill.shape[1])))
        fill[np.ix_(list(meta["outage_skus"]), days)] = float(meta.get("outage_fill_frac", 0.0))
        patches["supplier_fill_frac"] = fill
    if "short_life_skus" in meta and "supplier_fill_frac" in meta:
        fill = np.array(world.supplier_fill_frac, dtype=np.float64, copy=True)
        sl_mask = np.array(world.short_receipt_life_mask, dtype=np.bool_, copy=True)
        skus = list(meta["short_life_skus"])
        fill[skus, :] = np.minimum(fill[skus, :], float(meta["supplier_fill_frac"]))
        sl_mask[skus, :] = True
        patches.update(supplier_fill_frac=fill, short_receipt_life_mask=sl_mask)
    if "anchor_sku_indices" in meta:
        anch = np.array(world.is_anchor, dtype=np.bool_, copy=True)
        anch[list(meta["anchor_sku_indices"])] = True
        patches["is_anchor"] = anch
    if not patches:
        return world
    for arr in patches.values():
        arr.setflags(write=False)
    updated = dataclasses.replace(world, **patches)
    digest = _digest_world(
        updated.config, {k: getattr(updated, k) for k in _DIGEST_ARRAY_FIELDS}
    )
    return dataclasses.replace(updated, world_digest=digest)


__all__ = [
    "ADVERSARIAL_CSV_PAYLOAD", "ADVERSARIAL_TEXT_PAYLOADS", "CORRUPTED_CSV_PAYLOAD",
    "HARD_CASE_NAMES", "HardCaseSpec", "apply_hard_case_world", "build_hard_case",
]
