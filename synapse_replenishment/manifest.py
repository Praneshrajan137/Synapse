"""Dataset manifest, pinned FreshRetailNet-50K download/verification, and causal cohort loading.

Weather columns (``precpt``, ``avg_temperature``, ``avg_humidity``, ``avg_wind_level``) are never
read from parquet. Cohort eligibility is computed strictly on training days ``[0, train_days)`` so
validation and evaluation demand never influences which stores or series enter an experiment.
"""

from __future__ import annotations

import ctypes
import dataclasses
import hashlib
import importlib.metadata
import json
import logging
import os
import subprocess
import sys
import tracemalloc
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
    from collections.abc import Mapping, Sequence

logger = logging.getLogger(__name__)

HOURS_PER_DAY: Final[int] = 24
PINNED_REVISION: Final[str] = "c374e85975c82816c495acfa904cc55ab14a47d3"
PINNED_SHA256: Final[dict[str, str]] = {
    "train.parquet": "6706832db892bbae4969c19d87e07975d2543d2ba7d7d4756360654785de5a3d",
    "eval.parquet": "1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e",
}
UNIT: Final[float] = 0.1
ATTRIBUTION: Final[str] = (
    "Demand shape, item skew and day-level variability fitted to FreshRetailNet-50K "
    "(Wang, Gu, Long, Li, Shen, Fu, Zhou and Jiang, 'FreshRetailNet-50K: A Stockout-Annotated "
    "Censored Demand Dataset for Latent Demand Recovery and Forecasting in Fresh Retail', "
    "arXiv:2505.16319, 2025; https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K, "
    f"revision {PINNED_REVISION}), licensed CC BY 4.0 "
    "(https://creativecommons.org/licenses/by/4.0/). "
    "Changes: sales rescaled to units, stock-out hours recovered, aggregated into profiles, "
    "quantiles and variance components; no row of the dataset is redistributed."
)

HF_RESOLVE_TEMPLATE: Final[str] = (
    "https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K/resolve/{revision}/data/{name}"
)
_USER_AGENT: Final[str] = "synapse-replenishment/1"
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


