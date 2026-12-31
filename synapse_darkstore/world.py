"""Synthetic dark-store world generator, presets, and atomic JSON checkpoint IO."""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from collections.abc import Mapping

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
PRESETS: Final[tuple[str, ...]] = (
    "calm", "monsoon_double_whammy", "persistent_phantom",
    "mw_rationing", "markdown_cannibalization", "chiller_cap",
)
DEFAULT_CARDBOARD_FLAGS: Final[tuple[str, ...]] = (
    "synthetic_demand", "stylized_lead_times", "no_real_pos_or_waste", "single_mother_warehouse",
)


@dataclasses.dataclass(frozen=True)
class DarkStoreConfig:
    """Configuration for a multi-echelon dark-store simulation world."""

    n_stores: int = 5
    n_skus: int = 12
    horizon_days: int = 30
    drain_days: int = 5
    seed: int = 20261231
    mw_supply_ratio: float = 1.0
    short_ship_min: float = 1.0
    chiller_cap_m3: float = 1e6
    truck_cap_m3: float = 1e6
    rider_cap_units: float = 1e6
    rain_surge_mult: float = 1.0
    rain_days: tuple[int, ...] = ()
    phantom_rate: float = 0.0
    shrinkage_per_day: float = 0.0
    false_flag_rate: float = 0.0
    non_fifo_share: float = 0.0
    markdown_elasticity: float = 1.5
    lost_basket_mult: float = 0.0
    sub_prob: float = 0.0
    audit_budget_skus: int = 0
    walk_cost_per_sku: float = 15.0
    cold_start_store_idx: int | None = None
    cardboard_flags: tuple[str, ...] = DEFAULT_CARDBOARD_FLAGS

    def __post_init__(self) -> None:
        if self.n_stores < 1 or self.n_skus < 1 or self.horizon_days < 1 or self.drain_days < 0:
            raise ValueError("Store/SKU/horizon counts must be >= 1 and drain_days >= 0")
        for nm, val in (("non_fifo_share", self.non_fifo_share),
                        ("phantom_rate", self.phantom_rate),
                        ("sub_prob", self.sub_prob), ("false_flag_rate", self.false_flag_rate)):
            if not (0.0 <= val <= 1.0):
                raise ValueError(f"{nm} must be in [0, 1], got {val}")
        cs = self.cold_start_store_idx
        if cs is not None and not (0 <= cs < self.n_stores):
            raise ValueError("cold_start_store_idx out of range")


@dataclasses.dataclass(frozen=True)
class DarkStoreWorld:
    """Immutable generated dark-store environment tensors and metadata."""

    config: DarkStoreConfig
    sku_ids: tuple[str, ...]
    aisles: tuple[str, ...]
    shelf_life_days: I64
    receipt_life_days: I64
    unit_price: F64
    unit_cost: F64
    unit_m3: F64
    is_chilled: BoolArr
    is_anchor: BoolArr
    case_pack: I64
    sub_partner_idx: I64
    intentional_zero_mask: BoolArr
    true_demand: I64
    promo: BoolArr
    holiday: BoolArr
    rain_mult: F64
    supplier_fill_frac: F64
    short_receipt_life_mask: BoolArr
    cardboard_flags: tuple[str, ...]
    license_tier: str = "synthetic"
    world_digest: str = ""


