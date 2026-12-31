"""Strictly causal demand forecasting for Synapse Replenishment v2 (Session 1).

Eliminates the leakage bugs documented in the exploratory ``docs/truth/instruments/foresight.py``
instrument:

* No realized weather covariates (``precpt``, ``avg_temperature``, ``avg_humidity``,
  ``avg_wind_level`` are forbidden and rejected with :class:`CausalLeakageError`).
* No 90-day mean anywhere: baseline daily rate, weekday profile, intraday hourly profile, sample
  weights, and residual rate-tercile boundaries are all fit strictly on train days
  ``[train_start, val_start)``.
* No cross-store pooling: ``store_day`` averages only series within the same ``store_id``.
* Promo/activity features (``discount``, ``discount_change``, ``discount_step``, ``activity_flag``)
  are permitted ONLY under ``covariate_mode == "promo_known_hypothetical"``, and ``holiday_flag``
  is forbidden under ``covariate_mode == "history_only"``.
* All sales/stockout lags satisfy ``lag >= horizon_days``. When ``end_day`` is supplied to
  :meth:`LightGBMForecaster.predict_daily_matrix`, input arrays are sliced to ``[:, :end_day]``
  before feature construction so future observations never enter any calculation.
* Early stopping and empirical multiplicative residual calibration use strictly
  ``[val_start, eval_start)`` and never touch ``[eval_start, total_days)``.
"""

from __future__ import annotations

import dataclasses
import logging
import math
import re
from typing import TYPE_CHECKING, Any, Final

import lightgbm as lgb
import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from typing import Literal

    from synapse_replenishment.censoring import RecoveredDemand
    from synapse_replenishment.manifest import CohortData
    from synapse_replenishment.tape import CovariateMode

    ForecastCovariateMode = CovariateMode | Literal["weather_lag1_ablation"]

__all__ = [
    "CALENDAR_COLS",
    "FORBIDDEN_WEATHER",
    "HOURS_PER_DAY",
    "HOURS_PER_WEEK",
    "PROMO_COLS",
    "QUANTILE_KEYS",
    "QUANTILE_LEVELS",
    "CausalLeakageError",
    "ForecastBundle",
    "LightGBMForecaster",
    "SeasonalMeanBaseline",
    "evaluate_forecasts",
    "in_stock_day_mask",
    "mask_future_stock_status",
    "validate_feature_columns",
]

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]

HOURS_PER_DAY: Final[int] = 24
HOURS_PER_WEEK: Final[int] = 168
DAYS_PER_WEEK: Final[int] = 7

#: Realized weather columns forbidden in all modes (not causally known at order cutoff).
FORBIDDEN_WEATHER: Final[frozenset[str]] = frozenset(
    {"precpt", "avg_temperature", "avg_humidity", "avg_wind_level"}
)
#: Strictly lagged weather columns allowed only under ``weather_lag1_ablation``.
LAGGED_WEATHER_COLS: Final[frozenset[str]] = frozenset({"precpt_lag1", "temp_lag1"})
#: Promotional columns permitted in ``promo_known_hypothetical`` and ``weather_lag1_ablation``.
PROMO_COLS: Final[frozenset[str]] = frozenset(
    {"discount", "discount_change", "discount_step", "activity_flag"}
)
#: Calendar columns forbidden under ``covariate_mode == "history_only"``.
CALENDAR_COLS: Final[frozenset[str]] = frozenset({"holiday_flag"})
VALID_COVARIATE_MODES: Final[frozenset[str]] = frozenset(
    {"history_only", "calendar_only", "promo_known_hypothetical", "weather_lag1_ablation"}
)
_PROMO_MODES: Final[frozenset[str]] = frozenset(
    {"promo_known_hypothetical", "weather_lag1_ablation"}
)
_CAL_MODES: Final[frozenset[str]] = frozenset(
    {"calendar_only", "promo_known_hypothetical", "weather_lag1_ablation"}
)
QUANTILE_KEYS: Final[tuple[str, ...]] = ("q30", "q40", "q50", "q70", "q80", "q90", "q95")
QUANTILE_LEVELS: Final[dict[str, float]] = {
    "q30": 0.30, "q40": 0.40, "q50": 0.50, "q70": 0.70, "q80": 0.80, "q90": 0.90, "q95": 0.95,
}
#: Minimum series in a category before falling back to pooled weekday/hourly profiles.
MIN_CATEGORY_SERIES: Final[int] = 20
#: Minimum validation observations per rate tercile before falling back to global residuals.
MIN_BUCKET_RESIDUALS: Final[int] = 30
#: Default LightGBM settings honoring the 14 GB laptop hardware cap (num_threads=2).
DEFAULT_LGB_PARAMS: Final[dict[str, Any]] = {
    "objective": "poisson", "learning_rate": 0.05, "num_leaves": 31, "min_data_in_leaf": 50,
    "num_threads": 2, "deterministic": True, "force_col_wise": True, "verbosity": -1,
}
DEFAULT_N_ESTIMATORS: Final[int] = 400
DEFAULT_EARLY_STOPPING_ROUNDS: Final[int] = 30
_LAG_NAME_RE: Final[re.Pattern[str]] = re.compile(r"^r(\d+)$|_lag(\d+)$")
_LAGGED_WEATHER_RE: Final[re.Pattern[str]] = re.compile(r"^(?:precpt|temp)_lag(\d+)$")


class CausalLeakageError(ValueError):
    """Raised when a feature set violates causal visibility rules for a forecast mode."""


def in_stock_day_mask(oos: BoolArr) -> BoolArr:
    """Boolean ``(S, D)`` mask of days with zero out-of-stock hours (all 24 hours in stock).

    Using all 24 hours ensures evening (22:00-23:59) and early-morning (00:00-05:59) stockouts
    cannot silently contaminate in-stock daily totals.
    """
    out: BoolArr = np.asarray(~np.asarray(oos, dtype=bool).any(axis=-1), dtype=bool)
    return out


_AZAR_STOCK_STATUS_KEYS: Final[tuple[str, ...]] = (
    "so1",
    "sor7",
    "sor14",
    "soh7",
    "soh14",
    "oos",
    "hours_stock_status",
)


