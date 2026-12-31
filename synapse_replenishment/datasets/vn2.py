"""VN2 Inventory Planning Challenge loader, SHA-256 verifier, synthetic generator, and CLI.

License (AMBER, ``docs/replenishment_v2_licenses.md``): no redistribution license for raw VN2 CSVs.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import re
import tarfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
VN2_LEAD_TIME_WEEKS: Final[int] = 2
VN2_HOLD_COST: Final[float] = 0.2
VN2_LOST_SALE_COST: Final[float] = 1.0
_HEX64: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")


@dataclasses.dataclass(frozen=True)
class VN2Dataset:
    """Typed weekly store-SKU panel for VN2-shaped lost-sales replay."""

    sales: F64
    on_hand: F64
    stockout_flag: BoolArr
    in_transit: F64
    sku_id: tuple[str, ...]
    store_id: tuple[str, ...]
    week_index: tuple[int, ...]
    week_labels: tuple[str, ...]
    unit_hold_cost: float = VN2_HOLD_COST
    unit_lost_sale_cost: float = VN2_LOST_SALE_COST
    lead_time_weeks: int = VN2_LEAD_TIME_WEEKS
    is_synthetic: bool = False
    source_sha256: str = ""
    metadata: dict[str, str] = dataclasses.field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.sales.ndim != 2:
            raise ValueError(f"sales must be 2D, got {self.sales.shape}")
        n_s, n_w = self.sales.shape
        bad_shape = self.on_hand.shape != (n_s, n_w) or self.stockout_flag.shape != (n_s, n_w)
        if bad_shape or self.in_transit.shape != (n_s, self.lead_time_weeks):
            raise ValueError("on_hand/stockout_flag/in_transit shapes inconsistent with sales")
        if (len(self.sku_id), len(self.store_id)) != (n_s, n_s) or (
            len(self.week_index), len(self.week_labels)
        ) != (n_w, n_w):
            raise ValueError("id/week label lengths must match sales dimensions")
        if self.lead_time_weeks < 1 or self.unit_hold_cost < 0.0 or self.unit_lost_sale_cost <= 0.0:
            raise ValueError("invalid lead_time_weeks or cost parameters")

    @property
    def n_series(self) -> int:
        return int(self.sales.shape[0])

    @property
    def n_weeks(self) -> int:
        return int(self.sales.shape[1])

    def to_dataframe(self) -> pd.DataFrame:
        ns, nw = self.n_series, self.n_weeks
        return pd.DataFrame({
            "sku_id": np.repeat(np.asarray(self.sku_id, dtype=object), nw),
            "store_id": np.repeat(np.asarray(self.store_id, dtype=object), nw),
            "week_index": np.tile(np.asarray(self.week_index, dtype=np.int64), ns),
            "sales": self.sales.reshape(-1), "on_hand": self.on_hand.reshape(-1),
            "stockout_flag": self.stockout_flag.reshape(-1),
            "unit_hold_cost": np.full(ns * nw, self.unit_hold_cost),
            "unit_lost_sale_cost": np.full(ns * nw, self.unit_lost_sale_cost),
            "lead_time_weeks": np.full(ns * nw, self.lead_time_weeks, dtype=np.int64),
        })
def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()
def verify_sha256(path: Path, expected_sha256: str) -> str:
    expected = expected_sha256.strip().lower()
    if not _HEX64.match(expected):
        raise ValueError(f"expected_sha256 must be 64 hex chars, got {expected_sha256!r}")
    actual = compute_sha256(path)
    if actual != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}: expected {expected}, got {actual}")
    return actual
def _safe_extract(archive_path: Path, dest_dir: Path) -> None:
    root = dest_dir.resolve()
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path) as zf:
            for member in zf.namelist():
                tgt = (root / member).resolve()
                if root not in tgt.parents and tgt != root:
                    raise ValueError(f"unsafe zip path traversal entry: {member!r}")
            zf.extractall(root)
    elif tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path) as tf:
            for tm in tf.getmembers():
                tgt = (root / tm.name).resolve()
                if (root not in tgt.parents and tgt != root) or tm.issym() or tm.islnk():
                    raise ValueError(f"unsafe tar entry: {tm.name!r}")
            tf.extractall(root)


def download_vn2_archive(
    url: str, dest_dir: Path, *, expected_sha256: str,
    filename: str = "vn2_data.zip", timeout_s: int = 120,
) -> Path:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"VN2 download URL must use https://, got {url!r}")
    if not _HEX64.match(expected_sha256.strip().lower()):
        raise ValueError("expected_sha256 must be a valid 64-hex SHA-256 digest")
    dest_dir.mkdir(parents=True, exist_ok=True)
    final_path, tmp_path = dest_dir / filename, dest_dir / f".{filename}.tmp"
    req = urllib.request.Request(url, headers={"User-Agent": "synapse-vn2/1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp, tmp_path.open("wb") as out:
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        verify_sha256(tmp_path, expected_sha256)
        tmp_path.replace(final_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    _safe_extract(final_path, dest_dir)
    return final_path


def _find_csv(data_dir: Path, pattern: str) -> Path | None:
    hits = sorted(p for p in data_dir.rglob("*.csv") if pattern in p.name.lower())
    return hits[0] if hits else None


def _read_wide(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path).rename(columns=lambda c: str(c).strip())
    if {"store_id", "sku_id"}.issubset(df.columns):
        df = df.rename(columns={"store_id": "Store", "sku_id": "Product"})
    if not {"Store", "Product"}.issubset(df.columns):
        raise ValueError(f"{path.name}: expected (Store, Product) or (store_id, sku_id)")
    df["Store"], df["Product"] = df["Store"].astype(str), df["Product"].astype(str)
    if df.duplicated(subset=["Store", "Product"]).any():
        raise ValueError(f"{path.name}: duplicate (Store, Product) keys")
    return df.set_index(["Store", "Product"]).sort_index()


def _parse_bool(val: Any) -> bool:
    if isinstance(val, (bool, np.bool_)):
        return bool(val)
    if isinstance(val, (int, float, np.number)):
        return bool(val != 0)
    return str(val).strip().lower() in {"true", "1", "yes", "y"}


def load_vn2_from_dir(
    data_dir: Path, *, expected_sha256: Mapping[str, str] | None = None,
    lead_time_weeks: int = VN2_LEAD_TIME_WEEKS,
    unit_hold_cost: float = VN2_HOLD_COST, unit_lost_sale_cost: float = VN2_LOST_SALE_COST,
) -> VN2Dataset:
    sales_path = _find_csv(data_dir, "sales")
    if sales_path is None:
        raise FileNotFoundError(f"no *Sales*.csv found under {data_dir}")
    for fname, digest in (expected_sha256 or {}).items():
        verify_sha256(data_dir / fname, digest)
    sales_df = _read_wide(sales_path)
    cols = list(sales_df.columns)
    sales = sales_df[cols].to_numpy(dtype=np.float64)
    if not bool(np.all(np.isfinite(sales))) or bool((sales < 0.0).any()):
        raise ValueError(f"{sales_path.name}: sales must be finite and non-negative")
    ins_path = _find_csv(data_dir, "in stock") or _find_csv(data_dir, "instock")
    if ins_path is not None:
        ins_df = _read_wide(ins_path).reindex(sales_df.index, columns=cols)
        if ins_df.isna().any().any():
            raise ValueError(f"{ins_path.name}: missing (Store, Product, week) alignment")
        oos = ~np.array([[_parse_bool(v) for v in row] for row in ins_df.to_numpy()], dtype=bool)
    else:
        oos = np.zeros_like(sales, dtype=bool)
    on_hand, pipe = np.zeros_like(sales), np.zeros((sales.shape[0], lead_time_weeks))
    init_path = _find_csv(data_dir, "initial state") or _find_csv(data_dir, "initial_state")
    if init_path is not None:
        init_df = _read_wide(init_path).reindex(sales_df.index)
        if "Start Inventory" in init_df.columns:
            on_hand[:, 0] = np.maximum(0.0, init_df["Start Inventory"].fillna(0.0).to_numpy(float))
        for lag in range(lead_time_weeks):
            col = f"In Transit W+{lag + 1}"
            if col in init_df.columns:
                pipe[:, lag] = np.maximum(0.0, init_df[col].fillna(0.0).to_numpy(float))
    return VN2Dataset(
        sales=sales, on_hand=on_hand, stockout_flag=oos, in_transit=pipe,
        sku_id=tuple(str(i[1]) for i in sales_df.index),
        store_id=tuple(str(i[0]) for i in sales_df.index),
        week_index=tuple(range(len(cols))), week_labels=tuple(str(c) for c in cols),
        unit_hold_cost=unit_hold_cost, unit_lost_sale_cost=unit_lost_sale_cost,
        lead_time_weeks=lead_time_weeks, is_synthetic=False,
        source_sha256=compute_sha256(sales_path), metadata={"sales_file": sales_path.name},
    )


def make_synthetic_vn2(
    n_skus: int = 3, n_stores: int = 2, n_weeks: int = 32, *,
    seed: int = 20261231, stockout_prob: float = 0.15,
    lead_time_weeks: int = VN2_LEAD_TIME_WEEKS,
    unit_hold_cost: float = VN2_HOLD_COST, unit_lost_sale_cost: float = VN2_LOST_SALE_COST,
) -> VN2Dataset:
    rng, n_s = np.random.default_rng(seed), n_skus * n_stores
    sales, on_hand = np.zeros((n_s, n_weeks)), np.zeros((n_s, n_weeks))
    oos, skus, stores = np.zeros((n_s, n_weeks), dtype=bool), [], []
    t = np.arange(n_weeks, dtype=np.float64)
    for st in range(n_stores):
        for sk in range(n_skus):
            idx, base = st * n_skus + sk, 4.0 + 3.0 * sk + 1.5 * st
            lam = np.maximum(0.5, base * (1.0 + 0.35 * np.sin(2.0 * np.pi * t / 12.0 + sk)))
            dem = rng.poisson(lam).astype(float)
            flag = rng.random(n_weeks) < stockout_prob
            sales[idx] = np.where(flag, np.floor(dem * rng.uniform(0.0, 0.7, n_weeks)), dem)
            oos[idx], on_hand[idx, 0] = flag, max(0.0, round(base * 2.0))
            stores.append(f"S{st}")
            skus.append(f"P{sk}")
    return VN2Dataset(
        sales=sales, on_hand=on_hand, stockout_flag=oos,
        in_transit=np.zeros((n_s, lead_time_weeks)),
        sku_id=tuple(skus), store_id=tuple(stores), week_index=tuple(range(n_weeks)),
        week_labels=tuple(f"W{w:03d}" for w in range(n_weeks)), unit_hold_cost=unit_hold_cost,
        unit_lost_sale_cost=unit_lost_sale_cost, lead_time_weeks=lead_time_weeks,
        is_synthetic=True, source_sha256="synthetic", metadata={"generator": "make_synthetic_vn2"},
    )
def write_synthetic_vn2_csvs(dataset: VN2Dataset, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = pd.DataFrame({"Store": dataset.store_id, "Product": dataset.sku_id})
    cols = list(dataset.week_labels)
    init = {"Start Inventory": dataset.on_hand[:, 0]}
    for lag in range(dataset.lead_time_weeks):
        init[f"In Transit W+{lag + 1}"] = dataset.in_transit[:, lag]
    for name, frame in (
        ("Week 0 - Sales.csv", pd.DataFrame(dataset.sales, columns=cols)),
        ("Week 0 - In Stock.csv", pd.DataFrame(~dataset.stockout_flag, columns=cols)),
        ("Week 0 - Initial State.csv", pd.DataFrame(init)),
    ):
        pd.concat([idx, frame], axis=1).to_csv(out_dir / name, index=False)
    return out_dir
def main(argv: Sequence[str] | None = None) -> int:
    from synapse_replenishment.policies_global import evaluate_vn2_arms

    p = argparse.ArgumentParser(description="Evaluate replenishment arms on VN2 panel.")
    for flag, kw in (
        ("--data-dir", {"type": Path, "default": Path("data/vn2")}),
        ("--url", {"type": str, "default": None}),
        ("--expected-sha256", {"type": str, "default": None}),
        ("--output-dir", {"type": Path, "default": Path("artifacts/vn2_benchmark")}),
        ("--taus", {"type": str, "default": "0.38,0.50,0.65"}),
        ("--eval-weeks", {"type": int, "default": 12}),
        ("--resamples", {"type": int, "default": 1000}),
        ("--seed", {"type": int, "default": 20261231}),
        ("--synthetic-smoke", {"action": "store_true"}),
        ("--gbdt-backend", {"type": str, "default": "lightgbm"}),
    ):
        p.add_argument(flag, **kw)
    args = p.parse_args(argv)
    if args.synthetic_smoke:
        ds = make_synthetic_vn2(n_skus=3, n_stores=2, n_weeks=32, seed=args.seed)
    else:
        if args.url:
            if not args.expected_sha256:
                raise SystemExit("ERROR: --url requires --expected-sha256")
            download_vn2_archive(args.url, args.data_dir, expected_sha256=args.expected_sha256)
        ds = load_vn2_from_dir(args.data_dir)
    taus = tuple(float(tok.strip()) for tok in args.taus.split(",") if tok.strip())
    res = evaluate_vn2_arms(ds, taus=taus, eval_weeks=args.eval_weeks, seed=args.seed,
                            resamples=args.resamples, gbdt_backend=args.gbdt_backend)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.md").write_text(res["table_markdown"], encoding="utf-8")
    (args.output_dir / "results.json").write_text(
        json.dumps(res["json_summary"], indent=2, sort_keys=True), encoding="utf-8"
    )
    pd.DataFrame(res["csv_rows"]).to_csv(args.output_dir / "store_metrics.csv", index=False)
    print(res["table_markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
