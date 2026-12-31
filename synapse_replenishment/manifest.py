"""Dataset manifest, pinned FreshRetailNet-50K download/verify, and causal cohort loading.

Weather columns are never read. Cohort eligibility uses strictly train days ``[0, train_days)``.
"""

from __future__ import annotations

import dataclasses
import hashlib
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.compute as pc  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]
import yaml

from synapse_kernel.release.integrity import canonical_sha256

if TYPE_CHECKING:
    from collections.abc import Sequence

HOURS_PER_DAY: Final[int] = 24
PINNED_REVISION: Final[str] = "c374e85975c82816c495acfa904cc55ab14a47d3"
PINNED_SHA256: Final[dict[str, str]] = {
    "train.parquet": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
    "eval.parquet": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
}
UNIT: Final[float] = 0.1
ATTRIBUTION: Final[str] = (
    f"FreshRetailNet-50K (arXiv:2505.16319; rev {PINNED_REVISION}), CC BY 4.0."
)
HF_RESOLVE_TEMPLATE: Final[str] = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/resolve/{revision}/data/{name}"
)
_CHUNK_BYTES: Final[int] = 1 << 20
FORBIDDEN_WEATHER_COLUMNS: Final[frozenset[str]] = frozenset(
    {"precpt", "avg_temperature", "avg_humidity", "avg_wind_level"}
)
ALLOWED_PARQUET_COLUMNS: Final[tuple[str, ...]] = (
    "store_id",
    "product_id",
    "first_category_id",
    "dt",
    "hours_sale",
    "hours_stock_status",
    "discount",
    "holiday_flag",
    "activity_flag",
)


def _req_int(val: object, name: str, lo: int, hi: int | None = None) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < lo:
        raise ValueError(f"{name}={val!r} must be int >= {lo}")
    if hi is not None and val > hi:
        raise ValueError(f"{name}={val!r} must be int <= {hi}")
    return val


def _freeze(arr: np.ndarray[Any, Any], dtype: Any) -> np.ndarray[Any, Any]:
    out = np.ascontiguousarray(arr, dtype=dtype).copy()
    out.setflags(write=False)
    return out


@dataclasses.dataclass(frozen=True)
class SupplierSpec:
    """Supplier delivery schedule and lead time (matches ``synapse_kernel.release.world``)."""

    name: str
    delivery_hours: tuple[int, ...]
    lead_time_hours: int

    def __post_init__(self) -> None:
        hs = tuple(self.delivery_hours)
        if not self.name.strip() or not hs or list(hs) != sorted(set(hs)):
            raise ValueError(f"invalid supplier spec {self.name!r} {hs}")
        for h in hs:
            _req_int(h, f"{self.name}.delivery_hours", 0, HOURS_PER_DAY - 1)
        _req_int(self.lead_time_hours, f"{self.name}.lead_time_hours", 1)
        object.__setattr__(self, "delivery_hours", hs)

    @property
    def cutoff_hours(self) -> tuple[int, ...]:
        return tuple(sorted((h - self.lead_time_hours) % 24 for h in self.delivery_hours))

    @property
    def review_hours(self) -> int:
        hs = self.delivery_hours
        return max((hs[(k + 1) % len(hs)] - hs[k]) % 24 or 24 for k in range(len(hs)))


@dataclasses.dataclass(frozen=True)
class StoreAssumptions:
    """Store-level economic, assortment, and packaging assumptions."""

    suppliers: tuple[SupplierSpec, ...]
    shelf_life_hours_grid: tuple[int, ...]
    price: float = 1.0
    margin: float = 0.38
    beyond: float = 0.0
    carrying: float = 0.25
    case_pack: int = 1

    def __post_init__(self) -> None:
        sups, grid = tuple(self.suppliers), tuple(self.shelf_life_hours_grid)
        if not sups or len({s.name for s in sups}) != len(sups) or not grid:
            raise ValueError("suppliers/shelf_life_hours_grid invalid")
        for life in grid:
            _req_int(life, "shelf_life_hours_grid", 12)
        if not (np.isfinite(self.price) and self.price > 0.0):
            raise ValueError(f"invalid price {self.price!r}")
        if not (np.isfinite(self.margin) and 0.0 <= self.margin < 1.0):
            raise ValueError(f"invalid margin {self.margin!r}")
        if not (np.isfinite(self.beyond) and self.beyond >= 0.0):
            raise ValueError(f"invalid beyond {self.beyond!r}")
        if not (np.isfinite(self.carrying) and self.carrying >= 0.0):
            raise ValueError(f"invalid carrying {self.carrying!r}")
        _req_int(self.case_pack, "case_pack", 1)
        object.__setattr__(self, "suppliers", sups)
        object.__setattr__(self, "shelf_life_hours_grid", grid)