def mask_future_stock_status(data: Any, origin_day: int) -> Any:
    """Hold stock-status flags at or after ``origin_day`` at their origin value (Azar v1.2.0).

    Prevents future realized stockout indicators (``so1``, ``sor7``, ``sor14``, ``soh7``,
    ``soh14``, ``oos``, ``hours_stock_status``) from leaking across the forecast origin.
    Supports ``CohortData``, ``np.ndarray`` (1D ``(D,)``, 2D ``(S, D)``, or 3D ``(S, D, 24)``),
    ``dict`` mappings of arrays, and ``pandas.DataFrame`` objects without mutating the input.
    """
    if isinstance(origin_day, bool) or int(origin_day) < 0:
        raise ValueError(f"origin_day must be an int >= 0, got {origin_day!r}")
    origin = int(origin_day)

    def _mask_arr(arr: npt.NDArray[Any]) -> npt.NDArray[Any]:
        out = np.array(arr, copy=True)
        if out.ndim == 1:
            if origin >= out.shape[0]:
                return out
            fill = False if out.dtype == np.bool_ else 0
            out[origin:] = fill if origin == 0 else out[origin - 1]
            return out
        if out.ndim in (2, 3):
            if origin >= out.shape[1]:
                return out
            fill = False if out.dtype == np.bool_ else 0
            if origin == 0:
                out[:, origin:, ...] = fill
            else:
                out[:, origin:, ...] = out[:, origin - 1 : origin, ...]
            return out
        raise ValueError(f"expected 1D/2D/3D stock-status array, got shape {out.shape}")

    if hasattr(data, "oos") and dataclasses.is_dataclass(data) and not isinstance(data, type):
        d_any: Any = data
        return dataclasses.replace(d_any, oos=_mask_arr(np.asarray(d_any.oos)))

    if isinstance(data, np.ndarray):
        return _mask_arr(data)

    if isinstance(data, dict):
        out_dict = dict(data)
        for key in _AZAR_STOCK_STATUS_KEYS:
            if key in out_dict and out_dict[key] is not None:
                out_dict[key] = _mask_arr(np.asarray(out_dict[key]))
        return out_dict

    if hasattr(data, "columns") and hasattr(data, "copy"):
        df = data.copy()
        day_col = next((c for c in ("day_index", "day", "dt") if c in df.columns), None)
        if day_col is None:
            raise ValueError("DataFrame input requires a 'day_index', 'day', or 'dt' column")
        status_cols = [c for c in _AZAR_STOCK_STATUS_KEYS if c in df.columns]
        if not status_cols:
            return df
        id_cols = [c for c in ("store_id", "product_id", "series_id") if c in df.columns]
        day_vals = df[day_col]
        if day_col == "dt":
            uniq_days = sorted(day_vals.unique())
            cutoff_val = uniq_days[origin] if origin < len(uniq_days) else None
            if cutoff_val is None:
                return df
            future_mask = day_vals >= cutoff_val
        else:
            future_mask = day_vals.astype(np.int64) >= origin
        if not bool(future_mask.any()):
            return df
        if id_cols:
            pre_df = df.loc[~future_mask].sort_values(day_col, kind="stable")
            last_pre = pre_df.groupby(id_cols, sort=False)[status_cols].last()
            for col in status_cols:
                mapped = df.loc[future_mask, id_cols].merge(
                    last_pre[[col]].reset_index(), on=id_cols, how="left"
                )[col]
                default_val: Any = False if df[col].dtype == np.bool_ else 0
                df.loc[future_mask, col] = mapped.fillna(default_val).to_numpy()
        else:
            pre_df = df.loc[~future_mask].sort_values(day_col, kind="stable")
            for col in status_cols:
                default_val = False if df[col].dtype == np.bool_ else 0
                fill_val = pre_df[col].iloc[-1] if len(pre_df) > 0 else default_val
                df.loc[future_mask, col] = fill_val
        return df

    raise TypeError(f"unsupported data type for mask_future_stock_status: {type(data)!r}")


def validate_feature_columns(
    cols: Sequence[str],
    covariate_mode: ForecastCovariateMode,
    lag_map: Mapping[str, int] | None = None,
    horizon_days: int = 1,
) -> None:
    """Validate ``cols`` obey causal rules for ``covariate_mode`` and ``horizon_days``."""
    if covariate_mode not in VALID_COVARIATE_MODES:
        raise ValueError(
            f"unknown covariate_mode {covariate_mode!r}; expected {sorted(VALID_COVARIATE_MODES)}"
        )
    if isinstance(horizon_days, bool) or horizon_days < 1:
        raise ValueError(f"horizon_days must be an int >= 1, got {horizon_days!r}")
    for col in cols:
        low = col.lower()
        if col in FORBIDDEN_WEATHER or low in FORBIDDEN_WEATHER:
            raise CausalLeakageError(f"forbidden weather covariate {col!r}")
        if (col in LAGGED_WEATHER_COLS or _LAGGED_WEATHER_RE.fullmatch(low)) and (
            covariate_mode != "weather_lag1_ablation"
        ):
            raise CausalLeakageError(
                f"lagged weather covariate {col!r} is forbidden in mode {covariate_mode!r}"
            )
        if col in PROMO_COLS and covariate_mode not in _PROMO_MODES:
            raise CausalLeakageError(
                f"promo covariate {col!r} is forbidden in mode {covariate_mode!r}"
            )
        if col in CALENDAR_COLS and covariate_mode == "history_only":
            raise CausalLeakageError(
                f"calendar covariate {col!r} is forbidden in mode {covariate_mode!r}"
            )
        match = _LAG_NAME_RE.search(col)
        if match is not None:
            raw_lag = match.group(1) if match.group(1) is not None else match.group(2)
            if int(raw_lag) < horizon_days:
                raise CausalLeakageError(
                    f"feature {col!r} has lag {int(raw_lag)} < horizon_days {horizon_days}"
                )
    if lag_map is not None:
        for name, lag in lag_map.items():
            if isinstance(lag, bool) or lag < horizon_days:
                raise CausalLeakageError(
                    f"feature {name!r} has lag {lag!r} < horizon_days {horizon_days}"
                )


@dataclasses.dataclass(frozen=True)
class ForecastBundle:
    """Daily mean, calibrated upper quantiles, and hourly disaggregation for ``(S, D)``."""

    mean: F64
    """Predicted daily demand mean in units, shape ``(S, D)``."""
    quantiles: dict[str, F64]
    """Calibrated quantile forecasts keyed by ``q30``, ``q40``, ``q50``, ``q70``, ``q80``,
    ``q90``, ``q95``."""
    hourly_table: F64
    """Hourly disaggregated mean demand, shape ``(D, 24, S)`` (sums to ``mean`` over axis 1)."""
    horizon_days: int
    covariate_mode: ForecastCovariateMode
    feature_names: tuple[str, ...]
    diagnostics: dict[str, Any] = dataclasses.field(default_factory=dict)


def _disaggregate_hourly(
    daily_mean: F64,
    dow: I64,
    category_dow_hourly_pi: F64,
    series_group_idx: I64,
) -> F64:
    """Expand ``(S, D)`` daily means into ``(D, 24, S)`` via train-only ``pi[g, dow, h]``."""
    dow_clipped = np.asarray(dow, dtype=np.int64) % DAYS_PER_WEEK
    pi_sd = category_dow_hourly_pi[series_group_idx[:, None], dow_clipped[None, :], :]
    hourly: F64 = np.transpose(daily_mean[:, :, None] * pi_sd, (1, 2, 0)).astype(
        np.float64, copy=False
    )
    return hourly


def _trailing_mean(values: F64, mask: BoolArr, span: int, gap: int) -> F64:
    """For day ``t``, mean of ``values`` over masked days ``[t-gap-span+1, t-gap]``."""
    n_series, n_days = values.shape
    clean = np.where(mask & np.isfinite(values), values, 0.0)
    valid = (mask & np.isfinite(values)).astype(np.float64)
    pad = np.zeros((n_series, 1), dtype=np.float64)
    csum = np.hstack([pad, np.cumsum(clean, axis=1)])
    ccnt = np.hstack([pad, np.cumsum(valid, axis=1)])
    hi = np.clip(np.arange(n_days) - gap + 1, 0, n_days)
    lo = np.clip(hi - span, 0, n_days)
    denom = ccnt[:, hi] - ccnt[:, lo]
    num = csum[:, hi] - csum[:, lo]
    out: F64 = np.where(denom > 0.0, num / np.where(denom > 0.0, denom, 1.0), np.nan)
    return out