_Row = tuple[str, str, int, int, float, float, float, bool, bool, int, float]
_CATALOG: Final[tuple[_Row, ...]] = (
    ("DAIRY-MILK", "dairy", 3, 3, 4.5, 2.7, 0.012, True, True, 2, 10.0),
    ("DAIRY-YOGURT", "dairy", 5, 4, 3.8, 2.1, 0.008, True, False, 2, 6.5),
    ("DAIRY-PANEER", "dairy", 6, 5, 6.5, 3.6, 0.006, True, False, 1, 4.5),
    ("PROD-BERRY", "produce", 2, 2, 5.8, 3.4, 0.006, True, False, 1, 5.0),
    ("PROD-GREENS", "produce", 3, 3, 3.5, 1.9, 0.010, True, False, 1, 6.0),
    ("PROD-BANANA", "produce", 4, 3, 2.6, 1.3, 0.010, False, True, 2, 9.0),
    ("BAKE-BREAD", "bakery", 2, 2, 3.6, 1.8, 0.014, False, True, 2, 8.0),
    ("BAKE-CROISSANT", "bakery", 3, 3, 4.2, 2.2, 0.010, False, False, 1, 5.0),
    ("BAKE-BUN", "bakery", 4, 3, 3.0, 1.5, 0.009, False, False, 2, 6.0),
    ("PANT-EGGS", "pantry", 7, 6, 5.2, 3.0, 0.011, True, False, 2, 6.5),
    ("PANT-SAUCE", "pantry", 14, 12, 4.8, 2.3, 0.005, False, False, 1, 3.5),
    ("PANT-PASTA", "pantry", 21, 18, 3.9, 1.8, 0.008, False, False, 2, 4.0),
)
_CF = DEFAULT_CARDBOARD_FLAGS
_PRESETS_CFG: Final[dict[str, dict[str, Any]]] = {
    "calm": {"lost_basket_mult": 0.6, "sub_prob": 0.35, "audit_budget_skus": 2,
             "non_fifo_share": 0.15, "markdown_elasticity": 1.8, "phantom_rate": 0.04,
             "false_flag_rate": 0.05},
    "monsoon_double_whammy": {"rain_surge_mult": 1.9, "rain_days": (7, 8, 9, 10, 18, 19, 20),
                              "short_ship_min": 0.45, "mw_supply_ratio": 0.72,
                              "lost_basket_mult": 1.0, "sub_prob": 0.35, "audit_budget_skus": 2,
                              "non_fifo_share": 0.20, "markdown_elasticity": 1.6,
                              "phantom_rate": 0.05,
                              "cardboard_flags": (*_CF, "monsoon_short_ship_shock")},
    "persistent_phantom": {"phantom_rate": 0.25, "shrinkage_per_day": 0.03,
                           "false_flag_rate": 0.12, "audit_budget_skus": 4,
                           "walk_cost_per_sku": 10.0, "lost_basket_mult": 0.8,
                           "sub_prob": 0.25, "non_fifo_share": 0.15,
                           "cardboard_flags": (*_CF, "persistent_phantom_no_self_heal")},
    "mw_rationing": {"mw_supply_ratio": 0.58, "short_ship_min": 0.60, "lost_basket_mult": 1.2,
                     "sub_prob": 0.30, "audit_budget_skus": 2, "non_fifo_share": 0.15,
                     "cardboard_flags": (*_CF, "tight_mw_supply_rationing")},
    "markdown_cannibalization": {"markdown_elasticity": 0.5, "non_fifo_share": 0.35,
                                 "sub_prob": 0.30, "lost_basket_mult": 0.5, "audit_budget_skus": 1,
                                 "cardboard_flags": (*_CF, "weak_elasticity_cannibalization")},
    "chiller_cap": {"chiller_cap_m3": 0.45, "truck_cap_m3": 0.90, "rider_cap_units": 120.0,
                    "mw_supply_ratio": 0.90, "lost_basket_mult": 1.0, "sub_prob": 0.35,
                    "audit_budget_skus": 2, "non_fifo_share": 0.15,
                    "cardboard_flags": (*_CF, "tight_chiller_truck_rider_caps")},
}


def canon_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def save_checkpoint(state: Mapping[str, Any], path: str | Path) -> Path:
    """Atomically write checkpoint JSON via temp file + rename in target directory."""
    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=dest.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(canon_json(dict(state)) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, dest)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return dest