@dataclasses.dataclass(frozen=True)
class SplitBoundaries:
    """Day-index boundaries partitioning ``[0, total_days)`` into train, val, and eval."""

    train_start: int
    fit_start: int
    val_start: int
    eval_start: int
    total_days: int

    def __post_init__(self) -> None:
        _req_int(self.train_start, "train_start", 0)
        _req_int(self.fit_start, "fit_start", self.train_start)
        _req_int(self.val_start, "val_start", self.fit_start + 1)
        _req_int(self.eval_start, "eval_start", self.val_start + 1)
        _req_int(self.total_days, "total_days", self.eval_start + 1)


@dataclasses.dataclass(frozen=True)
class CohortData:
    """Immutable rectangular multi-store panel loaded without weather columns."""

    store_ids: npt.NDArray[np.int64]
    product_ids: npt.NDArray[np.int64]
    category_ids: npt.NDArray[np.int64]
    dates: npt.NDArray[np.str_]
    dow: npt.NDArray[np.int64]
    hours_sale_units: npt.NDArray[np.float64]
    oos: npt.NDArray[np.bool_]
    discount: npt.NDArray[np.float64]
    holiday_flag: npt.NDArray[np.int64]
    activity_flag: npt.NDArray[np.int64]
    splits: SplitBoundaries
    source_kind: str
    source_sha256: dict[str, str]

    def __post_init__(self) -> None:
        s_id, p_id = _freeze(self.store_ids, np.int64), _freeze(self.product_ids, np.int64)
        c_id, dates = _freeze(self.category_ids, np.int64), _freeze(self.dates, np.str_)
        dow, sales = _freeze(self.dow, np.int64), _freeze(self.hours_sale_units, np.float64)
        oos, disc = _freeze(self.oos, np.bool_), _freeze(self.discount, np.float64)
        hol, act = _freeze(self.holiday_flag, np.int64), _freeze(self.activity_flag, np.int64)
        ns, nd = s_id.shape[0], dow.shape[0]
        if s_id.ndim != 1 or ns == 0 or p_id.shape != (ns,) or c_id.shape != (ns,):
            raise ValueError("store/product/category id shape mismatch")
        if dates.shape != (nd,) or nd != self.splits.total_days or np.any((dow < 0) | (dow > 6)):
            raise ValueError("dates/dow mismatch")
        if sales.shape != (ns, nd, 24) or oos.shape != (ns, nd, 24):
            raise ValueError("hours_sale_units/oos shape mismatch")
        if disc.shape != (ns, nd) or hol.shape != (ns, nd) or act.shape != (ns, nd):
            raise ValueError("covariate shape mismatch")
        if not (np.all(np.isfinite(sales)) and np.all(np.isfinite(disc))):
            raise ValueError("hours_sale_units and discount must be finite")
        pairs = (
            ("store_ids", s_id),
            ("product_ids", p_id),
            ("category_ids", c_id),
            ("dates", dates),
            ("dow", dow),
            ("hours_sale_units", sales),
            ("oos", oos),
            ("discount", disc),
            ("holiday_flag", hol),
            ("activity_flag", act),
            ("source_sha256", dict(self.source_sha256)),
        )
        for k, v in pairs:
            object.__setattr__(self, k, v)

    @property
    def n_series(self) -> int:
        return int(self.store_ids.shape[0])

    @property
    def n_days(self) -> int:
        return int(self.dow.shape[0])


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK_BYTES), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha256(path: Path, expected: str | None = None) -> str:
    actual = compute_sha256(Path(path))
    want = expected if expected is not None else PINNED_SHA256.get(Path(path).name)
    if want is not None and actual != want:
        raise ValueError(f"SHA-256 mismatch for {path}: expected {want}, got {actual}")
    return actual