def _lagged(arr: F64, lag: int) -> F64:
    """Shift ``arr`` right by ``lag`` days, filling the leading ``lag`` columns with NaN."""
    n_series, n_days = arr.shape
    if lag <= 0:
        raise ValueError(f"lag must be >= 1, got {lag}")
    if lag >= n_days:
        return np.full((n_series, n_days), np.nan, dtype=np.float64)
    return np.hstack([np.full((n_series, lag), np.nan, dtype=np.float64), arr[:, :-lag]])


def _own_store_mean(arr: F64, store_ids: I64) -> F64:
    """For each day and series, mean of finite values across series in the SAME ``store_id``."""
    n_series, n_days = arr.shape
    _, inv = np.unique(store_ids, return_inverse=True)
    n_stores = int(inv.max()) + 1 if n_series > 0 else 0
    ok = np.isfinite(arr)
    totals = np.zeros((n_stores, n_days), dtype=np.float64)
    counts = np.zeros((n_stores, n_days), dtype=np.float64)
    np.add.at(totals, inv, np.where(ok, arr, 0.0))
    np.add.at(counts, inv, ok.astype(np.float64))
    denom = np.where(counts > 0.0, counts, 1.0)
    per_store = np.where(counts > 0.0, totals / denom, np.nan)
    out: F64 = per_store[inv]
    return out


def _normalize_profile_24(shares: F64, fallback: F64) -> F64:
    total = float(shares.sum())
    if math.isfinite(total) and total > 0.0:
        out: F64 = shares / total
        return out
    return fallback.copy()


@dataclasses.dataclass(frozen=True)
class SeasonalMeanBaseline:
    """Train-only daily rate, weekday factor, and category-weekday intraday hourly profile."""

    daily_rate: F64
    """Mean daily units per series on train days ``< val_start``, shape ``(S,)``."""
    weekday_factor: F64
    """Multiplicative weekday factor per series, shape ``(S, 7)``, mean 1.0 across weekdays."""
    profile_168: F64
    """Hourly-of-week profile per series, shape ``(S, 168)``, mean 1.0 across 168 hours."""
    mean_table_168: F64
    """Expected units per hour-of-week (Mon 00:00 first), shape ``(168, S)``."""
    category_dow_hourly_pi: F64
    """Intraday hourly shares per group and weekday, shape ``(G, 7, 24)``, sum 1.0 over axis 2."""
    series_group_idx: I64
    """Mapping from series index to group index in ``[0, G)``, shape ``(S,)``."""
    group_categories: tuple[int, ...]
    """Category ID for groups ``0..G-2``, plus ``-1`` for the pooled fallback group."""
    fallback_series_count: int
    fallback_series_indices: tuple[int, ...]
    train_end_day: int
    instock_rule: str

    @classmethod
    def fit(
        cls,
        cohort: CohortData,
        *,
        min_category_series: int = MIN_CATEGORY_SERIES,
    ) -> SeasonalMeanBaseline:
        """Fit baseline strictly on ``days < cohort.splits.val_start``.

        Uses fully in-stock days (all 24 hours in stock). Series with zero fully in-stock train
        days fall back to all train days and are recorded in ``fallback_series_indices``.
        """
        val_start = cohort.splits.val_start
        train_start = cohort.splits.train_start
        if val_start <= train_start:
            raise ValueError(
                f"invalid train window [{train_start}, {val_start}); need val_start > train_start"
            )

        # Slice strictly to train days before any computation.
        hourly_train = np.asarray(
            cohort.hours_sale_units[:, train_start:val_start, :], dtype=np.float64
        )
        oos_train = np.asarray(cohort.oos[:, train_start:val_start, :], dtype=bool)
        dow_train = np.asarray(cohort.dow[train_start:val_start], dtype=np.int64) % DAYS_PER_WEEK
        cat = np.asarray(cohort.category_ids, dtype=np.int64)

        n_series = hourly_train.shape[0]
        daily_x = hourly_train.sum(axis=-1)
        ok = in_stock_day_mask(oos_train)

        ok_counts = ok.sum(axis=1)
        ok_sums = np.where(ok, daily_x, 0.0).sum(axis=1)
        all_means = daily_x.mean(axis=1)
        fallback_mask = ok_counts == 0
        fallback_indices = tuple(int(i) for i in np.nonzero(fallback_mask)[0])
        if fallback_indices:
            logger.warning(
                "SeasonalMeanBaseline fallback to all train days for %d/%d series "
                "with 0 fully in-stock days in [%d, %d)",
                len(fallback_indices),
                n_series,
                train_start,
                val_start,
            )
        daily_rate: F64 = np.where(
            fallback_mask,
            all_means,
            ok_sums / np.maximum(ok_counts, 1),
        ).astype(np.float64)

        # Category-pooled weekday factors, strictly using train-only daily_rate.
        safe_rate = np.where(daily_rate > 0.0, daily_rate, np.nan)
        rel = np.where(ok, daily_x / safe_rate[:, None], np.nan)
        global_week = np.ones(DAYS_PER_WEEK, dtype=np.float64)
        for d in range(DAYS_PER_WEEK):
            cols = dow_train == d
            if bool(cols.any()):
                slice_vals = rel[:, cols]
                finite = slice_vals[np.isfinite(slice_vals)]
                if finite.size > 0:
                    global_week[d] = float(finite.mean())
        if float(global_week.mean()) <= 0.0 or not np.isfinite(global_week).all():
            global_week = np.ones(DAYS_PER_WEEK, dtype=np.float64)
        else:
            global_week = global_week / float(global_week.mean())

        weekday_factor = np.tile(global_week, (n_series, 1))
        unique_cats, cat_counts = np.unique(cat, return_counts=True)
        own_cats = [
            int(c)
            for c, cnt in zip(unique_cats, cat_counts, strict=True)
            if cnt >= min_category_series
        ]
        for c in own_cats:
            rows = (cat == c) & (daily_rate > 0.0)
            if int(rows.sum()) < min_category_series:
                continue
            week = global_week.copy()
            for d in range(DAYS_PER_WEEK):
                cols = dow_train == d
                if bool(cols.any()):
                    vals = rel[rows][:, cols]
                    finite = vals[np.isfinite(vals)]
                    if finite.size > 0 and float(finite.mean()) > 0.0:
                        week[d] = float(finite.mean())
            week = week / float(week.mean())
            weekday_factor[cat == c] = week
        # Floor strictly at >0 so multiplicative targets x / (l28 * w) never divide by 0.
        weekday_factor = np.maximum(weekday_factor, 1e-3)
        weekday_factor = weekday_factor / weekday_factor.mean(axis=1, keepdims=True)

        # Category-dow intraday hourly profiles pi[g, dow, h], strictly from train days.
        cat_to_group = {c: g for g, c in enumerate(own_cats)}
        fallback_group = len(own_cats)
        n_groups = fallback_group + 1
        series_group_idx = np.array(
            [cat_to_group.get(int(c), fallback_group) for c in cat], dtype=np.int64
        )
        group_categories = (*own_cats, -1)

        uniform_24 = np.full(HOURS_PER_DAY, 1.0 / HOURS_PER_DAY, dtype=np.float64)
        global_ok_hours = hourly_train[ok]
        global_24 = (
            _normalize_profile_24(global_ok_hours.sum(axis=0), uniform_24)
            if global_ok_hours.shape[0] > 0
            else _normalize_profile_24(
                hourly_train.reshape(-1, HOURS_PER_DAY).sum(axis=0), uniform_24
            )
        )
        global_dow_pi = np.tile(global_24, (DAYS_PER_WEEK, 1))
        for d in range(DAYS_PER_WEEK):
            sel_ok = ok[:, dow_train == d]
            sel_h = hourly_train[:, dow_train == d, :]
            if bool(sel_ok.any()):
                global_dow_pi[d] = _normalize_profile_24(sel_h[sel_ok].sum(axis=0), global_24)

        pi = np.zeros((n_groups, DAYS_PER_WEEK, HOURS_PER_DAY), dtype=np.float64)
        for g in range(n_groups):
            g_rows = series_group_idx == g
            if not bool(g_rows.any()):
                pi[g] = global_dow_pi
                continue
            g_ok = ok[g_rows]
            g_h = hourly_train[g_rows]
            g_any_24 = (
                _normalize_profile_24(g_h[g_ok].sum(axis=0), global_24)
                if bool(g_ok.any())
                else global_24
            )
            for d in range(DAYS_PER_WEEK):
                d_cols = dow_train == d
                if bool(d_cols.any()) and bool(g_ok[:, d_cols].any()):
                    pi[g, d] = _normalize_profile_24(
                        g_h[:, d_cols, :][g_ok[:, d_cols]].sum(axis=0),
                        global_dow_pi[d] if g == fallback_group else g_any_24,
                    )
                else:
                    pi[g, d] = global_dow_pi[d] if g == fallback_group else g_any_24

        # Build exact hourly-of-week profile_168 (S, 168) and mean_table_168 (168, S).
        pi_s = pi[series_group_idx]  # (S, 7, 24)
        profile_168 = (HOURS_PER_DAY * weekday_factor[:, :, None] * pi_s).reshape(
            n_series, HOURS_PER_WEEK
        )
        mean_table_168 = ((daily_rate[:, None] / HOURS_PER_DAY) * profile_168).T.copy()

        return cls(
            daily_rate=daily_rate,
            weekday_factor=weekday_factor,
            profile_168=profile_168,
            mean_table_168=mean_table_168,
            category_dow_hourly_pi=pi,
            series_group_idx=series_group_idx,
            group_categories=group_categories,
            fallback_series_count=len(fallback_indices),
            fallback_series_indices=fallback_indices,
            train_end_day=val_start,
            instock_rule="all_24h",
        )

    def predict_daily_matrix(
        self,
        cohort: CohortData,
        *,
        end_day: int | None = None,
        covariate_mode: ForecastCovariateMode = "history_only",
    ) -> ForecastBundle:
        """Predict static train-only seasonal mean for days ``[0, end_day)``."""
        total_days = int(cohort.dow.shape[0])
        stop = total_days if end_day is None else int(end_day)
        if stop <= 0 or stop > total_days:
            raise ValueError(f"end_day={stop} out of range (0, {total_days}]")
        dow = np.asarray(cohort.dow[:stop], dtype=np.int64) % DAYS_PER_WEEK
        mean = self.daily_rate[:, None] * self.weekday_factor[:, dow]
        hourly = _disaggregate_hourly(mean, dow, self.category_dow_hourly_pi, self.series_group_idx)
        quantiles = {k: mean.copy() for k in QUANTILE_KEYS}
        return ForecastBundle(
            mean=mean,
            quantiles=quantiles,
            hourly_table=hourly,
            horizon_days=1,
            covariate_mode=covariate_mode,
            feature_names=(),
        )