def load_checkpoint(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Checkpoint JSON must be an object")
    return data


def _ro(a: npt.NDArray[Any]) -> npt.NDArray[Any]:
    a.setflags(write=False)
    return a


class ConservationError(RuntimeError):
    """Raised on any integer mass or cash-ledger conservation discrepancy."""


def check_conserved(
    w: DarkStoreWorld, st: dict[str, Any], mw: I64, sa: I64, pl: I64, eps: float = 1e-6
) -> None:
    cnt, sc = st["cnt"], st["sc"]
    lhs, rhs = int(cnt["init"] + cnt["sup"]), int(
        mw.sum() + sa.sum() + pl.sum() + cnt["sold"] + cnt["shr"] + cnt["exp"] + cnt["mw_exp"]
    )
    if lhs != rhs:
        raise ConservationError(f"Mass mismatch day={st['next_day']}: {lhs} != {rhs}")
    end_inv = float(((mw.sum(1) + sa.sum((0, 2)) + pl.sum((0, 2))) * w.unit_cost).sum())
    if abs(float(sc["proc"]) - float(sc["cogs"] + sc["spoil"] + end_inv - st["open_inv"])) > eps:
        raise ConservationError(f"Cash mismatch day={st['next_day']}")


def _digest_world(cfg: DarkStoreConfig, arrays: dict[str, npt.NDArray[Any]]) -> str:
    h = hashlib.sha256(canon_json(dataclasses.asdict(cfg)).encode())
    for key in sorted(arrays):
        h.update(key.encode("ascii"))
        h.update(np.ascontiguousarray(arrays[key]).tobytes())
    return h.hexdigest()


def make_darkstore_world(
    cfg: DarkStoreConfig | None = None, *, preset: str = "calm"
) -> DarkStoreWorld:
    """Generate a deterministic dark-store simulation world for a named preset."""
    if preset not in _PRESETS_CFG:
        raise ValueError(f"Unknown preset {preset!r}; expected one of {PRESETS}")
    c = DarkStoreConfig(**_PRESETS_CFG[preset]) if cfg is None else cfg
    rng = np.random.Generator(np.random.PCG64(c.seed))
    sn, kn, tn = c.n_stores, c.n_skus, c.horizon_days + c.drain_days
    rows = [_CATALOG[i % len(_CATALOG)] for i in range(kn)]
    sku_ids = tuple(
        r[0] if i < len(_CATALOG) else f"{r[0]}-{i // len(_CATALOG)}" for i, r in enumerate(rows)
    )
    aisles = tuple(r[1] for r in rows)
    sub = np.full(kn, -1, dtype=np.int64)
    by_a: dict[str, list[int]] = {}
    for idx, a in enumerate(aisles):
        by_a.setdefault(a, []).append(idx)
    for m in by_a.values():
        for pos, idx in enumerate(m):
            if len(m) > 1:
                sub[idx] = m[(pos + 1) % len(m)]
    promo = rng.random((sn, kn, tn)) < 0.15
    hol = np.broadcast_to(
        np.array([(t % 7) in (5, 6) for t in range(tn)], np.bool_)[None, None, :], (sn, kn, tn)
    ).copy()
    rain = np.ones((sn, tn), dtype=np.float64)
    for rd in c.rain_days:
        if 0 <= rd < tn:
            rain[:, rd] = c.rain_surge_mult
    iz = np.zeros((sn, kn), dtype=np.bool_)
    if c.false_flag_rate > 0.0 and sn * kn >= 4:
        for flat in rng.choice(sn * kn, size=min(max(1, round(sn * kn * 0.04)), sn * kn - 1),
                               replace=False):
            iz[int(flat) // kn, int(flat) % kn] = True
    dow = np.array([0.92, 0.90, 0.95, 1.00, 1.10, 1.18, 1.08], dtype=np.float64)
    base_d = np.array([r[10] for r in rows], dtype=np.float64)
    mean_d = (rng.uniform(0.75, 1.30, (sn, 1))[:, :, None] * base_d[None, :, None]
              * dow[np.arange(tn) % 7][None, None, :] * np.where(promo, 1.55, 1.0)
              * np.where(hol, 1.25, 1.0) * rain[:, None, :])
    lam = rng.gamma(6.0, np.maximum(np.where(iz[:, :, None], 0.0, mean_d), 1e-12) / 6.0)
    demand = rng.poisson(np.where(iz[:, :, None], 0.0, lam)).astype(np.int64)
    sup = np.ones((kn, tn), dtype=np.float64)
    if c.short_ship_min < 1.0:
        draws = rng.uniform(c.short_ship_min, 1.0, (kn, tn))
        sup = np.where(rng.random((kn, tn)) < 0.35, draws, 1.0)
        for rd in c.rain_days:
            if 0 <= rd < tn:
                sup[:, rd] = np.minimum(sup[:, rd], c.short_ship_min + 0.15)
    arrays: dict[str, npt.NDArray[Any]] = {
        "shelf_life_days": _ro(np.array([r[2] for r in rows], np.int64)),
        "receipt_life_days": _ro(np.array([min(r[2], r[3]) for r in rows], np.int64)),
        "unit_price": _ro(np.array([r[4] for r in rows], np.float64)),
        "unit_cost": _ro(np.array([r[5] for r in rows], np.float64)),
        "unit_m3": _ro(np.array([r[6] for r in rows], np.float64)),
        "is_chilled": _ro(np.array([r[7] for r in rows], np.bool_)),
        "is_anchor": _ro(np.array([r[8] for r in rows], np.bool_)),
        "case_pack": _ro(np.array([r[9] for r in rows], np.int64)),
        "sub_partner_idx": _ro(sub), "intentional_zero_mask": _ro(iz), "true_demand": _ro(demand),
        "promo": _ro(promo), "holiday": _ro(hol), "rain_mult": _ro(rain),
        "supplier_fill_frac": _ro(sup), "short_receipt_life_mask": _ro(
            rng.random((kn, tn)) < (0.20 if c.short_ship_min < 1 else 0.05)),
    }
    return DarkStoreWorld(c, sku_ids, aisles, cardboard_flags=c.cardboard_flags,
                          license_tier="synthetic", world_digest=_digest_world(c, arrays), **arrays)


def init_sim_state(w: DarkStoreWorld, policy_name: str) -> dict[str, Any]:
    """Initialize JSON-serializable mass/cash-conserved simulator state for ``w``."""
    c, sn, kn = w.config, w.config.n_stores, w.config.n_skus
    tn, ma = c.horizon_days + c.drain_days, int(w.shelf_life_days.max())
    mw, sa = np.zeros((kn, ma), np.int64), np.zeros((sn, kn, ma), np.int64)
    sku_m = np.maximum(1.0, w.true_demand[:, :, : c.horizon_days].mean(axis=(0, 2)))
    for k in range(kn):
        mw[k, min(ma - 1, max(0, int(w.receipt_life_days[k]) - 1))] = max(
            1, round(float(sku_m[k]) * sn * 2.5 * c.mw_supply_ratio))
    for s in range(sn):
        uc = 0.0
        for k in range(kn):
            if not bool(w.intentional_zero_mask[s, k]):
                q = max(1, round(float(sku_m[k]) * 1.4))
                if bool(w.is_chilled[k]):
                    q = min(q, int(max(0.0, c.chiller_cap_m3 - uc) // float(w.unit_m3[k])))
                    uc += q * float(w.unit_m3[k])
                sa[s, k, min(ma - 1, max(0, int(w.receipt_life_days[k]) - 1))] = q
    sb = hashlib.sha256(f"{w.world_digest}:sim".encode()).digest()[:8]
    rng = np.random.Generator(np.random.PCG64(int.from_bytes(sb, "big")))
    ph = np.full((sn, kn), -1, np.int64)
    if c.phantom_rate > 0.0:
        for s in range(sn):
            for k in range(kn):
                if not bool(w.intentional_zero_mask[s, k]) and rng.random() < c.phantom_rate:
                    ph[s, k] = int(rng.integers(2, min(5, max(3, c.horizon_days))))
    cnt = dict.fromkeys(("init", "sup", "sold", "shr", "exp", "mw_exp", "dem", "lb_u",
                         "ph", "viol"), 0)
    cnt["init"] = int(mw.sum() + sa.sum())
    return {"world_digest": w.world_digest, "policy_name": policy_name, "next_day": 0,
            "mw_age": mw.tolist(), "store_age": sa.tolist(), "book_age": sa.copy().tolist(),
            "pipeline": np.zeros((sn, kn, ma), np.int64).tolist(),
            "sales_h": np.zeros((sn, kn, tn), np.int64).tolist(),
            "flags_h": np.zeros((sn, kn, tn), np.bool_).tolist(),
            "exp_zero": np.zeros((sn, kn), np.bool_).tolist(), "ph_day": ph.tolist(),
            "rng_state": rng.bit_generator.state, "sku_base": [float(x) for x in sku_m],
            "open_inv": float(((mw.sum(1) + sa.sum((0, 2))) * w.unit_cost).sum()),
            "sc": dict.fromkeys(("proc", "rev", "cogs", "spoil", "hold", "lb", "walk", "xfer",
                                 "mw_sp", "mw_hd", "mins"), 0.0),
            "sp": {k: [0.0] * sn for k in ("rev", "cogs", "spoil", "hold", "lb", "walk", "xfer")},
            "cnt": cnt}
