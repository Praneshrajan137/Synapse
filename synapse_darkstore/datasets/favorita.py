"""Shared MultiStorePanel contract and Corporación Favorita causal loader."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import os
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
LicenseTier = Literal["cc_by_4", "benchmark_only", "synthetic"]

SKIPPED_NO_CREDENTIALS: Final[str] = "SKIPPED_NO_CREDENTIALS"
FAVORITA_ENV_VAR: Final[str] = "FAVORITA_DATA_DIR"
FAVORITA_PERISHABLE_WEIGHT: Final[float] = 1.25
FAVORITA_FILES: Final[tuple[str, ...]] = (
    "train.csv", "items.csv", "stores.csv", "holidays_events.csv"
)
_HEX64: Final[re.Pattern[str]] = re.compile(r"^[0-9a-f]{64}$")
_VALID_TIERS: Final[frozenset[str]] = frozenset({"cc_by_4", "benchmark_only", "synthetic"})


class DatasetSkippedError(RuntimeError):
    """Raised when a credentialed external benchmark directory is absent."""

    def __init__(self, dataset: str, reason: str = "data directory not configured") -> None:
        self.dataset, self.reason = dataset, reason
        super().__init__(f"{SKIPPED_NO_CREDENTIALS}: {dataset} ({reason})")


@dataclasses.dataclass(frozen=True)
class MultiStorePanel:
    """Unified daily `(S, I, T)` panel for cross-dataset forecasting benchmarks."""

    sales: F64
    promo: BoolArr
    holiday: BoolArr
    price: F64
    perishable: BoolArr
    stockout_flag: BoolArr | None
    store_ids: tuple[str, ...]
    item_ids: tuple[str, ...]
    categories: tuple[str, ...]
    dates: tuple[str, ...]
    is_synthetic: bool
    license_tier: LicenseTier
    source_sha256: str

    def __post_init__(self) -> None:
        if self.sales.ndim != 3 or not np.all(np.isfinite(self.sales)) or bool(
            (self.sales < 0.0).any()
        ):
            raise ValueError(f"sales must be finite >=0 3D (S,I,T), got {self.sales.shape}")
        n_s, n_i, n_t = self.sales.shape
        if self.promo.shape != (n_s, n_i, n_t) or self.promo.dtype != np.bool_:
            raise ValueError("promo must be bool array with shape (S, I, T)")
        if self.holiday.dtype != np.bool_ or self.holiday.shape not in {(n_t,), (n_s, n_t)}:
            raise ValueError("holiday must be bool array with shape (T,) or (S, T)")
        if self.price.shape != (n_s, n_i, n_t) or bool(np.isinf(self.price).any()) or bool(
            (self.price[np.isfinite(self.price)] < 0.0).any()
        ):
            raise ValueError("price must be (S, I, T) non-negative or NaN (no inf)")
        if self.perishable.shape != (n_i,) or self.perishable.dtype != np.bool_:
            raise ValueError("perishable must be bool array with shape (I,)")
        if self.stockout_flag is not None and (
            self.stockout_flag.shape != (n_s, n_i, n_t) or self.stockout_flag.dtype != np.bool_
        ):
            raise ValueError("stockout_flag must be None or bool array with shape (S, I, T)")
        lens = (len(self.store_ids), len(self.item_ids), len(self.categories), len(self.dates))
        if lens != (n_s, n_i, n_i, n_t) or self.license_tier not in _VALID_TIERS:
            raise ValueError("id/date lengths must match (S,I,I,T) and license_tier must be valid")
        if self.is_synthetic != (self.license_tier == "synthetic"):
            raise ValueError("is_synthetic must agree with license_tier == 'synthetic'")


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
    if (actual := compute_sha256(path)) != expected:
        raise ValueError(f"SHA-256 mismatch for {path.name}: expected {expected}, got {actual}")
    return actual

def safe_resolve_file(root: Path, filename: str) -> Path:
    if "\x00" in filename or Path(filename).is_absolute() or ".." in Path(filename).parts:
        raise ValueError(f"unsafe path traversal filename: {filename!r}")
    root_res, target = root.resolve(), (root.resolve() / filename).resolve()
    if root_res not in target.parents:
        raise ValueError(f"path escapes data_dir: {filename!r}")
    return target

def resolve_data_dir(dataset: str, data_dir: Path | str | None, env_var: str) -> Path:
    raw = str(data_dir) if data_dir is not None else os.environ.get(env_var, "")
    if not raw.strip():
        raise DatasetSkippedError(dataset, f"{env_var} unset and data_dir omitted")
    path = Path(raw).expanduser()
    if not path.is_dir():
        raise DatasetSkippedError(dataset, f"directory not found: {path}")
    return path


def verify_and_digest_files(
    root: Path, required: Sequence[str], primary_file: str,
    expected_sha256: Mapping[str, str] | str | None,
) -> tuple[dict[str, Path], str]:
    paths: dict[str, Path] = {}
    for fname in required:
        if not (p := safe_resolve_file(root, fname)).is_file():
            raise FileNotFoundError(f"required file missing: {p}")
        paths[fname] = p
    if isinstance(expected_sha256, str):
        verify_sha256(paths[primary_file], expected_sha256)
    elif expected_sha256 is not None:
        for fname, digest in expected_sha256.items():
            if not (target := safe_resolve_file(root, fname)).is_file():
                raise FileNotFoundError(f"digest target missing: {target}")
            verify_sha256(target, digest)
    agg = hashlib.sha256()
    for fname in sorted(paths):
        agg.update(f"{fname}:{compute_sha256(paths[fname])}\n".encode("ascii"))
    return paths, agg.hexdigest()

def parse_bool_series(series: pd.Series[Any]) -> BoolArr:
    return np.asarray(series.fillna(False).map(
        lambda v: bool(v) if isinstance(v, (bool, np.bool_))
        else bool(v != 0) if isinstance(v, (int, float, np.number))
        else str(v).strip().lower() in {"true", "1", "yes", "y"}
    ), dtype=np.bool_)

def _build_favorita_holidays(
    hol_df: pd.DataFrame, dates: list[str], store_df: pd.DataFrame
) -> BoolArr:
    hol = np.zeros((len(store_df), len(dates)), dtype=bool)
    date_idx = {d: idx for idx, d in enumerate(dates)}
    states = store_df["state"].astype(str).to_numpy()
    cities = store_df["city"].astype(str).to_numpy()
    transferred = parse_bool_series(hol_df["transferred"])
    for row_i in range(len(hol_df)):
        row = hol_df.iloc[row_i]
        t = date_idx.get(str(row["date"]).strip()[:10])
        if transferred[row_i] or t is None or str(row["type"]).strip() == "Work Day":
            continue
        loc, name = str(row["locale"]).strip(), str(row["locale_name"]).strip()
        if loc == "National":
            hol[:, t] = True
        elif loc == "Regional":
            hol[states == name, t] = True
        elif loc == "Local":
            hol[cities == name, t] = True
    return hol

def load_favorita(
    data_dir: Path | str | None = None, *,
    expected_sha256: Mapping[str, str] | str | None = None,
    max_stores: int | None = None, max_items: int | None = None, max_days: int | None = None,
) -> MultiStorePanel:
    """Load Corporación Favorita CSVs causally (license_tier='benchmark_only')."""
    root = resolve_data_dir("favorita", data_dir, FAVORITA_ENV_VAR)
    paths, digest = verify_and_digest_files(root, FAVORITA_FILES, "train.csv", expected_sha256)
    items = pd.read_csv(paths["items.csv"]).sort_values("item_nbr").head(max_items)
    stores = pd.read_csv(paths["stores.csv"]).sort_values("store_nbr").head(max_stores)
    items, stores = items.reset_index(drop=True), stores.reset_index(drop=True)
    hol_df = pd.read_csv(paths["holidays_events.csv"])
    s_vals = stores["store_nbr"].astype(str).tolist()
    i_vals = items["item_nbr"].astype(str).tolist()
    s_map = {s: idx for idx, s in enumerate(s_vals)}
    i_map = {i: idx for idx, i in enumerate(i_vals)}
    cols = ["date", "store_nbr", "item_nbr", "unit_sales", "onpromotion"]
    chunks: list[pd.DataFrame] = []
    for ch in pd.read_csv(paths["train.csv"], chunksize=250_000, low_memory=False):
        ch["store_nbr"] = ch["store_nbr"].astype(str)
        ch["item_nbr"] = ch["item_nbr"].astype(str)
        sub = ch[ch["store_nbr"].isin(s_map) & ch["item_nbr"].isin(i_map)]
        if not sub.empty:
            chunks.append(sub[cols].assign(date=sub["date"].astype(str).str[:10]))
    if not chunks:
        raise ValueError("train.csv contains zero matching (store_nbr, item_nbr) rows")
    df = pd.concat(chunks, ignore_index=True)
    dates = sorted(df["date"].unique().tolist())[:max_days]
    t_map = {d: idx for idx, d in enumerate(dates)}
    df = df[df["date"].isin(t_map)].reset_index(drop=True)
    n_s, n_i, n_t = len(s_vals), len(i_vals), len(dates)
    sales = np.zeros((n_s, n_i, n_t), dtype=np.float64)
    promo = np.zeros((n_s, n_i, n_t), dtype=np.bool_)
    si = df["store_nbr"].map(s_map).to_numpy(int)
    ii, ti = df["item_nbr"].map(i_map).to_numpy(int), df["date"].map(t_map).to_numpy(int)
    np.add.at(sales, (si, ii, ti), np.maximum(0.0, df["unit_sales"].fillna(0.0).to_numpy(float)))
    np.logical_or.at(promo, (si, ii, ti), parse_bool_series(df["onpromotion"]))
    return MultiStorePanel(
        sales=sales, promo=promo, holiday=_build_favorita_holidays(hol_df, dates, stores),
        price=np.full((n_s, n_i, n_t), np.nan, dtype=np.float64),
        perishable=parse_bool_series(items["perishable"]), stockout_flag=None,
        store_ids=tuple(s_vals), item_ids=tuple(i_vals),
        categories=tuple(items["family"].astype(str).tolist()), dates=tuple(dates),
        is_synthetic=False, license_tier="benchmark_only", source_sha256=digest,
    )

def make_synthetic_favorita(
    n_stores: int = 3, n_items: int = 6, n_days: int = 45, *, seed: int = 20261231
) -> MultiStorePanel:
    """Deterministic tiny Favorita-shaped panel for unit tests only."""
    rng = np.random.default_rng(seed)
    dates = tuple(pd.date_range("2024-01-01", periods=n_days, freq="D").strftime("%Y-%m-%d"))
    perishable = np.array([i % 2 == 0 for i in range(n_items)], dtype=np.bool_)
    promo = rng.random((n_stores, n_items, n_days)) < 0.2
    holiday = np.zeros((n_stores, n_days), dtype=np.bool_)
    holiday[:, 6::7] = True
    dow = np.array([pd.Timestamp(d).dayofweek for d in dates])
    base = 5.0 + 2.0 * np.arange(n_items)[None, :, None] + np.arange(n_stores)[:, None, None]
    lift = np.where(promo, 1.45, 1.0) * np.where(holiday[:, None, :], 1.30, 1.0)
    lam = np.maximum(0.5, base * lift * (1.0 + 0.15 * np.sin(2.0 * np.pi * dow / 7.0)))
    return MultiStorePanel(
        sales=rng.poisson(lam).astype(np.float64), promo=promo, holiday=holiday,
        price=np.full((n_stores, n_items, n_days), np.nan, dtype=np.float64),
        perishable=perishable, stockout_flag=None,
        store_ids=tuple(f"F_S{s}" for s in range(n_stores)),
        item_ids=tuple(f"F_I{i}" for i in range(n_items)),
        categories=tuple("PRODUCE" if p else "GROCERY" for p in perishable),
        dates=dates, is_synthetic=True, license_tier="synthetic", source_sha256="synthetic",
    )


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Validate local Corporación Favorita directory.")
    p.add_argument("--data-dir", type=Path, default=None)
    p.add_argument("--expected-sha256", type=str, default=None)
    args = p.parse_args(argv)
    try:
        panel = load_favorita(args.data_dir, expected_sha256=args.expected_sha256)
    except DatasetSkippedError as exc:
        print(str(exc))
        return 3
    print(f"LOADED favorita: shape={panel.sales.shape} sha256={panel.source_sha256[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