def _build_feature_dict(
    *,
    daily_x: F64,
    ok: BoolArr,
    dow: I64,
    store_ids: I64,
    category_ids: I64,
    weekday_factor: F64,
    covariate_mode: ForecastCovariateMode,
    horizon_days: int,
    holiday_flag: F64 | None,
    discount: F64 | None,
    activity_flag: F64 | None,
    category_code_map: Mapping[int, int] | None = None,
    clearance_mask: BoolArr | None = None,
    weather_lag: Mapping[str, F64] | None = None,
) -> tuple[dict[str, F64], dict[str, int], F64, F64]:
    """Construct strictly causal feature matrices for days ``[0, D)``."""
    n_series, n_days = daily_x.shape
    gap = horizon_days
    dow_mod = dow % DAYS_PER_WEEK
    w_mat: F64 = weekday_factor[:, dow_mod]
    deseas = daily_x / w_mat

    if clearance_mask is not None:
        cm = np.asarray(clearance_mask, dtype=bool)
        if cm.shape != (n_series, n_days):
            raise ValueError(f"clearance_mask shape {cm.shape} != {(n_series, n_days)}")
        ok_regular: BoolArr = ok & (~cm)
    else:
        ok_regular = ok

    l28_raw = _trailing_mean(deseas, ok_regular, 28, gap)
    l28 = np.where(np.isfinite(l28_raw) & (l28_raw > 0.0), l28_raw, np.nan)

    # One-step lagged baseline so obs_ratio[u] reads only days <= u (never > u).
    l28_base_raw = _trailing_mean(deseas, ok_regular, 28, 1)
    l28_base = np.where(np.isfinite(l28_base_raw) & (l28_base_raw > 0.0), l28_base_raw, np.nan)
    obs_ratio = np.where(ok_regular & np.isfinite(l28_base), deseas / l28_base, np.nan)

    ratio_lags = sorted({gap, gap + 1, gap + 2, max(7, gap), max(14, gap)})
    feats: dict[str, F64] = {"log_l28": np.log(l28)}
    lag_map: dict[str, int] = {"log_l28": gap}

    for k in ratio_lags:
        name = f"r{k}"
        feats[name] = _lagged(obs_ratio, k)
        lag_map[name] = k

    for span in (3, 7, 14):
        name = f"m{span}_over_l28"
        feats[name] = _trailing_mean(deseas, ok_regular, span, gap) / l28
        lag_map[name] = gap

    # Own-store lagged store_day ratio (no cross-store pooling across other stores).
    feats["store_day"] = _lagged(_own_store_mean(obs_ratio, store_ids), gap)
    lag_map["store_day"] = gap

    oos_float = (~ok).astype(np.float64)
    all_true = np.ones_like(ok, dtype=bool)
    feats["sold_out_recently"] = _trailing_mean(oos_float, all_true, 7, gap)
    lag_map["sold_out_recently"] = gap

    feats["dow"] = np.broadcast_to(dow_mod.astype(np.float64)[None, :], (n_series, n_days)).copy()
    if category_code_map is not None:
        cat_codes = np.array(
            [float(category_code_map.get(int(c), -1)) for c in category_ids],
            dtype=np.float64,
        )
    else:
        cat_codes = category_ids.astype(np.float64)
    feats["category_id"] = np.broadcast_to(cat_codes[:, None], (n_series, n_days)).copy()

    if covariate_mode in _CAL_MODES:
        if holiday_flag is None:
            raise ValueError(f"holiday_flag is required for mode {covariate_mode!r}")
        feats["holiday_flag"] = np.asarray(holiday_flag, dtype=np.float64)
    if covariate_mode in _PROMO_MODES:
        if discount is None or activity_flag is None:
            raise ValueError(f"discount and activity_flag are required for {covariate_mode!r}")
        disc = np.asarray(discount, dtype=np.float64)
        disc_mean = _trailing_mean(disc, all_true, 28, gap)
        feats["discount"] = disc
        feats["discount_change"] = np.where(
            np.isfinite(disc_mean), disc / np.maximum(disc_mean, 1e-6), np.nan
        )
        feats["discount_step"] = disc - _lagged(disc, 1)
        feats["activity_flag"] = np.asarray(activity_flag, dtype=np.float64)
    if covariate_mode == "weather_lag1_ablation" and weather_lag is not None:
        for w_name, w_arr in sorted(weather_lag.items()):
            feats[w_name] = np.asarray(w_arr, dtype=np.float64)
            m = _LAG_NAME_RE.search(w_name)
            if m is not None:
                lag_map[w_name] = int(m.group(1) if m.group(1) is not None else m.group(2))

    validate_feature_columns(
        list(feats.keys()),
        covariate_mode,
        lag_map=lag_map,
        horizon_days=gap,
    )
    return feats, lag_map, l28, w_mat