def download_freshretailnet(
    dest_dir: Path,
    *,
    revision: str = PINNED_REVISION,
    files: Sequence[str] = ("train.parquet", "eval.parquet"),
) -> dict[str, Path]:
    """Download pinned FreshRetailNet-50K parquet files atomically and verify SHA-256."""
    target = Path(dest_dir)
    target.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    for name in files:
        if name not in PINNED_SHA256:
            raise ValueError(f"Unknown FreshRetailNet file {name!r}")
        dest, exp = target / name, (PINNED_SHA256[name] if revision == PINNED_REVISION else None)
        if dest.exists():
            verify_sha256(dest, expected=exp)
        else:
            tmp, h = dest.with_name(f".{name}.tmp"), hashlib.sha256()
            url = HF_RESOLVE_TEMPLATE.format(revision=revision, name=name)
            req = urllib.request.Request(url, headers={"User-Agent": "synapse-replenishment/1"})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as fh:
                    for chunk in iter(lambda: resp.read(_CHUNK_BYTES), b""):
                        fh.write(chunk)
                        h.update(chunk)
            except (urllib.error.URLError, TimeoutError, OSError):
                tmp.unlink(missing_ok=True)
                raise
            if exp is not None and h.hexdigest() != exp:
                tmp.unlink(missing_ok=True)
                raise ValueError(f"Downloaded {name} SHA-256 mismatch")
            os.replace(tmp, dest)
        out[name] = dest
    return out


def load_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Config at {path} must be a YAML mapping")
    return raw


def assert_holdout_access_allowed(
    filename: str,
    *,
    allow_holdout_eval: bool = False,
    prereg_manifest_path: Path | None = None,
    expected_prereg_sha256: str | None = None,
) -> str | None:
    """Refuse ``eval.parquet`` without ``allow_holdout_eval=True`` and verified prereg SHA-256."""
    if Path(filename).name != "eval.parquet":
        return None
    if not allow_holdout_eval or prereg_manifest_path is None or not expected_prereg_sha256:
        raise PermissionError("eval.parquet requires allow_holdout_eval + verified prereg SHA-256")
    if not Path(prereg_manifest_path).is_file():
        raise FileNotFoundError(f"Pre-registration manifest not found: {prereg_manifest_path}")
    actual = canonical_sha256(Path(prereg_manifest_path))
    if actual != expected_prereg_sha256.strip().lower():
        raise ValueError(
            f"Pre-reg SHA-256 mismatch: expected {expected_prereg_sha256}, got {actual}"
        )
    return actual


