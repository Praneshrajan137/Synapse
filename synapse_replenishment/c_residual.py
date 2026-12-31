"""Quarantined optional C-Residual (DeepStock bounded multiplier policy) inference + checkpoint.

Training/counterfactual snapshot loop is archived at
``archive/replenishment_benchmarks/c_residual_trainer.py``.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import TYPE_CHECKING, Any, Final, NoReturn

import numpy as np
import numpy.typing as npt
import torch
import torch.nn as nn

from synapse_kernel.release.integrity import canonical_sha256
from synapse_replenishment.b_opt import (
    F64,
    I64,
    BoolArr,
    _cum_hourly,
    _norm_factors,
    _pad_hourly,
)
from synapse_replenishment.policies import (
    expected_outdating_from_cum,
    project_to_case_pack,
    protection_hours_table,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from synapse_replenishment.env import V2Observation
    from synapse_replenishment.manifest import SupplierSpec
    from synapse_replenishment.tape import CovariateMode

__all__ = [
    "DEFAULT_ALPHA_GRID",
    "HISTORY_ONLY_FEATURE_NAMES",
    "NULL_ALPHA_INDEX",
    "PROMO_FEATURE_NAMES",
    "DeepStockResidualPolicy",
    "ResidualPolicyNet",
    "extract_decision_features",
    "load_checkpoint",
    "make_residual_policy_from_checkpoint",
    "save_checkpoint",
]

F32 = npt.NDArray[np.float32]

DEFAULT_ALPHA_GRID: Final[tuple[float, ...]] = (
    0.50,
    0.65,
    0.80,
    0.90,
    1.00,
    1.10,
    1.25,
    1.40,
    1.60,
    1.85,
)
NULL_ALPHA_INDEX: Final[int] = 4
HISTORY_ONLY_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "log1p_mu_window",
    "log1p_mu_daily_item",
    "spread_q90_q50",
    "spread_q50_q30",
    "on_hand_norm",
    "on_order_norm",
    "ip_norm",
    "expiring_soon_share",
    "expiring_next_delivery_share",
    "shelf_life_days_norm",
    "lead_time_hours_norm",
    "fresh_case_cover",
    "log1p_case_pack",
    "dow_sin",
    "dow_cos",
    "hour_of_day_norm",
    "recent_soldout_frac",
    "b1_outdating_norm",
)
PROMO_FEATURE_NAMES: Final[tuple[str, ...]] = ("discount_p0", "activity_p0")
_CKPT_VER: Final[int] = 1
_EMA_ALPHA: Final[float] = 0.25


def _cjson(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _reject_const(tok: str) -> NoReturn:
    raise ValueError(f"non-finite JSON constant {tok!r} forbidden")


def _feature_names_for_mode(mode: CovariateMode) -> tuple[str, ...]:
    if mode == "promo_known_hypothetical":
        return (*HISTORY_ONLY_FEATURE_NAMES, *PROMO_FEATURE_NAMES)
    return HISTORY_ONLY_FEATURE_NAMES


def _update_soldout_ema_state(
    obs: V2Observation,
    *,
    zero_ema: F64,
    prev_oh: I64,
    prev_qty: I64 | None,
    prev_hte: I64 | None,
    has_prev: bool,
) -> tuple[F64, I64, I64, I64]:
    """Update causal sold-out EMA without double-subtracting FIFO-sold expiring units."""
    oh_tot = obs.on_hand.sum(axis=-1)
    if has_prev and prev_qty is not None and prev_hte is not None:
        dt = int(obs.sales.shape[0])
        sold_tot = obs.sales.sum(axis=0)
        rec = (obs.receipts[:dt] if obs.receipts.shape[0] > dt else obs.receipts).sum(axis=0)
        raw_exp = np.where((prev_qty > 0) & (prev_hte >= 0) & (prev_hte <= dt), prev_qty, 0).sum(-1)
        exp_est = np.minimum(raw_exp, np.maximum(prev_oh - sold_tot, 0))
        non_exp = np.maximum(prev_oh - exp_est, 0) + rec
        hit_zero = (sold_tot > 0) & (non_exp > 0) & (sold_tot >= non_exp)
    else:
        hit_zero = np.zeros(oh_tot.shape, dtype=bool)
    ema = (1.0 - _EMA_ALPHA) * zero_ema + _EMA_ALPHA * hit_zero.astype(float)
    return ema, oh_tot.copy(), obs.on_hand.copy(), obs.hours_to_expiry.copy()


def extract_decision_features(
    obs: V2Observation,
    *,
    deciding: BoolArr,
    mu_window: F64,
    mu_daily_item: F64,
    expected_outdating: F64,
    shelf_life_hours: I64,
    lead_time_hours: I64,
    recent_soldout_frac: F64,
    quantile_ratios: Mapping[str, F64] | None = None,
    covariate_mode: CovariateMode = "history_only",
) -> F64:
    """Build strictly causal feature matrix ``(I, d_in)``."""
    n = int(deciding.shape[0])
    out = np.zeros((n, len(_feature_names_for_mode(covariate_mode))), dtype=np.float64)
    if not bool(deciding.any()):
        return out
    mw = np.maximum(np.asarray(mu_window, float), 0.0)
    md = np.maximum(np.asarray(mu_daily_item, float), 0.0)
    dm = np.maximum(mw, 1.0)
    if quantile_ratios is not None:
        q30 = np.asarray(quantile_ratios.get("q30", np.ones(n)), float)
        q50 = np.asarray(quantile_ratios.get("q50", np.ones(n)), float)
        q90 = np.asarray(quantile_ratios.get("q90", np.ones(n)), float)
        s90, s30 = (mw * (q90 - q50)) / dm, (mw * (q50 - q30)) / dm
    else:
        s90, s30 = np.zeros(n), np.zeros(n)
    oh, hte = obs.on_hand.astype(float), obs.hours_to_expiry
    oh_t, oo_t = oh.sum(axis=-1), obs.open_qty.sum(axis=-1).astype(float)
    lt = np.asarray(lead_time_hours, float)
    sl_d, cp = np.asarray(shelf_life_hours, float) / 24.0, obs.case_pack.astype(float)
    ang = 2.0 * math.pi * float(obs.day_of_week) / 7.0
    exp_soon = np.where((oh > 0) & (hte >= 0) & (hte <= lt[:, None] + 24.0), oh, 0.0).sum(-1)
    exp_next = np.where((oh > 0) & (hte >= 0) & (hte <= lt[:, None]), oh, 0.0).sum(-1)
    out[:, :18] = np.column_stack(
        [
            np.log1p(mw),
            np.log1p(md),
            np.clip(s90, -10.0, 20.0),
            np.clip(s30, -10.0, 20.0),
            np.clip(oh_t / dm, 0.0, 50.0),
            np.clip(oo_t / dm, 0.0, 50.0),
            np.clip((oh_t + oo_t) / dm, 0.0, 50.0),
            np.clip(exp_soon / np.maximum(oh_t, 1.0), 0.0, 1.0),
            np.clip(exp_next / np.maximum(oh_t, 1.0), 0.0, 1.0),
            sl_d / 5.0,
            lt / 12.0,
            np.clip(cp / np.maximum(md * sl_d, 0.1), 0.0, 50.0),
            np.log1p(cp),
            np.full(n, math.sin(ang)),
            np.full(n, math.cos(ang)),
            np.full(n, float(obs.hour_of_day) / 24.0),
            np.clip(np.asarray(recent_soldout_frac, float), 0.0, 1.0),
            np.clip(np.asarray(expected_outdating, float) / dm, 0.0, 50.0),
        ]
    )
    if covariate_mode == "promo_known_hypothetical":
        cov = obs.covariates
        if cov is None or "discount_p0" not in cov or "activity_p0" not in cov:
            raise ValueError("promo_known_hypothetical requires discount_p0 and activity_p0")
        out[:, 18] = np.clip(np.asarray(cov["discount_p0"], float), 0.0, 5.0)
        out[:, 19] = np.clip(np.asarray(cov["activity_p0"], float), 0.0, 5.0)
    return np.where(np.isfinite(out), out, 0.0)


class ResidualPolicyNet(nn.Module):
    """Compact CPU-friendly shared MLP outputting logits over ``alpha_grid``."""

    def __init__(
        self,
        d_in: int,
        n_actions: int,
        *,
        hidden1: int = 64,
        hidden2: int = 32,
        dropout: float = 0.1,
    ) -> None:
        super().__init__()
        self.d_in, self.n_actions = int(d_in), int(n_actions)
        self.hidden1, self.hidden2, self.dropout_rate = int(hidden1), int(hidden2), float(dropout)
        self.net = nn.Sequential(
            nn.Linear(self.d_in, self.hidden1),
            nn.LayerNorm(self.hidden1),
            nn.SiLU(),
            nn.Dropout(self.dropout_rate),
            nn.Linear(self.hidden1, self.hidden2),
            nn.LayerNorm(self.hidden2),
            nn.SiLU(),
            nn.Dropout(self.dropout_rate),
            nn.Linear(self.hidden2, self.n_actions),
        )
        if isinstance(fl := self.net[-1], nn.Linear):
            nn.init.normal_(fl.weight, mean=0.0, std=0.01)
            nn.init.zeros_(fl.bias)

    def forward(self, x: Any) -> Any:
        return self.net(x)


class DeepStockResidualPolicy:
    """``C-Residual`` bounded multiplier policy splitting pack rounding and alpha-bound clips."""

    def __init__(
        self,
        suppliers: Sequence[SupplierSpec],
        item_supplier: I64,
        shelf_life_hours: I64,
        *,
        net: ResidualPolicyNet | None = None,
        feat_mean: F64 | None = None,
        feat_std: F64 | None = None,
        alpha_grid: Sequence[float] = DEFAULT_ALPHA_GRID,
        factors: F64 | float = 1.0,
        hourly_forecast: F64 | None = None,
        hourly_by_decision: Mapping[int, F64] | Callable[[int, V2Observation], F64] | None = None,
        quantile_ratios: Mapping[str, F64] | None = None,
        covariate_mode: CovariateMode = "history_only",
        sim_start_offset: int = 0,
        waste_aware: bool = True,
        pack_mode: str = "nearest",
        tail_mean_168: F64 | None = None,
        day_of_week_start: int = 0,
        force_null: bool = False,
    ) -> None:
        if (hourly_forecast is None) == (hourly_by_decision is None):
            raise ValueError("provide exactly one of hourly_forecast or hourly_by_decision")
        grid = tuple(float(a) for a in alpha_grid)
        nulls = [i for i, a in enumerate(grid) if math.isclose(a, 1.0, abs_tol=1e-12)]
        if not nulls or (not force_null and (net is None or feat_mean is None or feat_std is None)):
            raise ValueError("alpha_grid needs 1.00 and net/scaler required unless force_null")
        sup_idx = np.asarray(item_supplier, np.int64)
        n = int(sup_idx.shape[0])
        self._n_items, self._items, self.suppliers = n, np.arange(n), tuple(suppliers)
        self.item_supplier = sup_idx.copy()
        self.shelf_life_hours = np.asarray(shelf_life_hours, np.int64).copy()
        self.lead_times = np.array(
            [self.suppliers[int(s)].lead_time_hours for s in sup_idx], np.int64
        )
        self.protection = protection_hours_table(self.suppliers, sup_idx)
        self.factors = _norm_factors(factors, n)
        self.alpha_grid, self.alpha_arr, self.null_idx = grid, np.asarray(grid, float), nulls[0]
        self.covariate_mode, self.force_null = covariate_mode, bool(force_null)
        self.waste_aware, self.pack_mode = bool(waste_aware), pack_mode
        self.quantile_ratios = quantile_ratios
        self._sim_start_offset, self._elapsed_hours = int(sim_start_offset), int(sim_start_offset)
        self._hourly_by_decision = hourly_by_decision
        self._cum_by_decision = (
            {int(k): _cum_hourly(np.asarray(v, float)) for k, v in hourly_by_decision.items()}
            if (hourly_by_decision is not None and not callable(hourly_by_decision))
            else None
        )
        self._cum = (
            _cum_hourly(_pad_hourly(hourly_forecast, tail_mean_168, day_of_week_start, n))
            if hourly_forecast is not None
            else None
        )
        self.net = net
        if self.net is not None:
            self.net.eval()
        self.feat_mean: F32 | None = (
            np.asarray(feat_mean, np.float32).copy() if feat_mean is not None else None
        )
        self.feat_std: F32 | None = (
            np.where(np.asarray(feat_std, float) > 1e-8, feat_std, 1.0).astype(np.float32)
            if feat_std is not None
            else None
        )
        self._reset_state(n)

    def _reset_state(self, n: int) -> None:
        self._zero_ema: F64 = np.zeros(n)
        self._prev_oh: I64 = np.zeros(n, np.int64)
        self._prev_qty: I64 | None = None
        self._prev_hte: I64 | None = None
        self._has_prev = False
        self._n_decisions = self._n_overrides = self._n_pack_rounded = 0
        self._n_alpha_bound = self._n_fallbacks = 0
        self._alpha_sum, self._action_counts = 0.0, [0] * len(self.alpha_grid)
        self.last_decision_meta: dict[str, npt.NDArray[Any]] | None = None
        self.last_alphas: F64 | None = None

    def start(self, n_items: int) -> None:
        if n_items != self._n_items:
            raise ValueError(f"expected {self._n_items} items, got {n_items}")
        self._elapsed_hours = self._sim_start_offset
        self._reset_state(n_items)

    def diagnostics(self) -> dict[str, Any]:
        """Return override, ``pack_rounded_rate``, ``alpha_bound_rate``, fallback, and counts."""
        n = self._n_decisions
        return {
            "n_decisions": n,
            "override_rate": (self._n_overrides / n) if n else 0.0,
            "pack_rounded_rate": (self._n_pack_rounded / n) if n else 0.0,
            "alpha_bound_rate": (self._n_alpha_bound / n) if n else 0.0,
            "fallback_rate": (self._n_fallbacks / n) if n else 0.0,
            "alpha_mean": (self._alpha_sum / n) if n else 1.0,
            "action_counts": list(self._action_counts),
            "alpha_grid": list(self.alpha_grid),
        }

    def decide(self, obs: V2Observation) -> I64:
        self._elapsed_hours += int(obs.sales.shape[0])
        self._zero_ema, self._prev_oh, self._prev_qty, self._prev_hte = _update_soldout_ema_state(
            obs,
            zero_ema=self._zero_ema,
            prev_oh=self._prev_oh,
            prev_qty=self._prev_qty,
            prev_hte=self._prev_hte,
            has_prev=self._has_prev,
        )
        self._has_prev = True
        dec = np.asarray(obs.deciding, bool)
        hrs = np.where(dec, self.protection[:, obs.hour_of_day], 0)
        if self._cum is not None:
            cum, sc = self._cum, self._elapsed_hours
        elif self._cum_by_decision is not None:
            cum, sc = self._cum_by_decision[self._elapsed_hours], 0
        else:
            assert callable(self._hourly_by_decision)
            raw_h = np.asarray(self._hourly_by_decision(self._elapsed_hours, obs), float)
            cum, sc = _cum_hourly(raw_h), 0
        mt = int(cum.shape[0]) - 1
        sc = min(max(sc, 0), mt)
        mu_w = cum[np.minimum(sc + hrs, mt), self._items] - cum[sc, self._items]
        mu_d = np.maximum(cum[min(sc + 24, mt), self._items] - cum[sc, self._items], 0.0)
        fac = self.factors[:, obs.hour_of_day // 4]
        pos = (obs.on_hand.sum(-1) + obs.open_qty.sum(-1)).astype(np.int64)
        outd = (
            expected_outdating_from_cum(cum, sc, obs.on_hand, obs.hours_to_expiry)
            if self.waste_aware
            else np.zeros(self._n_items)
        )
        a_idx = np.full(self._n_items, self.null_idx, np.int64)
        if not self.force_null and bool(dec.any()):
            assert self.net is not None and self.feat_mean is not None and self.feat_std is not None
            dp = np.nonzero(dec)[0]
            feats = extract_decision_features(
                obs,
                deciding=dec,
                mu_window=mu_w,
                mu_daily_item=mu_d,
                expected_outdating=outd,
                shelf_life_hours=self.shelf_life_hours,
                lead_time_hours=self.lead_times,
                recent_soldout_frac=self._zero_ema,
                quantile_ratios=self.quantile_ratios,
                covariate_mode=self.covariate_mode,
            )
            xn = np.clip((feats[dp].astype(np.float32) - self.feat_mean) / self.feat_std, -8.0, 8.0)
            with torch.no_grad():
                logits = self.net(torch.from_numpy(xn)).cpu().numpy()
            a_idx[dp] = np.argmax(logits, axis=1).astype(np.int64)
        alphas = np.where(dec, self.alpha_arr[a_idx], 1.0)
        scaled = np.where(alphas == 1.0, fac * mu_w, alphas * (fac * mu_w))
        tgt = np.where(dec, np.ceil(scaled).astype(np.int64), 0)
        raw_step = np.ceil(tgt - pos + outd) if self.waste_aware else (tgt - pos)
        raw = np.where(dec, np.maximum(0, raw_step), 0).astype(np.int64)
        fb = dec & (~np.asarray(obs.data_quality_ok, bool))
        cp = np.asarray(obs.case_pack, np.int64)
        proj = np.where(
            dec, project_to_case_pack(np.where(fb, 0, raw).astype(np.int64), cp, self.pack_mode), 0
        ).astype(np.int64)
        max_a = len(self.alpha_grid) - 1
        for ri in np.nonzero(dec)[0]:
            i, ai = int(ri), int(a_idx[int(ri)])
            self._n_decisions += 1
            self._action_counts[ai] += 1
            self._alpha_sum += float(alphas[i])
            self._n_overrides += int(ai != self.null_idx)
            self._n_fallbacks += int(bool(fb[i]))
            self._n_pack_rounded += int(int(proj[i]) != int(raw[i]))
            self._n_alpha_bound += int(ai == 0 or ai == max_a)
        self.last_alphas = alphas.copy()
        self.last_decision_meta = {
            "raw_order": raw.copy(),
            "used_fallback": fb.copy(),
            "forecast_mu": np.where(dec, mu_w, 0.0).astype(float),
            "forecast_q": np.where(dec, scaled, 0.0).astype(float),
            "expected_outdating": np.where(dec, outd, 0.0).astype(float),
        }
        return proj


def save_checkpoint(
    path: Path,
    net: ResidualPolicyNet,
    *,
    feat_mean: F64,
    feat_std: F64,
    alpha_grid: Sequence[float],
    feature_names: Sequence[str],
    covariate_mode: CovariateMode,
    metadata: Mapping[str, Any] | None = None,
) -> str:
    """Save ``ResidualPolicyNet`` to canonical integrity-checked JSON."""
    exp_names = _feature_names_for_mode(covariate_mode)
    if tuple(str(f) for f in feature_names) != exp_names or len(exp_names) != net.d_in:
        raise ValueError("feature_names / d_in mismatch")
    mf, sf = np.asarray(feat_mean, np.float32), np.asarray(feat_std, np.float32)
    if not bool(np.isfinite(mf).all() and np.isfinite(sf).all() and (sf > 0).all()):
        raise ValueError("invalid checkpoint scaler")
    sd = {
        str(k): v.detach().cpu().numpy().astype(np.float32).tolist()
        for k, v in net.state_dict().items()
    }
    payload: dict[str, Any] = {
        "format_version": _CKPT_VER,
        "architecture": {
            "d_in": net.d_in,
            "hidden1": net.hidden1,
            "hidden2": net.hidden2,
            "n_actions": net.n_actions,
            "dropout": net.dropout_rate,
        },
        "alpha_grid": [float(a) for a in alpha_grid],
        "feature_names": list(exp_names),
        "covariate_mode": str(covariate_mode),
        "feat_mean": mf.tolist(),
        "feat_std": sf.tolist(),
        "state_dict": sd,
        "metadata": dict(metadata or {}),
    }
    env = {**payload, "payload_sha256": hashlib.sha256(_cjson(payload).encode()).hexdigest()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_cjson(env) + "\n", encoding="utf-8", newline="\n")
    return canonical_sha256(path)


def load_checkpoint(path: Path, *, expected_file_sha256: str | None = None) -> dict[str, Any]:
    """Load and SHA-256 verify a checkpoint produced by :func:`save_checkpoint`."""
    if expected_file_sha256 is not None and canonical_sha256(path) != expected_file_sha256:
        raise ValueError(f"checkpoint file SHA-256 mismatch at {path}")
    raw = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_const)
    payload = {k: v for k, v in raw.items() if k != "payload_sha256"}
    sha = hashlib.sha256(_cjson(payload).encode()).hexdigest()
    if not raw.get("payload_sha256") or sha != raw["payload_sha256"]:
        raise ValueError(f"checkpoint payload integrity mismatch at {path}")
    a = payload["architecture"]
    net = ResidualPolicyNet(
        int(a["d_in"]),
        int(a["n_actions"]),
        hidden1=int(a["hidden1"]),
        hidden2=int(a["hidden2"]),
        dropout=float(a["dropout"]),
    )
    sd = {
        k: torch.from_numpy(np.asarray(v, np.float32).copy())
        for k, v in payload["state_dict"].items()
    }
    net.load_state_dict(sd, strict=True)
    net.eval()
    return {
        "net": net,
        "feat_mean": np.asarray(payload["feat_mean"], np.float32),
        "feat_std": np.asarray(payload["feat_std"], np.float32),
        "alpha_grid": tuple(float(x) for x in payload["alpha_grid"]),
        "feature_names": tuple(str(x) for x in payload["feature_names"]),
        "covariate_mode": payload["covariate_mode"],
        "metadata": dict(payload.get("metadata", {})),
    }


def make_residual_policy_from_checkpoint(
    checkpoint_path: Path, **kwargs: Any
) -> DeepStockResidualPolicy:
    """Reload a verified checkpoint and instantiate :class:`DeepStockResidualPolicy`."""
    ck = load_checkpoint(
        checkpoint_path, expected_file_sha256=kwargs.pop("expected_file_sha256", None)
    )
    return DeepStockResidualPolicy(
        net=ck["net"],
        feat_mean=ck["feat_mean"],
        feat_std=ck["feat_std"],
        alpha_grid=ck["alpha_grid"],
        covariate_mode=ck["covariate_mode"],
        **kwargs,
    )