def _stack_features(feats: Mapping[str, F64], feature_names: Sequence[str]) -> F64:
    return np.stack([feats[name] for name in feature_names], axis=-1).astype(np.float64, copy=False)


class LightGBMForecaster:
    """Strictly causal LightGBM Poisson ratio forecaster with val-calibrated quantiles."""

    def __init__(
        self,
        *,
        booster: lgb.Booster,
        baseline: SeasonalMeanBaseline,
        covariate_mode: ForecastCovariateMode,
        horizon_days: int,
        feature_names: tuple[str, ...],
        lag_map: dict[str, int],
        rate_tercile_edges: tuple[float, float],
        residual_quantiles_by_bucket: dict[int, dict[str, float]],
        global_residual_quantiles: dict[str, float],
        bucket_val_counts: dict[int, int],
        best_iteration: int,
        category_code_map: dict[int, int] | None = None,
        overdispersion: float = 0.09,
        diagnostics: dict[str, Any] | None = None,
    ) -> None:
        self.booster = booster
        self.baseline = baseline
        self.covariate_mode = covariate_mode
        self.horizon_days = horizon_days
        self.feature_names = feature_names
        self.lag_map = lag_map
        self.rate_tercile_edges = rate_tercile_edges
        self.residual_quantiles_by_bucket = residual_quantiles_by_bucket
        self.global_residual_quantiles = global_residual_quantiles
        self.bucket_val_counts = bucket_val_counts
        self.best_iteration = best_iteration
        self.category_code_map = (
            dict(category_code_map) if category_code_map is not None else {}
        )
        self.overdispersion = float(overdispersion)
        self.diagnostics = dict(diagnostics) if diagnostics is not None else {}

    @classmethod
    def fit(
        cls,
        cohort: CohortData,
        baseline: SeasonalMeanBaseline,
        covariate_mode: ForecastCovariateMode,
        *,
        horizon_days: int = 1,
        seed: int = 20261223,
        lgb_params: Mapping[str, Any] | None = None,
        clearance_mask: BoolArr | None = None,
        overdispersion: float | None = None,
        weather_lag: Mapping[str, F64] | None = None,
    ) -> LightGBMForecaster:
        """Fit on ``[fit_start, val_start)``, early-stop & calibrate on ``[val_start, eval_start)``.

        Evaluation days ``[eval_start, total_days)`` are sliced out before feature construction so
        they can never influence training, early stopping, or quantile calibration.
        """
        splits = cohort.splits
        eval_start = splits.eval_start
        fit_start = splits.fit_start
        val_start = splits.val_start
        if not (0 <= fit_start < val_start <= eval_start):
            raise ValueError(
                f"invalid splits: fit_start={fit_start}, val_start={val_start}, "
                f"eval_start={eval_start}"
            )
        if covariate_mode not in VALID_COVARIATE_MODES:
            raise ValueError(
                f"unknown covariate_mode {covariate_mode!r}; "
                f"expected {sorted(VALID_COVARIATE_MODES)}"
            )
        if isinstance(horizon_days, bool) or horizon_days < 1:
            raise ValueError(f"horizon_days must be an int >= 1, got {horizon_days!r}")

        # Slice strictly to [0, eval_start) so eval observations cannot enter fit/val/calibration.
        hourly_pre = np.asarray(cohort.hours_sale_units[:, :eval_start, :], dtype=np.float64)
        oos_pre = np.asarray(cohort.oos[:, :eval_start, :], dtype=bool)
        dow_pre = np.asarray(cohort.dow[:eval_start], dtype=np.int64)
        cat_ids = np.asarray(cohort.category_ids, dtype=np.int64)
        cat_code_map = {int(c): idx for idx, c in enumerate(sorted({int(x) for x in cat_ids}))}
        clearance_pre: BoolArr | None = None
        if clearance_mask is not None:
            cm_full = np.asarray(clearance_mask, dtype=bool)
            if cm_full.ndim != 2 or cm_full.shape[0] != cat_ids.shape[0]:
                raise ValueError(f"clearance_mask shape {cm_full.shape} incompatible with cohort")
            if cm_full.shape[1] < eval_start:
                raise ValueError(
                    f"clearance_mask length {cm_full.shape[1]} < eval_start={eval_start}"
                )
            clearance_pre = cm_full[:, :eval_start]
        holiday_pre = (
            np.asarray(cohort.holiday_flag[:, :eval_start], dtype=np.float64)
            if covariate_mode in _CAL_MODES else None
        )
        discount_pre = (
            np.asarray(cohort.discount[:, :eval_start], dtype=np.float64)
            if covariate_mode in _PROMO_MODES else None
        )
        activity_pre = (
            np.asarray(cohort.activity_flag[:, :eval_start], dtype=np.float64)
            if covariate_mode in _PROMO_MODES else None
        )
        wlag_pre = (
            {k: np.asarray(v[:, :eval_start], dtype=np.float64) for k, v in weather_lag.items()}
            if (covariate_mode == "weather_lag1_ablation" and weather_lag is not None) else None
        )
        daily_x = hourly_pre.sum(axis=-1)
        ok = in_stock_day_mask(oos_pre)
        ok_regular = ok & (~clearance_pre) if clearance_pre is not None else ok
        feats, lag_map, l28, w_mat = _build_feature_dict(
            daily_x=daily_x, ok=ok, dow=dow_pre,
            store_ids=np.asarray(cohort.store_ids, dtype=np.int64),
            category_ids=cat_ids, weekday_factor=baseline.weekday_factor,
            covariate_mode=covariate_mode, horizon_days=horizon_days,
            holiday_flag=holiday_pre, discount=discount_pre, activity_flag=activity_pre,
            category_code_map=cat_code_map, clearance_mask=clearance_pre, weather_lag=wlag_pre,
        )
        feature_names = tuple(feats.keys())
        stack = _stack_features(feats, feature_names)

        can = np.isfinite(l28) & (l28 > 0.0) & (w_mat > 0.0)
        denom = np.where(can, l28 * w_mat, 1.0)
        y = np.where(can, daily_x / denom, 0.0)

        day_idx = np.arange(eval_start)[None, :]
        fit_all_can = (day_idx >= fit_start) & (day_idx < val_start) & can
        val_all_can = (day_idx >= val_start) & (day_idx < eval_start) & can
        fit_mask = fit_all_can & ok_regular
        val_mask = val_all_can & ok_regular
        if not bool(fit_mask.any()):
            raise ValueError(
                f"no valid in-stock training rows in [{fit_start}, {val_start}) "
                f"for horizon_days={horizon_days}"
            )

        # Fit NB overdispersion strictly on train days when not explicitly supplied.
        ref = np.maximum(baseline.daily_rate[:, None], 0.0)
        if overdispersion is not None:
            fitted_phi = max(0.0, float(overdispersion))
            phi_source = "caller_supplied"
        else:
            mu_fit = np.maximum((ref * w_mat)[fit_mask], 1e-6)
            y_fit_units = daily_x[fit_mask]
            mom = ((y_fit_units - mu_fit) ** 2 - y_fit_units) / (mu_fit**2)
            finite_mom = mom[np.isfinite(mom)]
            if finite_mom.size > 0:
                fitted_phi = float(np.clip(float(finite_mom.mean()), 0.0, 2.0))
                phi_source = "train_mom"
            else:
                fitted_phi = 0.09
                phi_source = "fallback_default"

        # Sample weights strictly from train-only baseline.daily_rate and fitted overdispersion.
        weights = 1.0 / (1.0 / np.maximum(ref * w_mat, 0.3) + fitted_phi)

        fit_dropped = int((fit_all_can & (~ok_regular)).sum())
        fit_total = max(int(fit_all_can.sum()), 1)
        val_dropped = int((val_all_can & (~ok_regular)).sum())
        val_total = max(int(val_all_can.sum()), 1)
        mnar_active = bool(fit_dropped > 0 or val_dropped > 0)
        wlag_cols = [c for c in feature_names if _LAGGED_WEATHER_RE.fullmatch(c.lower())]
        diagnostics: dict[str, Any] = {
            "overdispersion": fitted_phi,
            "overdispersion_source": phi_source,
            "categorical_features": ["category_id"],
            "clearance_mask_applied": clearance_mask is not None,
            "weather_lag1_cols": wlag_cols,
            "weather_lag1_present": bool(wlag_cols),
            "mnar_complete_case_conditioning": mnar_active,
            "mnar_fit_dropped_rows": fit_dropped,
            "mnar_fit_dropped_share": fit_dropped / fit_total,
            "mnar_val_dropped_rows": val_dropped,
            "mnar_val_dropped_share": val_dropped / val_total,
            "mnar_complete_case_warning": (
                "Training and validation condition on complete-case in-stock days (fit_mask=ok); "
                "results may suffer MNAR selection bias under heavy stockouts."
                if mnar_active else ""
            ),
        }

        params = dict(DEFAULT_LGB_PARAMS)
        n_estimators = DEFAULT_N_ESTIMATORS
        early_stopping_rounds = DEFAULT_EARLY_STOPPING_ROUNDS
        if lgb_params is not None:
            for key, value in lgb_params.items():
                if key in ("n_estimators", "num_boost_round"):
                    n_estimators = int(value)
                elif key == "early_stopping_rounds":
                    early_stopping_rounds = int(value)
                else:
                    params[key] = value
        params.setdefault("seed", seed)
        params.setdefault("feature_fraction_seed", seed)
        params.setdefault("bagging_seed", seed)
        params.setdefault("data_random_seed", seed)

        cat_feats = [name for name in ("category_id",) if name in feature_names]
        train_ds = lgb.Dataset(
            stack[fit_mask],
            label=y[fit_mask],
            weight=weights[fit_mask],
            feature_name=list(feature_names),
            categorical_feature=cat_feats,
            free_raw_data=True,
        )

        if bool(val_mask.any()) and early_stopping_rounds > 0:
            val_ds = lgb.Dataset(
                stack[val_mask],
                label=y[val_mask],
                weight=weights[val_mask],
                reference=train_ds,
                feature_name=list(feature_names),
                free_raw_data=True,
            )
            booster = lgb.train(
                params,
                train_ds,
                num_boost_round=n_estimators,
                valid_sets=[val_ds],
                callbacks=[lgb.early_stopping(early_stopping_rounds, verbose=False)],
            )
            best_iter = int(booster.best_iteration) if booster.best_iteration > 0 else n_estimators
        else:
            logger.warning(
                "LightGBMForecaster skipping early stopping: val_mask has %d rows",
                int(val_mask.sum()),
            )
            booster = lgb.train(params, train_ds, num_boost_round=min(n_estimators, 50))
            best_iter = min(n_estimators, 50)

        # Calibrate multiplicative residuals strictly on [val_start, eval_start).
        pred_pre = baseline.daily_rate[:, None] * w_mat
        if bool(val_mask.any()):
            raw_mult = np.asarray(
                booster.predict(stack[val_mask], num_iteration=best_iter), dtype=np.float64
            )
            pred_pre[val_mask] = np.maximum(raw_mult * l28[val_mask] * w_mat[val_mask], 0.0)

        calib_mask = val_mask & np.isfinite(pred_pre) & (pred_pre > 1e-9)
        q_levels = [QUANTILE_LEVELS[k] for k in QUANTILE_KEYS]
        if bool(calib_mask.any()):
            all_ratios = daily_x[calib_mask] / pred_pre[calib_mask]
            global_vals = np.quantile(all_ratios, q_levels)
            global_q = {k: float(v) for k, v in zip(QUANTILE_KEYS, global_vals, strict=True)}
        else:
            global_q = {k: 1.0 for k in QUANTILE_KEYS}

        # Rate tercile boundaries strictly from train-only baseline.daily_rate.
        t1, t2 = (float(v) for v in np.quantile(baseline.daily_rate, [1.0 / 3.0, 2.0 / 3.0]))
        buckets = np.where(baseline.daily_rate <= t1, 0, np.where(baseline.daily_rate <= t2, 1, 2))
        bucket_mat = np.broadcast_to(buckets[:, None], daily_x.shape)

        q_by_bucket: dict[int, dict[str, float]] = {}
        bucket_counts: dict[int, int] = {}
        for b in (0, 1, 2):
            b_mask = calib_mask & (bucket_mat == b)
            cnt = int(b_mask.sum())
            bucket_counts[b] = cnt
            if cnt >= MIN_BUCKET_RESIDUALS:
                vals = np.quantile(daily_x[b_mask] / pred_pre[b_mask], q_levels)
                q_by_bucket[b] = {k: float(v) for k, v in zip(QUANTILE_KEYS, vals, strict=True)}
            else:
                q_by_bucket[b] = dict(global_q)

        return cls(
            booster=booster,
            baseline=baseline,
            covariate_mode=covariate_mode,
            horizon_days=horizon_days,
            feature_names=feature_names,
            lag_map=lag_map,
            rate_tercile_edges=(t1, t2),
            residual_quantiles_by_bucket=q_by_bucket,
            global_residual_quantiles=global_q,
            bucket_val_counts=bucket_counts,
            best_iteration=best_iter,
            category_code_map=cat_code_map,
            overdispersion=fitted_phi,
            diagnostics=diagnostics,
        )

    def _series_buckets(self) -> I64:
        t1, t2 = self.rate_tercile_edges
        rates = self.baseline.daily_rate
        out: I64 = np.where(rates <= t1, 0, np.where(rates <= t2, 1, 2)).astype(np.int64)
        return out

    def predict_daily_matrix(
        self,
        cohort: CohortData,
        *,
        end_day: int | None = None,
        clearance_mask: BoolArr | None = None,
        weather_lag: Mapping[str, F64] | None = None,
    ) -> ForecastBundle:
        """Predict daily means, calibrated quantiles, and hourly table for days ``[0, end_day)``.

        When ``end_day`` is provided, all input arrays are sliced to ``[:, :end_day]`` before
        constructing any feature so observations at or after ``end_day`` can never enter features.
        """
        total_days = int(cohort.dow.shape[0])
        stop = total_days if end_day is None else int(end_day)
        if stop <= 0 or stop > total_days:
            raise ValueError(f"end_day={stop} out of range (0, {total_days}]")

        hourly_in = np.asarray(cohort.hours_sale_units[:, :stop, :], dtype=np.float64)
        oos_in = np.asarray(cohort.oos[:, :stop, :], dtype=bool)
        dow_in = np.asarray(cohort.dow[:stop], dtype=np.int64)
        clearance_in: BoolArr | None = None
        if clearance_mask is not None:
            cm_full = np.asarray(clearance_mask, dtype=bool)
            if cm_full.shape[1] < stop:
                raise ValueError(f"clearance_mask length {cm_full.shape[1]} < end_day={stop}")
            clearance_in = cm_full[:, :stop]
        holiday_in = (
            np.asarray(cohort.holiday_flag[:, :stop], dtype=np.float64)
            if self.covariate_mode in _CAL_MODES else None
        )
        discount_in = (
            np.asarray(cohort.discount[:, :stop], dtype=np.float64)
            if self.covariate_mode in _PROMO_MODES else None
        )
        activity_in = (
            np.asarray(cohort.activity_flag[:, :stop], dtype=np.float64)
            if self.covariate_mode in _PROMO_MODES else None
        )
        wlag_in = (
            {k: np.asarray(v[:, :stop], dtype=np.float64) for k, v in weather_lag.items()}
            if (self.covariate_mode == "weather_lag1_ablation" and weather_lag is not None)
            else None
        )
        daily_x = hourly_in.sum(axis=-1)
        ok = in_stock_day_mask(oos_in)
        feats, _, l28, w_mat = _build_feature_dict(
            daily_x=daily_x, ok=ok, dow=dow_in,
            store_ids=np.asarray(cohort.store_ids, dtype=np.int64),
            category_ids=np.asarray(cohort.category_ids, dtype=np.int64),
            weekday_factor=self.baseline.weekday_factor,
            covariate_mode=self.covariate_mode, horizon_days=self.horizon_days,
            holiday_flag=holiday_in, discount=discount_in, activity_flag=activity_in,
            category_code_map=self.category_code_map or None,
            clearance_mask=clearance_in, weather_lag=wlag_in,
        )
        stack = _stack_features(feats, self.feature_names)
        static = self.baseline.daily_rate[:, None] * w_mat
        can = np.isfinite(l28) & (l28 > 0.0) & (w_mat > 0.0)

        mean = static.copy()
        if bool(can.any()):
            raw_mult = np.asarray(
                self.booster.predict(stack[can], num_iteration=self.best_iteration),
                dtype=np.float64,
            )
            preds = raw_mult * l28[can] * w_mat[can]
            mean[can] = np.where(np.isfinite(preds) & (preds >= 0.0), preds, static[can])

        buckets = self._series_buckets()
        quantiles: dict[str, F64] = {}
        for q_key in QUANTILE_KEYS:
            mult_vec = np.array(
                [self.residual_quantiles_by_bucket[int(b)][q_key] for b in buckets],
                dtype=np.float64,
            )
            quantiles[q_key] = np.maximum(mean * mult_vec[:, None], 0.0)

        hourly_table = _disaggregate_hourly(
            mean,
            dow_in,
            self.baseline.category_dow_hourly_pi,
            self.baseline.series_group_idx,
        )
        return ForecastBundle(
            mean=mean,
            quantiles=quantiles,
            hourly_table=hourly_table,
            horizon_days=self.horizon_days,
            covariate_mode=self.covariate_mode,
            feature_names=self.feature_names,
            diagnostics=dict(self.diagnostics),
        )