def _require_whole_int(value: object, name: str, low: int, high: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        raise ValueError(f"{name} = {value!r} must be an integer >= {low}")
    if high is not None and value > high:
        raise ValueError(f"{name} = {value!r} must be an integer <= {high}")
    return value


def _freeze_array(array: np.ndarray[Any, Any], dtype: Any) -> np.ndarray[Any, Any]:
    frozen = np.ascontiguousarray(array, dtype=dtype).copy()
    frozen.setflags(write=False)
    return frozen


@dataclasses.dataclass(frozen=True)
class SupplierSpec:
    """Supplier delivery schedule and lead time (matches ``synapse_kernel.release.world``)."""

    name: str
    delivery_hours: tuple[int, ...]
    lead_time_hours: int

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("supplier name must be non-empty")
        hours = tuple(self.delivery_hours)
        if not hours or list(hours) != sorted(set(hours)):
            raise ValueError(
                f"{self.name}: delivery_hours must be distinct and sorted, got {hours}"
            )
        for hour in hours:
            _require_whole_int(hour, f"{self.name}.delivery_hours", 0, HOURS_PER_DAY - 1)
        _require_whole_int(self.lead_time_hours, f"{self.name}.lead_time_hours", 1)
        object.__setattr__(self, "delivery_hours", hours)

    @property
    def cutoff_hours(self) -> tuple[int, ...]:
        """Sorted hours of day at which this supplier accepts orders."""
        return tuple(
            sorted((h - self.lead_time_hours) % HOURS_PER_DAY for h in self.delivery_hours)
        )

    @property
    def review_hours(self) -> int:
        """Longest gap between consecutive deliveries in hours (24 if daily)."""
        hours = self.delivery_hours
        gaps = [
            (hours[(k + 1) % len(hours)] - hours[k]) % HOURS_PER_DAY or HOURS_PER_DAY
            for k in range(len(hours))
        ]
        return max(gaps)


@dataclasses.dataclass(frozen=True)
class StoreAssumptions:
    """Store-level unfitted economic, assortment, and packaging assumptions."""

    suppliers: tuple[SupplierSpec, ...]
    shelf_life_hours_grid: tuple[int, ...]
    price: float = 1.0
    margin: float = 0.38
    beyond: float = 0.0
    carrying: float = 0.25
    case_pack: int = 1

    def __post_init__(self) -> None:
        suppliers = tuple(self.suppliers)
        if not suppliers:
            raise ValueError("suppliers must be non-empty")
        if len({s.name for s in suppliers}) != len(suppliers):
            raise ValueError("supplier names must be unique")
        grid = tuple(self.shelf_life_hours_grid)
        if not grid:
            raise ValueError("shelf_life_hours_grid must be non-empty")
        for life in grid:
            _require_whole_int(life, "shelf_life_hours_grid", 12)
        if not np.isfinite(self.price) or self.price <= 0.0:
            raise ValueError(f"price = {self.price!r} must be finite and > 0")
        if not np.isfinite(self.margin) or not 0.0 <= self.margin < 1.0:
            raise ValueError(f"margin = {self.margin!r} must lie in [0, 1)")
        if not np.isfinite(self.beyond) or self.beyond < 0.0:
            raise ValueError(f"beyond = {self.beyond!r} must be finite and >= 0")
        if not np.isfinite(self.carrying) or self.carrying < 0.0:
            raise ValueError(f"carrying = {self.carrying!r} must be finite and >= 0")
        _require_whole_int(self.case_pack, "case_pack", 1)
        object.__setattr__(self, "suppliers", suppliers)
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
        _require_whole_int(self.train_start, "train_start", 0)
        _require_whole_int(self.fit_start, "fit_start", self.train_start)
        _require_whole_int(self.val_start, "val_start", self.fit_start + 1)
        _require_whole_int(self.eval_start, "eval_start", self.val_start + 1)
        _require_whole_int(self.total_days, "total_days", self.eval_start + 1)


@dataclasses.dataclass(frozen=True)
class CohortData:
    """Rectangular multi-store panel loaded without weather columns.

    Shapes:
      - ``store_ids``, ``product_ids``, ``category_ids``: ``(S,)`` int64
      - ``dates``: ``(D,)`` str (ISO ``YYYY-MM-DD``)
      - ``dow``: ``(D,)`` int64 (0 = Monday .. 6 = Sunday)
      - ``hours_sale_units``: ``(S, D, 24)`` float64 (sales rescaled by ``1 / UNIT``)
      - ``oos``: ``(S, D, 24)`` bool (``True`` iff ``hours_stock_status == 1``, F-37)
      - ``discount``: ``(S, D)`` float64
      - ``holiday_flag``, ``activity_flag``: ``(S, D)`` int64
    """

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
        store_ids = _freeze_array(self.store_ids, np.int64)
        product_ids = _freeze_array(self.product_ids, np.int64)
        category_ids = _freeze_array(self.category_ids, np.int64)
        dates = _freeze_array(self.dates, np.str_)
        dow = _freeze_array(self.dow, np.int64)
        sales = _freeze_array(self.hours_sale_units, np.float64)
        oos = _freeze_array(self.oos, np.bool_)
        discount = _freeze_array(self.discount, np.float64)
        holiday = _freeze_array(self.holiday_flag, np.int64)
        activity = _freeze_array(self.activity_flag, np.int64)

        n_series = store_ids.shape[0]
        n_days = dow.shape[0]
        if store_ids.ndim != 1 or n_series == 0:
            raise ValueError(f"store_ids must be non-empty 1D, got {store_ids.shape}")
        if product_ids.shape != (n_series,) or category_ids.shape != (n_series,):
            raise ValueError("product_ids and category_ids must match store_ids shape")
        if dates.shape != (n_days,) or n_days != self.splits.total_days:
            raise ValueError(
                f"dates/dow length {n_days} must match splits.total_days={self.splits.total_days}"
            )
        if np.any((dow < 0) | (dow > 6)):
            raise ValueError("dow values must lie in [0, 6]")
        if sales.shape != (n_series, n_days, HOURS_PER_DAY):
            raise ValueError(
                f"hours_sale_units shape {sales.shape} != {(n_series, n_days, HOURS_PER_DAY)}"
            )
        if oos.shape != (n_series, n_days, HOURS_PER_DAY):
            raise ValueError(f"oos shape {oos.shape} != {(n_series, n_days, HOURS_PER_DAY)}")
        if not np.all(np.isfinite(sales)):
            raise ValueError("hours_sale_units must be finite")
        for label, mat in (
            ("discount", discount),
            ("holiday_flag", holiday),
            ("activity_flag", activity),
        ):
            if mat.shape != (n_series, n_days):
                raise ValueError(f"{label} shape {mat.shape} != {(n_series, n_days)}")
        if not np.all(np.isfinite(discount)):
            raise ValueError("discount must be finite")

        object.__setattr__(self, "store_ids", store_ids)
        object.__setattr__(self, "product_ids", product_ids)
        object.__setattr__(self, "category_ids", category_ids)
        object.__setattr__(self, "dates", dates)
        object.__setattr__(self, "dow", dow)
        object.__setattr__(self, "hours_sale_units", sales)
        object.__setattr__(self, "oos", oos)
        object.__setattr__(self, "discount", discount)
        object.__setattr__(self, "holiday_flag", holiday)
        object.__setattr__(self, "activity_flag", activity)
        object.__setattr__(self, "source_sha256", dict(self.source_sha256))

    @property
    def n_series(self) -> int:
        return int(self.store_ids.shape[0])

    @property
    def n_days(self) -> int:
        return int(self.dow.shape[0])


def compute_sha256(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 of ``path`` in 1 MiB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_sha256(path: Path, expected: str | None = None) -> str:
    """Verify SHA-256 of ``path`` against ``expected`` or ``PINNED_SHA256[path.name]``."""
    target = Path(path)
    actual = compute_sha256(target)
    want = expected if expected is not None else PINNED_SHA256.get(target.name)
    if want is not None and actual != want:
        raise ValueError(f"SHA-256 mismatch for {target}: expected {want}, got {actual}")
    return actual


def _download_one(url: str, dest: Path, expected_sha256: str | None) -> str:
    tmp = dest.with_name(f".{dest.name}.tmp")
    digest = hashlib.sha256()
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    bytes_written = 0
    try:
        with urllib.request.urlopen(request, timeout=120) as response, tmp.open("wb") as out:
            for chunk in iter(lambda: response.read(_CHUNK_BYTES), b""):
                out.write(chunk)
                digest.update(chunk)
                bytes_written += len(chunk)
    except (urllib.error.URLError, TimeoutError, OSError):
        if tmp.exists():
            tmp.unlink()
        raise

    actual = digest.hexdigest()
    if expected_sha256 is not None and actual != expected_sha256:
        tmp.unlink()
        raise ValueError(
            f"Downloaded {dest.name} SHA-256 mismatch: expected {expected_sha256}, got {actual}"
        )
    os.replace(tmp, dest)
    logger.info("Downloaded %s (%d bytes, sha256=%s)", dest.name, bytes_written, actual)
    return actual


def download_freshretailnet(
    dest_dir: Path,
    *,
    revision: str = PINNED_REVISION,
    files: Sequence[str] = ("train.parquet", "eval.parquet"),
) -> dict[str, Path]:
    """Download pinned FreshRetailNet-50K parquet files atomically and verify exact SHA-256."""
    target_dir = Path(dest_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    result: dict[str, Path] = {}
    for name in files:
        if name not in PINNED_SHA256:
            raise ValueError(
                f"Unknown FreshRetailNet file {name!r}; expected {sorted(PINNED_SHA256)}"
            )
        dest = target_dir / name
        expected = PINNED_SHA256[name] if revision == PINNED_REVISION else None
        if dest.exists():
            actual = verify_sha256(dest, expected=expected)
            logger.info("Verified existing %s (sha256=%s)", dest, actual)
        else:
            url = HF_RESOLVE_TEMPLATE.format(revision=revision, name=name)
            logger.info("Downloading %s from revision %s", name, revision)
            _download_one(url, dest, expected_sha256=expected)
        result[name] = dest
    return result


def load_config(path: Path) -> dict[str, Any]:
    """Read a UTF-8 YAML configuration file and require a top-level mapping."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Config at {path} must be a YAML mapping, got {type(raw).__name__}")
    return raw


def _validate_no_weather_columns(columns: Sequence[str]) -> None:
    forbidden = sorted(FORBIDDEN_WEATHER_COLUMNS.intersection(columns))
    if forbidden:
        raise ValueError(f"Weather columns are forbidden in cohort loading: {forbidden}")


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def get_git_sha(cwd: Path | None = None) -> str:
    """Return full HEAD git SHA, or ``'unknown'`` when unavailable."""
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=10,
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def get_git_dirty(cwd: Path | None = None) -> tuple[bool | None, list[str]]:
    """Return ``(is_dirty, status_lines)`` from ``git status --porcelain``."""
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=10,
        )
        if proc.returncode != 0:
            return None, []
        lines = [line.rstrip("\r\n") for line in proc.stdout.splitlines() if line.strip()]
        return bool(lines), lines[:50]
    except OSError:
        return None, []


_TRACKED_PACKAGES: Final[tuple[str, ...]] = (
    "numpy",
    "pandas",
    "pyarrow",
    "lightgbm",
    "scikit-learn",
    "scipy",
    "pyyaml",
    "pytest",
    "torch",
    "numba",
)


def collect_package_versions(extra: Sequence[str] = ()) -> dict[str, str]:
    """Collect installed versions of core ML/OR packages (including ``torch`` & ``numba``)."""
    versions: dict[str, str] = {"python": sys.version.split()[0]}
    for pkg in (*_TRACKED_PACKAGES, *extra):
        try:
            versions[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            versions[pkg] = "not-installed"
    return versions


def collect_pip_freeze() -> list[str]:
    """Return deterministic sorted ``name==version`` inventory via ``importlib.metadata``."""
    entries: set[str] = set()
    for dist in importlib.metadata.distributions():
        name = dist.name
        if name:
            entries.add(f"{name}=={dist.version}")
    return sorted(entries, key=str.lower)


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_peak_rss_mb() -> float:
    """Return peak process RSS in MiB (Win32, POSIX resource, psutil, or tracemalloc)."""
    if sys.platform == "win32":
        try:
            counters = _ProcessMemoryCounters()
            counters.cb = ctypes.sizeof(counters)
            kernel32 = ctypes.windll.kernel32
            get_current = kernel32.GetCurrentProcess
            get_current.argtypes = ()
            get_current.restype = ctypes.c_void_p
            handle = get_current()
            get_mem = getattr(kernel32, "K32GetProcessMemoryInfo", None)
            if get_mem is None:
                get_mem = ctypes.windll.psapi.GetProcessMemoryInfo
            get_mem.argtypes = (
                ctypes.c_void_p,
                ctypes.POINTER(_ProcessMemoryCounters),
                ctypes.c_ulong,
            )
            get_mem.restype = ctypes.c_int
            if get_mem(handle, ctypes.byref(counters), counters.cb):
                return float(counters.PeakWorkingSetSize) / (1024.0 * 1024.0)
        except (AttributeError, OSError):
            pass
    else:
        try:
            import resource

            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            if sys.platform == "darwin":
                return float(rss) / (1024.0 * 1024.0)
            return float(rss) / 1024.0
        except (ImportError, OSError):
            pass
    try:
        import psutil  # type: ignore[import-untyped]

        return float(psutil.Process().memory_info().rss) / (1024.0 * 1024.0)
    except (ImportError, OSError):
        pass
    if tracemalloc.is_tracing():
        _, peak = tracemalloc.get_traced_memory()
        return float(peak) / (1024.0 * 1024.0)
    return 0.0


def compute_config_sha256(cfg: Mapping[str, Any]) -> str:
    """Return full lowercase SHA-256 hex digest of canonical JSON-serialized config."""
    return hashlib.sha256(_canonical_json(dict(cfg)).encode("utf-8")).hexdigest()


DEFAULT_SOURCE_SET_PATTERNS: Final[tuple[str, ...]] = (
    "synapse_replenishment/*.py",
    "synapse_replenishment/configs/*.yaml",
)


def compute_source_set_digest(
    root: Path | None = None,
    patterns: Sequence[str] = DEFAULT_SOURCE_SET_PATTERNS,
) -> str:
    """Compute CRLF-normalized SHA-256 digest matching ``uplift.power.source_set_digest``.

    Avoids importing ``uplift`` directly (which pulls in the digital twin and heavy optional
    deps) while using the exact same ``path + b"\\0" + content_lf + b"\\0"`` framing.
    """
    base = (root if root is not None else Path(__file__).resolve().parents[1]).resolve()
    files: dict[str, Path] = {}
    for pattern in patterns:
        matched = 0
        for candidate in base.glob(pattern):
            if not candidate.is_file():
                continue
            rel = candidate.relative_to(base)
            if "__pycache__" in rel.parts:
                continue
            files[rel.as_posix()] = candidate
            matched += 1
        if matched == 0:
            raise ValueError(f"source pattern {pattern!r} matched no files under {base}")
    digest = hashlib.sha256()
    for rel_posix in sorted(files):
        content = files[rel_posix].read_bytes().replace(b"\r\n", b"\n")
        digest.update(rel_posix.encode("utf-8") + b"\0")
        digest.update(content + b"\0")
    return digest.hexdigest()


def normalize_posix_relpath(path: Path, root: Path) -> str:
    """Return repo/run-relative path using POSIX forward slashes on all platforms."""
    return path.resolve().relative_to(root.resolve()).as_posix()


def assert_holdout_access_allowed(
    filename: str,
    *,
    allow_holdout_eval: bool = False,
    prereg_manifest_path: Path | None = None,
    expected_prereg_sha256: str | None = None,
) -> str | None:
    """Block accidental loading of ``eval.parquet`` without verified pre-registration.

    Returns the verified canonical SHA-256 of ``prereg_manifest_path`` when holdout access
    is explicitly authorized, or ``None`` for non-holdout files.
    """
    if Path(filename).name != "eval.parquet":
        return None
    if not allow_holdout_eval:
        raise PermissionError(
            "Refusing to read holdout eval.parquet during dev/exploratory execution; pass "
            "allow_holdout_eval=True with a verified pre-registration manifest SHA-256."
        )
    if prereg_manifest_path is None or not expected_prereg_sha256:
        raise PermissionError(
            "allow_holdout_eval=True requires both prereg_manifest_path and "
            "expected_prereg_sha256."
        )
    prereg_path = Path(prereg_manifest_path)
    if not prereg_path.is_file():
        raise FileNotFoundError(f"Pre-registration manifest not found: {prereg_path}")
    actual = canonical_sha256(prereg_path)
    if actual != expected_prereg_sha256.strip().lower():
        raise ValueError(
            f"Pre-registration manifest SHA-256 mismatch for {prereg_path}: "
            f"expected {expected_prereg_sha256}, got {actual}"
        )
    return actual


def build_input_data_sha256(
    datasets_by_mode: Mapping[str, Any],
    *,
    eval_parquet_excluded: bool = True,
    prereg_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Build structured input-data SHA provenance block without reading ``eval.parquet``."""
    by_mode: dict[str, Any] = {}
    for mode_name in sorted(datasets_by_mode):
        entry = datasets_by_mode[mode_name]
        if isinstance(entry, dict):
            by_mode[mode_name] = dict(entry.get("source_sha256", {}))
    return {
        "eval_parquet_excluded": bool(eval_parquet_excluded),
        "prereg_manifest_sha256": prereg_manifest_sha256,
        "by_mode": by_mode,
    }


def build_run_provenance(
    *,
    run_id: str,
    cfg: Mapping[str, Any],
    datasets_by_mode: Mapping[str, Any],
    repo_root: Path | None = None,
    eval_parquet_excluded: bool = True,
    prereg_manifest_sha256: str | None = None,
) -> dict[str, Any]:
    """Build complete reproducible run-provenance fields for ``manifest.json``."""
    root = repo_root if repo_root is not None else Path(__file__).resolve().parents[1]
    dirty, status_entries = get_git_dirty(cwd=root)
    return {
        "run_id": run_id,
        "git_sha": get_git_sha(cwd=root),
        "git_dirty": dirty,
        "git_status_entries": status_entries,
        "source_set_digest": compute_source_set_digest(root=root),
        "config": dict(cfg),
        "config_sha256": compute_config_sha256(cfg),
        "input_data_sha256": build_input_data_sha256(
            datasets_by_mode,
            eval_parquet_excluded=eval_parquet_excluded,
            prereg_manifest_sha256=prereg_manifest_sha256,
        ),
        "versions": collect_package_versions(),
        "pip_freeze": collect_pip_freeze(),
        "peak_rss_mb": round(get_peak_rss_mb(), 2),
    }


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
    """Load a causal rectangular cohort from FreshRetailNet-50K parquet without weather columns.

    Store sampling uses only store IDs; series eligibility (``min_train_mean_units`` and
    ``min_train_instock_days``) is evaluated strictly on train days ``[0, train_days)`` so val and
    eval demand never leak into cohort selection. Access to ``eval.parquet`` is refused unless
    ``allow_holdout_eval=True`` and a pre-registration manifest SHA-256 is verified.
    """
    assert_holdout_access_allowed(
        filename,
        allow_holdout_eval=allow_holdout_eval,
        prereg_manifest_path=prereg_manifest_path,
        expected_prereg_sha256=expected_prereg_sha256,
    )
    _require_whole_int(max_stores, "max_stores", 1)
    _require_whole_int(max_series, "max_series", 1)
    _require_whole_int(train_days, "train_days", 2)
    _require_whole_int(fit_start_day, "fit_start_day", 0, train_days - 1)
    _require_whole_int(val_days, "val_days", 1)
    _require_whole_int(min_train_instock_days, "min_train_instock_days", 1, train_days)
    if not np.isfinite(min_train_mean_units) or min_train_mean_units < 0.0:
        raise ValueError(
            f"min_train_mean_units must be finite and >= 0, got {min_train_mean_units}"
        )

    parquet_path = Path(data_dir) / filename
    if not parquet_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {parquet_path}")
    sha_map: dict[str, str] = {}
    if verify_pinned_sha:
        sha_map[filename] = verify_sha256(parquet_path)
    else:
        sha_map[filename] = compute_sha256(parquet_path)

    _validate_no_weather_columns(ALLOWED_PARQUET_COLUMNS)
    table = pq.read_table(parquet_path, columns=list(ALLOWED_PARQUET_COLUMNS))
    _validate_no_weather_columns(table.column_names)

    # Read metadata columns first to sample stores deterministically without touching sales values.
    store_col = table["store_id"].to_numpy()
    unique_stores = np.sort(np.unique(store_col))
    rng = np.random.default_rng(seed)
    n_keep_stores = min(max_stores, len(unique_stores))
    chosen_stores = np.sort(rng.choice(unique_stores, size=n_keep_stores, replace=False))

    keep_mask = np.isin(store_col, chosen_stores)
    sub_table = table.filter(keep_mask)
    rows = sub_table.num_rows
    if rows == 0:
        raise ValueError("No rows matched selected stores")

    sub_store = sub_table["store_id"].to_numpy().astype(np.int64)
    sub_prod = sub_table["product_id"].to_numpy().astype(np.int64)
    sub_cat = sub_table["first_category_id"].to_numpy().astype(np.int64)
    sub_dt_raw = pd.to_datetime(sub_table["dt"].to_pandas())
    sub_dt_ord = sub_dt_raw.to_numpy(dtype="datetime64[D]").astype(np.int64)

    order = np.lexsort((sub_dt_ord, sub_prod, sub_store))
    sub_store = sub_store[order]
    sub_prod = sub_prod[order]
    sub_cat = sub_cat[order]
    sub_dt_raw_sorted = sub_dt_raw.iloc[order].reset_index(drop=True)
    sub_dt_ord = sub_dt_ord[order]

    # Identify complete rectangular series sharing the global sorted date grid.
    all_dates_ord = np.sort(np.unique(sub_dt_ord))
    total_days = int(all_dates_ord.shape[0])
    eval_start = train_days + val_days
    if total_days <= eval_start:
        raise ValueError(
            f"Dataset has {total_days} days, need > train_days + val_days ({eval_start})"
        )

    splits = SplitBoundaries(
        train_start=0,
        fit_start=fit_start_day,
        val_start=train_days,
        eval_start=eval_start,
        total_days=total_days,
    )

    series_key = sub_store * np.int64(1_000_000) + sub_prod
    if np.any(sub_prod >= 1_000_000) or np.any(sub_prod < 0):
        # Fallback to structured pairs if product_id exceeds 1e6.
        key_codes, _ = pd.factorize(pd.MultiIndex.from_arrays([sub_store, sub_prod]), sort=False)
        series_key = key_codes.astype(np.int64)

    change = np.empty(rows, dtype=bool)
    change[0] = True
    change[1:] = series_key[1:] != series_key[:-1]
    starts = np.nonzero(change)[0]
    ends = np.append(starts[1:], rows)
    counts = ends - starts
    complete_idx = np.nonzero(counts == total_days)[0]
    if len(complete_idx) == 0:
        raise ValueError("No series spans all dates in the selected stores")

    # Verify every retained series has the exact same date sequence.
    date_matches = []
    for k in complete_idx:
        s_ord = sub_dt_ord[starts[k] : ends[k]]
        if np.array_equal(s_ord, all_dates_ord):
            date_matches.append(k)
    kept_series_pos = np.asarray(date_matches, dtype=np.int64)
    if len(kept_series_pos) < len(counts):
        logger.warning(
            "Dropped %d incomplete series out of %d in selected stores",
            len(counts) - len(kept_series_pos),
            len(counts),
        )
    if len(kept_series_pos) == 0:
        raise ValueError("No series matched the full rectangular date axis")

    # Gather row indices for all complete series in sorted (store, product, dt) order.
    row_offsets = np.arange(total_days, dtype=np.int64)[None, :]
    gather = (starts[kept_series_pos][:, None] + row_offsets).ravel()
    order_keep = order[gather]

    raw_sales = pc.list_flatten(sub_table["hours_sale"]).to_numpy(zero_copy_only=False)
    raw_status = pc.list_flatten(sub_table["hours_stock_status"]).to_numpy(zero_copy_only=False)
    n_all = len(kept_series_pos)
    sales_mat = raw_sales.reshape(rows, HOURS_PER_DAY)[order_keep].astype(np.float64) / UNIT
    status_mat = raw_status.reshape(rows, HOURS_PER_DAY)[order_keep]
    # Truth finding F-37: hours_stock_status == 1 means OUT OF STOCK.
    oos_all = (status_mat == 1).reshape(n_all, total_days, HOURS_PER_DAY)
    sales_all = np.maximum(sales_mat.reshape(n_all, total_days, HOURS_PER_DAY), 0.0)

    disc_all = (
        sub_table["discount"].to_numpy()[order_keep].astype(np.float64).reshape(n_all, total_days)
    )
    hol_all = (
        sub_table["holiday_flag"].to_numpy()[order_keep].astype(np.int64).reshape(n_all, total_days)
    )
    act_all = (
        sub_table["activity_flag"]
        .to_numpy()[order_keep]
        .astype(np.int64)
        .reshape(n_all, total_days)
    )

    store_all = sub_store[gather].reshape(n_all, total_days)[:, 0]
    prod_all = sub_prod[gather].reshape(n_all, total_days)[:, 0]
    cat_all = sub_cat[gather].reshape(n_all, total_days)[:, 0]
    # Use the first complete series' dates (verified identical across all kept series).
    first_start = int(starts[kept_series_pos[0]])
    first_end = int(ends[kept_series_pos[0]])
    dates_dt = sub_dt_raw_sorted.iloc[first_start:first_end]
    dates_arr = dates_dt.dt.strftime("%Y-%m-%d").to_numpy(dtype=np.str_)
    dow_arr = dates_dt.dt.dayofweek.to_numpy(dtype=np.int64)

    # STRICTLY train-only cohort selection: [0, train_days). Never inspects val or eval!
    train_oos_any = oos_all[:, :train_days, :].any(axis=-1)
    train_ok = ~train_oos_any
    train_instock_days = train_ok.sum(axis=1)
    train_daily = sales_all[:, :train_days, :].sum(axis=-1)
    train_mean = np.where(train_ok, train_daily, 0.0).sum(axis=1) / np.maximum(
        train_instock_days, 1
    )
    eligible = np.nonzero(
        (train_instock_days >= min_train_instock_days) & (train_mean >= min_train_mean_units)
    )[0]
    if len(eligible) == 0:
        raise ValueError(
            "No series passed train-only eligibility filters "
            f"(min_train_mean_units={min_train_mean_units}, "
            f"min_train_instock_days={min_train_instock_days})"
        )

    if len(eligible) > max_series:
        selected = np.sort(rng.choice(eligible, size=max_series, replace=False))
    else:
        selected = eligible

    logger.info(
        "Loaded cohort from %s: %d/%d stores, %d/%d eligible series "
        "(train_days=%d, val=%d, eval=%d)",
        parquet_path.name,
        n_keep_stores,
        len(unique_stores),
        len(selected),
        len(eligible),
        train_days,
        val_days,
        total_days - eval_start,
    )
    return CohortData(
        store_ids=store_all[selected],
        product_ids=prod_all[selected],
        category_ids=cat_all[selected],
        dates=dates_arr,
        dow=dow_arr,
        hours_sale_units=sales_all[selected],
        oos=oos_all[selected],
        discount=disc_all[selected],
        holiday_flag=hol_all[selected],
        activity_flag=act_all[selected],
        splits=splits,
        source_kind="freshretailnet",
        source_sha256=sha_map,
    )
