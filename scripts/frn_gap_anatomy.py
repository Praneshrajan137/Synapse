"""Standalone FRN-50K gap anatomy & discrete NB/Poisson Bayes-optimal newsvendor bound."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Final

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from synapse_kernel.release.objective import PRIMARY  # noqa: E402

ARMS: Final[tuple[str, ...]] = ("A", "B1", "BSP-low-EW", "CBS", "Emp-NV", "DualBal", "B-Opt", "O-Oracle")  # noqa: E501
MU_GRID: Final[tuple[float, ...]] = (2.0, 5.0, 10.0, 20.0)
K_EFF_GRID: Final[tuple[int, ...]] = (10, 50, 200, 1000)


def _find_latest(base: Path, pattern: str) -> Path | None:
    matches = sorted(p for p in base.glob(pattern) if p.is_file())
    return matches[-1] if matches else None


def _portable_rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def _nb_pmf(mu: float, phi: float) -> list[float]:
    """Exact discrete Poisson (phi=0) or NB(mu, Var=mu+phi*mu^2) PMF."""
    if mu <= 1e-12:
        return [1.0]
    var = mu + max(0.0, phi) * mu * mu
    k_max = max(30, int(mu + 10.0 * math.sqrt(var) + 10))
    pmf = [0.0] * (k_max + 1)
    if phi <= 1e-12:
        if mu > 700.0:
            lm = math.log(mu)
            raw = [math.exp(k * lm - mu - math.lgamma(k + 1.0)) for k in range(k_max + 1)]
            tot = math.fsum(raw)
            return [v / tot for v in raw]
        pmf[0] = math.exp(-mu)
        for k in range(1, k_max + 1):
            pmf[k] = pmf[k - 1] * mu / k
        return pmf
    r, q = 1.0 / phi, (phi * mu) / (1.0 + phi * mu)
    pmf[0] = math.exp(-r * math.log1p(phi * mu))
    for k in range(1, k_max + 1):
        pmf[k] = pmf[k - 1] * ((k - 1.0 + r) / k) * q
    return pmf


def nb_bayes_newsvendor(
    mu: float, phi: float, *, c_u: float = PRIMARY.lost_sale, c_o: float = PRIMARY.waste
) -> dict[str, float]:
    """Discrete perishable newsvendor optimum minimizing c_u*E[(D-q)+] + c_o*E[(q-D)+]."""
    cdf = m1 = best_waste = 0.0
    best_q, best_cost, best_lost = 0, math.inf, mu
    for q, p in enumerate(_nb_pmf(mu, phi)):
        cdf += p
        m1 += q * p
        e_min = m1 + q * (1.0 - cdf)
        e_lost, e_waste = max(0.0, mu - e_min), max(0.0, q - e_min)
        cost = c_u * e_lost + c_o * e_waste
        if cost < best_cost:
            best_q, best_cost, best_lost, best_waste = q, cost, e_lost, e_waste
    return {
        "mu": round(mu, 4), "phi": round(phi, 6), "critical_ratio": round(c_u / (c_u + c_o), 6),
        "q_star": float(best_q), "expected_cost": round(best_cost, 6),
        "cost_per_unit": round(best_cost / mu, 6) if mu > 0 else 0.0,
        "expected_lost": round(best_lost, 6), "expected_waste": round(best_waste, 6),
        "fill_rate": round((mu - best_lost) / mu, 6) if mu > 0 else 1.0,
        "waste_per_demand": round(best_waste / mu, 6) if mu > 0 else 0.0,
    }


def _pct(vals: list[float], q: float) -> float:
    s = sorted(vals)
    pos = q * (len(s) - 1)
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] if lo == hi else s[lo] + (pos - lo) * (s[hi] - s[lo])


def _summarize_run(csv_path: Path) -> dict[str, Any]:
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    by_arm: dict[str, list[dict[str, str]]] = {a: [] for a in ARMS}
    for r in rows:
        if r["arm"] in by_arm:
            by_arm[r["arm"]].append(r)
    arms_out: dict[str, Any] = {}
    for arm in ARMS:
        sub = by_arm[arm]
        if not sub:
            raise ValueError(f"missing arm {arm!r} in {csv_path.name}")
        drains, fills = [float(r["drain_cost"]) for r in sub], [float(r["fill_rate"]) for r in sub]
        worst = max(sub, key=lambda r: float(r["drain_cost"]))
        worst_f = min(sub, key=lambda r: float(r["fill_rate"]))
        raw_s = math.fsum(float(r["raw_cost"]) for r in sub)
        tot = {k: sum(int(r[k]) for r in sub) for k in ("ordered_total", "waste_units", "lost_units", "holding2", "end_on_hand", "end_on_order")}  # noqa: E501
        num_p = PRIMARY.lost_sale * tot["lost_units"] + PRIMARY.waste * tot["waste_units"] + PRIMARY.holding_per_h2 * tot["holding2"]  # noqa: E501
        ratio = num_p / raw_s if raw_s > 0 else 0.0
        md = round(ratio)
        recon = num_p / md if md > 0 else 0.0
        arms_out[arm] = {
            "n_stores": len(sub),
            "totals": {"raw_cost": round(raw_s, 3), "drain_cost": round(math.fsum(drains), 3),
                       "zs_cost": round(math.fsum(float(r["zs_cost"]) for r in sub), 3),
                       **tot, "fill_rate_mean": round(statistics.fmean(fills), 6)},
            "per_store_drain": {"mean": round(statistics.fmean(drains), 4),
                                "median": round(statistics.median(drains), 4),
                                "p90": round(_pct(drains, 0.9), 4),
                                "worst_store_id": worst["store_id"],
                                "worst_store_drain": round(float(worst["drain_cost"]), 4),
                                "worst_store_fill_id": worst_f["store_id"],
                                "worst_store_fill": round(float(worst_f["fill_rate"]), 6)},
            "primary_check": {"numerator_price1": round(num_p, 4), "inferred_measured_days": md,
                              "ratio_num_over_raw": round(ratio, 6),
                              "reconstructed_raw": round(recon, 3),
                              "abs_err_vs_raw": round(abs(recon - raw_s), 6)},
        }
    b1, ora = arms_out["B1"]["totals"], arms_out["O-Oracle"]["totals"]
    md_b1 = int(arms_out["B1"]["primary_check"]["inferred_measured_days"])
    dkeys = ("ordered_total", "waste_units", "lost_units", "raw_cost", "drain_cost", "end_on_hand", "end_on_order", "holding2")  # noqa: E501
    anat: dict[str, Any] = {k: round(b1[k] - ora[k], 4) if isinstance(b1[k], float) else b1[k] - ora[k] for k in dkeys}  # noqa: E501
    anat.update({
        "fill_rate_mean": round(b1["fill_rate_mean"] - ora["fill_rate_mean"], 6),
        "lost_cost_per_day_primary": round(PRIMARY.lost_sale * anat["lost_units"] / md_b1, 3),
        "waste_cost_per_day_primary": round(PRIMARY.waste * anat["waste_units"] / md_b1, 3),
        "holding_cost_per_day_primary": round(PRIMARY.holding_per_h2 * anat["holding2"] / md_b1, 4),
    })
    return {"arms": arms_out, "b1_minus_oracle": anat}


def analyze(artifacts_root: Path) -> dict[str, Any] | None:
    """Compute portable gap anatomy JSON or return None if CI artifacts are missing."""
    hist_csv = _find_latest(artifacts_root / "ci_52954023877_frn", "*/store_metrics.csv")
    sig_csv = _find_latest(artifacts_root / "ci_darkstore_v2" / "frn-signal", "*/store_metrics.csv")  # noqa: E501
    if hist_csv is None or sig_csv is None or not (sig_csv.parent / "manifest.json").is_file():
        return None
    manifest_path = sig_csv.parent / "manifest.json"
    od = json.loads(manifest_path.read_text(encoding="utf-8"))["overdispersion"]["exposure_profile_p1"]  # noqa: E501
    global_phi = float(od["global_phi"])
    hist, promo = _summarize_run(hist_csv), _summarize_run(sig_csv)
    ot = hist["arms"]["O-Oracle"]["totals"]
    md = int(hist["arms"]["O-Oracle"]["primary_check"]["inferred_measured_days"])
    d_day = (ot["ordered_total"] - ot["waste_units"] - ot["end_on_hand"] - ot["end_on_order"] + ot["lost_units"]) / md  # noqa: E501
    b1_raw, ora_raw = hist["arms"]["B1"]["totals"]["raw_cost"], ot["raw_cost"]
    mu_rows = [
        {"mu": mu, "poisson_cost_per_unit": po["cost_per_unit"], "nb_cost_per_unit": nb["cost_per_unit"],  # noqa: E501
         "poisson_64store_daily_cost": round(d_day * po["cost_per_unit"], 2),
         "nb_64store_daily_cost": round(d_day * nb["cost_per_unit"], 2),
         "nb_fill_rate": nb["fill_rate"], "nb_waste_per_demand": nb["waste_per_demand"], "nb_q_star": nb["q_star"]}  # noqa: E501
        for mu in MU_GRID for po, nb in [(nb_bayes_newsvendor(mu, 0.0), nb_bayes_newsvendor(mu, global_phi))]  # noqa: E501
    ]
    k_rows = [
        {"k_eff": k, "implied_mu_per_cycle": round(d_day / k, 2),
         "poisson_64store_daily_cost": round(k * po["expected_cost"], 2),
         "nb_64store_daily_cost": round(k * nb["expected_cost"], 2),
         "nb_pct_of_b1_raw": round(100.0 * k * nb["expected_cost"] / b1_raw, 1)}
        for k in K_EFF_GRID for po, nb in [(nb_bayes_newsvendor(d_day / k, 0.0), nb_bayes_newsvendor(d_day / k, global_phi))]  # noqa: E501
    ]
    payload: dict[str, Any] = {
        "where_it_fails": [
            "SKU-level rate lambda is absent from store_metrics.csv; NB bound is a sensitivity grid, not a point claim.",  # noqa: E501
            "O-Oracle cheats with exact future hourly demand yet still pays multi-period/lot/holding cost (not zero).",  # noqa: E501
            "1-day NB bound exceeds multi-day FRN B1 cost because FIFO carryover avoids nightly 100% expiry (price=1.0, constant global_phi).",  # noqa: E501
            "promo_known_hypothetical vs history_only CBS/Emp-NV/DualBal jumps are confounded with tier_by=shelf_life_hours tuning parity.",  # noqa: E501
        ],
        "is_analytical_bound": True, "schema_version": "1.0",
        "sources": {"history_only": _portable_rel(hist_csv, artifacts_root),
                    "promo_known_hypothetical": _portable_rel(sig_csv, artifacts_root),
                    "manifest": _portable_rel(manifest_path, artifacts_root)},
        "primary_weights": {"margin": PRIMARY.margin, "beyond": PRIMARY.beyond, "carrying": PRIMARY.carrying,  # noqa: E501
                            "lost_sale": PRIMARY.lost_sale, "waste": PRIMARY.waste, "holding_per_h2": PRIMARY.holding_per_h2,  # noqa: E501
                            "critical_ratio_perishable": round(PRIMARY.lost_sale / (PRIMARY.lost_sale + PRIMARY.waste), 6)},  # noqa: E501
        "runs": {"history_only": hist, "promo_known_hypothetical": promo},
        "bayes_newsvendor_bound": {
            "global_phi": global_phi, "daily_ar1_rho": float(od["daily_ar1_rho"]),
            "implied_daily_demand_64store": round(d_day, 2), "b1_raw_daily": b1_raw,
            "oracle_raw_daily": ora_raw, "b1_minus_oracle_raw_daily": round(b1_raw - ora_raw, 3),
            "by_mu": mu_rows, "by_k_eff": k_rows,
            "honesty_note": "O-Oracle knows exact future hourly demand; Bayes-optimal knows only true rate lambda & global_phi and still pays irreducible stochastic cost. Single-cycle 1d NB > multi-day FIFO B1 because FRN stock carries over across days.",  # noqa: E501
        },
    }
    payload["run_digest"] = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()  # noqa: E501
    return payload


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Compute FRN-50K gap anatomy & NB Bayes bound.")
    ap.add_argument("--artifacts-root", type=Path, default=Path("artifacts"))
    ap.add_argument("--output-json", type=Path, default=None)
    args = ap.parse_args(argv)
    result = analyze(args.artifacts_root)
    if result is None:
        print("SKIPPED_NO_DATA: frn_ci_artifacts")
        return 3
    out_path = args.output_json or (args.artifacts_root / "ci_darkstore_v2" / "frn_gap_anatomy.json")  # noqa: E501
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"WROTE: {out_path.name} run_digest={result['run_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