def _pinball_loss(y: F64, q_hat: F64, tau: float) -> float:
    diff = y - q_hat
    loss = np.where(diff >= 0.0, tau * diff, (tau - 1.0) * diff)
    return float(loss.mean()) if loss.size > 0 else 0.0


def _subset_metrics(
    y: F64,
    f: F64,
    base_f: F64,
    quantiles: Mapping[str, F64],
    mask: BoolArr,
    train_ref: F64,
    store_ids: I64,
) -> dict[str, Any]:
    n_obs = int(mask.sum())
    if n_obs == 0:
        return {"n_obs": 0}

    yv = y[mask]
    fv = f[mask]
    bv = base_f[mask]
    y_sum = float(yv.sum())
    wape = float(np.abs(yv - fv).sum() / y_sum) if y_sum > 0.0 else 0.0
    base_wape = float(np.abs(yv - bv).sum() / y_sum) if y_sum > 0.0 else 0.0
    signed_bias = float((fv - yv).sum() / y_sum) if y_sum > 0.0 else 0.0

    # Excess variance normalized strictly by train-only static mean (no 90-day leakage).
    ref_mat = np.broadcast_to(np.maximum(train_ref[:, None], 1e-9), y.shape)
    ev_model_mat = ((y - f) / ref_mat) ** 2 - y / (ref_mat**2)
    ev_base_mat = ((y - base_f) / ref_mat) ** 2 - y / (ref_mat**2)
    ev_model = float(ev_model_mat[mask].mean())
    ev_base = float(ev_base_mat[mask].mean())
    ev_delta = ev_model - ev_base
    ev_reduction: float | None = (1.0 - ev_model / ev_base) if ev_base > 1e-12 else None

    unique_stores = np.unique(store_ids)
    store_ev_vals: list[float] = []
    store_base_vals: list[float] = []
    for st in unique_stores:
        s_mask = mask & (store_ids[:, None] == st)
        if bool(s_mask.any()):
            store_ev_vals.append(float(ev_model_mat[s_mask].mean()))
            store_base_vals.append(float(ev_base_mat[s_mask].mean()))
    ev_store_mean = float(np.mean(store_ev_vals)) if store_ev_vals else 0.0
    ev_base_store_mean = float(np.mean(store_base_vals)) if store_base_vals else 0.0

    out: dict[str, Any] = {
        "n_obs": n_obs,
        "mean_actual": float(yv.mean()),
        "mean_pred": float(fv.mean()),
        "wape": wape,
        "baseline_wape": base_wape,
        "signed_bias": signed_bias,
        "excess_variance": ev_model,
        "excess_variance_baseline": ev_base,
        "excess_variance_delta": ev_delta,
        "excess_variance_reduction": ev_reduction,
        "excess_variance_store_equal_mean": ev_store_mean,
        "excess_variance_baseline_store_equal_mean": ev_base_store_mean,
        "store_count": len(store_ev_vals),
        "excess_variance_note": (
            "Normalized by train-only static daily mean (eliminates foresight.py 90-day leakage); "
            "excess_variance_reduction is None when baseline excess variance <= 0 (no sign flip); "
            "store-equal mean averages per-store excess variance."
        ),
        "pinball_q30": _pinball_loss(yv, quantiles["q30"][mask], 0.30),
        "pinball_q40": _pinball_loss(yv, quantiles["q40"][mask], 0.40),
        "pinball_q50": _pinball_loss(yv, quantiles["q50"][mask], 0.50),
        "pinball_q80": _pinball_loss(yv, quantiles["q80"][mask], 0.80),
        "pinball_q90": _pinball_loss(yv, quantiles["q90"][mask], 0.90),
        "coverage_q30_upper": float((yv <= quantiles["q30"][mask]).mean()),
        "coverage_q40_upper": float((yv <= quantiles["q40"][mask]).mean()),
        "coverage_q50_upper": float((yv <= quantiles["q50"][mask]).mean()),
        "coverage_q70_upper": float((yv <= quantiles["q70"][mask]).mean()),
        "coverage_q80_upper": float((yv <= quantiles["q80"][mask]).mean()),
        "coverage_q90_upper": float((yv <= quantiles["q90"][mask]).mean()),
        "coverage_q95_upper": float((yv <= quantiles["q95"][mask]).mean()),
    }
    return out


