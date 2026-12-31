"""Paired BCa + Holm ablation suite and CLI for synapse_darkstore."""

from __future__ import annotations

import argparse
import dataclasses
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

from synapse_darkstore.engine import simulate
from synapse_darkstore.policies import IndependentTunedORPolicy, SynapseDarkStorePolicy
from synapse_darkstore.world import PRESETS, make_darkstore_world
from synapse_kernel.proof.analysis import bootstrap, bootstrap_seed, endpoint, holm, index_stream

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

FAMILY_ALPHA: Final[float] = 0.025
_ABLATIONS: Final[dict[str, dict[str, bool]]] = {
    "no_signal": {"use_signal_forecast": False}, "no_evsi": {"use_evsi_audit": False},
    "no_network_alloc": {"use_network_alloc": False},
    "with_rebalance": {"use_lateral_rebalance": True}, "no_markdown": {"use_markdown_opt": False},
}


def run_preset_comparison(
    preset: str,
    *,
    seed: int = 20261231,
    horizon_days: int = 30,
    ablations: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    """Run Row-1 rival vs SynapseDarkStorePolicy on a preset and return JSON-safe summary."""
    base = make_darkstore_world(preset=preset).config
    cfg = dataclasses.replace(base, seed=seed, horizon_days=horizon_days)
    world = make_darkstore_world(cfg, preset=preset)
    rival = simulate(world, IndependentTunedORPolicy())
    syn = simulate(world, SynapseDarkStorePolicy(**dict(ablations or {})))
    delta = syn.net_profit - rival.net_profit
    fails = [f"Synapse trailed Row-1 rival by {-delta:.2f} on {preset}."] if delta <= 0.0 else []
    if syn.worst_store_profit < rival.worst_store_profit:
        fails.append("Worst store profit dipped below Row-1 rival.")
    return {"preset": preset, "is_cardboard": True, "cardboard_flags": list(world.cardboard_flags),
            "rival_row1": dataclasses.asdict(rival) | {"checkpoint_state": None},
            "synapse": dataclasses.asdict(syn) | {"checkpoint_state": None},
            "delta": delta, "worst_store": syn.worst_store_profit,
            "warnings": ["Cardboard synthetic twin: not real retailer savings."],
            "where_it_fails": fails, "run_digest": syn.run_digest,
            "conserved": rival.conserved and syn.conserved}


def _arm_summary(values: list[float], worst_stores: list[float]) -> dict[str, float]:
    arr = np.asarray(values, dtype=np.float64)
    return {
        "mean": float(arr.mean()), "median": float(np.median(arr)),
        "worst_replicate": float(arr.min()), "worst_store": float(min(worst_stores))}


def run_ablation_suite(
    preset: str = "calm", n_reps: int = 30, seed: int = 20261231, horizon_days: int = 30
) -> dict[str, Any]:
    """Paired Row-1 rival vs Synapse + ablations with BCa 95% CI and Holm alpha=0.025."""
    if preset not in PRESETS:
        raise ValueError(f"Unknown preset {preset!r}; expected one of {PRESETS}")
    if n_reps < 1:
        raise ValueError("n_reps must be >= 1")
    base_cfg = make_darkstore_world(preset=preset).config
    rival_p, syn_p, rival_ws, syn_ws = (list[float]() for _ in range(4))
    abl_p: dict[str, list[float]] = {k: [] for k in _ABLATIONS}
    abl_ws: dict[str, list[float]] = {k: [] for k in _ABLATIONS}
    conserved, max_viol = True, 0
    for rep in range(n_reps):
        w = make_darkstore_world(
            dataclasses.replace(base_cfg, seed=seed + rep, horizon_days=horizon_days), preset=preset
        )
        r_res = simulate(w, IndependentTunedORPolicy())
        s_res = simulate(w, SynapseDarkStorePolicy())
        rival_p.append(r_res.net_profit)
        syn_p.append(s_res.net_profit)
        rival_ws.append(r_res.worst_store_profit)
        syn_ws.append(s_res.worst_store_profit)
        conserved = conserved and r_res.conserved and s_res.conserved
        max_viol = max(max_viol, s_res.constraint_violations)
        for name, kw in _ABLATIONS.items():
            a_res = simulate(w, SynapseDarkStorePolicy(**kw))
            abl_p[name].append(a_res.net_profit)
            abl_ws[name].append(a_res.worst_store_profit)
            conserved = conserved and a_res.conserved
    nf_w = make_darkstore_world(
        dataclasses.replace(base_cfg, seed=seed, horizon_days=horizon_days), preset=preset
    )
    nf_d = (simulate(nf_w, SynapseDarkStorePolicy()).net_profit
            - simulate(nf_w, SynapseDarkStorePolicy()).net_profit)
    syn_arr = np.asarray(syn_p, np.float64)
    diffs: dict[str, np.ndarray[Any, np.dtype[np.float64]]] = {
        "synapse_vs_rival": syn_arr - np.asarray(rival_p, np.float64),
        **{f"synapse_vs_{n}": syn_arr - np.asarray(abl_p[n], np.float64) for n in _ABLATIONS},
    }
    keys, boots = sorted(diffs), {}
    if n_reps >= 2:
        bs = bootstrap_seed(f"{seed}:{preset}:darkstore".encode())
        idx = index_stream(bs, dict.fromkeys(keys, n_reps), cells=keys)
        boots = {k: bootstrap(diffs[k], idx[k]) for k in keys}

    def _clear(key: str) -> Callable[[float], bool]:
        return lambda g: (key in boots and math.isfinite(float(endpoint(boots[key], g)))
                          and float(endpoint(boots[key], g)) > 0.0)

    rejected, steps = holm({k: _clear(k) for k in keys}, alpha=FAMILY_ALPHA)
    hyps = {
        k: {"mean_delta": float(diffs[k].mean()), "median_delta": float(np.median(diffs[k])),
            "worst_replicate_delta": float(diffs[k].min()),
            "bca_ci95": ([float(endpoint(boots[k], 0.025)), float(endpoint(boots[k], 0.975))]
                         if k in boots else [float(diffs[k].mean())] * 2),
            "holm_rejected_025": (k in rejected) if n_reps >= 2 else False}
        for k in keys
    }
    return {"preset": preset, "is_cardboard": True, "n_reps": n_reps, "seed": seed,
            "cardboard_flags": list(base_cfg.cardboard_flags), "horizon_days": horizon_days,
            "family_alpha_one_sided": FAMILY_ALPHA, "conserved": conserved,
            "synapse_max_violations": max_viol, "noise_floor_delta": nf_d,
            "rival_row1": _arm_summary(rival_p, rival_ws), "synapse": _arm_summary(syn_p, syn_ws),
            "ablations": {n: _arm_summary(abl_p[n], abl_ws[n]) for n in _ABLATIONS},
            "holm_steps": steps, "hypotheses": hyps}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run synapse_darkstore ablation suite")
    p.add_argument("--reps", type=int, default=30)
    p.add_argument("--seed", type=int, default=20261231)
    p.add_argument("--horizon-days", type=int, default=30)
    p.add_argument("--presets", nargs="*", default=list(PRESETS))
    p.add_argument("--output-dir", type=Path, default=Path("artifacts/darkstore"))
    args = p.parse_args(argv)
    out = {
        pr: run_ablation_suite(pr, n_reps=args.reps, seed=args.seed, horizon_days=args.horizon_days)
        for pr in args.presets
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / "eval_suite.json"
    path.write_text(json.dumps(out, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {path} ({len(out)} presets, reps={args.reps})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