def load_cohort(
    data_dir: Path,
    max_stores: int = 16,
    max_series: int = 240,
    seed: int = 20261223,
    train_days: int = 54,
    fit_start_day: int = 14,
    val_days: int = 14,
    min_train_mean_units: float = 1.0,
    min_train_instock_days: int = 10,
    *,
    filename: str = "train.parquet",
    verify_pinned_sha: bool = True,
    allow_holdout_eval: bool = False,
    prereg_manifest_path: Path | None = None,
    expected_prereg_sha256: str | None = None,
) -> CohortData:
    """Load a causal rectangular cohort from FreshRetailNet-50K without weather columns."""
    assert_holdout_access_allowed(
        filename,
        allow_holdout_eval=allow_holdout_eval,
        prereg_manifest_path=prereg_manifest_path,
        expected_prereg_sha256=expected_prereg_sha256,
    )
    path = Path(data_dir) / filename
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")
    sha_map = {filename: verify_sha256(path) if verify_pinned_sha else compute_sha256(path)}
    tbl = pq.read_table(path, columns=list(ALLOWED_PARQUET_COLUMNS))
    if FORBIDDEN_WEATHER_COLUMNS.intersection(tbl.column_names):
        raise ValueError("Forbidden weather columns present")
    scol = tbl["store_id"].to_numpy()
    uniq = np.sort(np.unique(scol))
    rng = np.random.default_rng(seed)
    sub = tbl.filter(np.isin(scol, np.sort(rng.choice(uniq, min(max_stores, len(uniq)), False))))
    rows = sub.num_rows
    if rows == 0:
        raise ValueError("No rows matched selected stores")
    sid = sub["store_id"].to_numpy().astype(np.int64)
    pid = sub["product_id"].to_numpy().astype(np.int64)
    cid = sub["first_category_id"].to_numpy().astype(np.int64)
    dt_raw = pd.to_datetime(sub["dt"].to_pandas())
    dt_ord = dt_raw.to_numpy(dtype="datetime64[D]").astype(np.int64)
    order = np.lexsort((dt_ord, pid, sid))
    sid, pid, cid, dt_ord = sid[order], pid[order], cid[order], dt_ord[order]
    all_d = np.sort(np.unique(dt_ord))
    td, ev_s = int(all_d.shape[0]), train_days + val_days
    if td <= ev_s:
        raise ValueError(f"Dataset has {td} days, need > {ev_s}")
    splits = SplitBoundaries(0, fit_start_day, train_days, ev_s, td)
    keys = (
        pd.factorize(pd.MultiIndex.from_arrays([sid, pid]), sort=False)[0].astype(np.int64)
        if np.any((pid >= 1_000_000) | (pid < 0))
        else sid * np.int64(1_000_000) + pid
    )
    chg = np.concatenate([[True], keys[1:] != keys[:-1]])
    starts = np.nonzero(chg)[0]
    ends = np.append(starts[1:], rows)
    kept = np.asarray(
        [
            k
            for k in np.nonzero((ends - starts) == td)[0]
            if np.array_equal(dt_ord[starts[k] : ends[k]], all_d)
        ],
        dtype=np.int64,
    )
    if kept.size == 0:
        raise ValueError("No complete series matched the rectangular date axis")
    g = (starts[kept][:, None] + np.arange(td, dtype=np.int64)[None, :]).ravel()
    ok, n_all = order[g], len(kept)
    sales = np.maximum(
        pc.list_flatten(sub["hours_sale"])
        .to_numpy(zero_copy_only=False)
        .reshape(rows, 24)[ok]
        .astype(float)
        / UNIT,
        0.0,
    ).reshape(n_all, td, 24)
    oos = (
        pc.list_flatten(sub["hours_stock_status"])
        .to_numpy(zero_copy_only=False)
        .reshape(rows, 24)[ok]
        == 1
    ).reshape(n_all, td, 24)
    tr_ok = ~oos[:, :train_days, :].any(axis=-1)
    tr_cnt = tr_ok.sum(axis=1)
    tr_mu = np.where(tr_ok, sales[:, :train_days, :].sum(axis=-1), 0.0).sum(axis=1) / np.maximum(
        tr_cnt, 1
    )
    elig = np.nonzero((tr_cnt >= min_train_instock_days) & (tr_mu >= min_train_mean_units))[0]
    if elig.size == 0:
        raise ValueError("No series passed train-only eligibility filters")
    sel = np.sort(rng.choice(elig, max_series, False)) if len(elig) > max_series else elig
    d_dt = dt_raw.iloc[order].reset_index(drop=True).iloc[int(starts[kept[0]]) : int(ends[kept[0]])]
    return CohortData(
        store_ids=sid[g].reshape(n_all, td)[sel, 0],
        product_ids=pid[g].reshape(n_all, td)[sel, 0],
        category_ids=cid[g].reshape(n_all, td)[sel, 0],
        dates=d_dt.dt.strftime("%Y-%m-%d").to_numpy(dtype=np.str_),
        dow=d_dt.dt.dayofweek.to_numpy(dtype=np.int64),
        hours_sale_units=sales[sel],
        oos=oos[sel],
        discount=sub["discount"].to_numpy()[ok].astype(float).reshape(n_all, td)[sel],
        holiday_flag=sub["holiday_flag"].to_numpy()[ok].astype(np.int64).reshape(n_all, td)[sel],
        activity_flag=sub["activity_flag"].to_numpy()[ok].astype(np.int64).reshape(n_all, td)[sel],
        splits=splits,
        source_kind="freshretailnet",
        source_sha256=sha_map,
    )