def evaluate_forecasts(
    bundle: ForecastBundle,
    cohort: CohortData,
    recovered: RecoveredDemand,
    *,
    eval_start: int,
    eval_end: int,
    baseline_daily_mean: F64,
    eval_oos_mask: BoolArr | None = None,
    train_daily_rate: F64 | None = None,
) -> dict[str, Any]:
    """Evaluate ``bundle`` on ``[eval_start, eval_end)``, separating in-stock and all days.

    ``baseline_daily_mean`` may be shape ``(S,)`` (train-only daily rate) or ``(S, D)`` /
    ``(S, eval_end - eval_start)`` (train-only static weekday-adjusted daily forecast).
    ``train_daily_rate`` optionally supplies the explicit train-only ``(S,)`` denominator for
    excess-variance normalization so eval-window weekday mix never leaks into ``train_ref``.
    ``eval_oos_mask`` optionally supplies the original raw ``(S, D, 24)`` or
    ``(S, eval_end - eval_start, 24)`` out-of-stock mask so callers passing a recovered-demand
    ``cohort`` still score ``in_stock`` (all 24h) and ``stock_hour6_22_in_stock`` (hours 6..22
    inclusive) strictly on genuinely uncensored days.
    Coverage metrics are one-sided upper empirical coverage ``P(y <= q_k)`` for each quantile key.
    """
    n_eval = eval_end - eval_start
    if n_eval <= 0:
        raise ValueError(f"empty eval window [{eval_start}, {eval_end})")

    obs_x = np.asarray(cohort.hours_sale_units[:, eval_start:eval_end, :], dtype=np.float64).sum(
        axis=-1
    )
    rec_x = np.asarray(recovered.daily_units[:, eval_start:eval_end], dtype=np.float64)
    n_series = obs_x.shape[0]
    if eval_oos_mask is None:
        oos_eval = np.asarray(cohort.oos[:, eval_start:eval_end, :], dtype=bool)
    else:
        raw_mask = np.asarray(eval_oos_mask, dtype=bool)
        if (
            raw_mask.ndim != 3
            or raw_mask.shape[0] != n_series
            or raw_mask.shape[2] != HOURS_PER_DAY
        ):
            raise ValueError(
                f"eval_oos_mask must have shape ({n_series}, D, {HOURS_PER_DAY}), "
                f"got {raw_mask.shape}"
            )
        if raw_mask.shape[1] == n_eval:
            oos_eval = raw_mask
        elif raw_mask.shape[1] >= eval_end:
            oos_eval = raw_mask[:, eval_start:eval_end, :]
        else:
            raise ValueError(
                f"eval_oos_mask length {raw_mask.shape[1]} shorter than eval_end={eval_end}"
            )

    ok_eval = in_stock_day_mask(oos_eval)
    ok_6_22_eval: BoolArr = np.asarray(~oos_eval[:, :, 6:23].any(axis=-1), dtype=bool)
    all_eval = np.ones_like(ok_eval, dtype=bool)
    f_eval = np.asarray(bundle.mean[:, eval_start:eval_end], dtype=np.float64)
    q_eval = {
        k: np.asarray(bundle.quantiles[k][:, eval_start:eval_end], dtype=np.float64)
        for k in QUANTILE_KEYS
    }

    base_arr = np.asarray(baseline_daily_mean, dtype=np.float64)
    train_ref_source = "baseline_1d"
    if base_arr.ndim == 1:
        if base_arr.shape != (n_series,):
            raise ValueError(f"1D baseline_daily_mean shape {base_arr.shape} != ({n_series},)")
        base_eval = np.broadcast_to(base_arr[:, None], obs_x.shape).copy()
        train_ref = base_arr
    elif base_arr.ndim == 2 and base_arr.shape[0] == n_series and base_arr.shape[1] == n_eval:
        base_eval = base_arr
        if train_daily_rate is not None:
            train_ref = np.asarray(train_daily_rate, dtype=np.float64)
            train_ref_source = "explicit_train_daily_rate"
        else:
            train_ref = np.asarray(
                cohort.hours_sale_units[:, :eval_start, :].sum(axis=-1).mean(axis=1),
                dtype=np.float64,
            )
            train_ref_source = "pre_eval_history_mean"
    elif base_arr.ndim == 2 and base_arr.shape[0] == n_series and base_arr.shape[1] >= eval_end:
        base_eval = base_arr[:, eval_start:eval_end]
        if train_daily_rate is not None:
            train_ref = np.asarray(train_daily_rate, dtype=np.float64)
            train_ref_source = "explicit_train_daily_rate"
        else:
            train_ref = base_arr[:, :eval_start].mean(axis=1)
            train_ref_source = "pre_eval_baseline_mean"
    else:
        raise ValueError(f"unexpected baseline_daily_mean shape {base_arr.shape}")

    if train_daily_rate is not None:
        tr = np.asarray(train_daily_rate, dtype=np.float64)
        if tr.shape != (n_series,):
            raise ValueError(f"train_daily_rate shape {tr.shape} != ({n_series},)")
        train_ref = tr
        train_ref_source = "explicit_train_daily_rate"

    store_ids = np.asarray(cohort.store_ids, dtype=np.int64)
    return {
        "eval_start": eval_start,
        "eval_end": eval_end,
        "horizon_days": bundle.horizon_days,
        "covariate_mode": bundle.covariate_mode,
        "censoring_mode": recovered.mode,
        "feature_names": list(bundle.feature_names),
        "train_ref_source": train_ref_source,
        "signed_bias_convention": "sum(pred - actual) / sum(actual)",
        "coverage_convention": "one_sided_upper: mean(actual <= quantile)",
        "in_stock": _subset_metrics(
            obs_x, f_eval, base_eval, q_eval, ok_eval, train_ref, store_ids
        ),
        "stock_hour6_22_in_stock": _subset_metrics(
            obs_x, f_eval, base_eval, q_eval, ok_6_22_eval, train_ref, store_ids
        ),
        "all_days": _subset_metrics(
            rec_x, f_eval, base_eval, q_eval, all_eval, train_ref, store_ids
        ),
    }
