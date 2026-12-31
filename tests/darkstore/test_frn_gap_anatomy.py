"""Synthetic unit tests for scripts/frn_gap_anatomy.py (zero network)."""

from __future__ import annotations

import csv
import json
from typing import TYPE_CHECKING

from scripts.frn_gap_anatomy import ARMS, analyze, main, nb_bayes_newsvendor

if TYPE_CHECKING:
    from pathlib import Path


def _write_synthetic_artifacts(root: Path) -> None:
    cols = [
        "store_id", "cell", "seed", "arm", "raw_cost", "drain_cost", "zs_cost",
        "fill_rate", "waste_units", "lost_units", "holding2", "end_on_hand",
        "end_on_order", "ordered_total", "fallback_count", "latency_ms",
    ]
    for rel in (
        "ci_52954023877_frn/run_a",
        "ci_darkstore_v2/frn-signal/run_b",
    ):
        d = root / rel
        d.mkdir(parents=True, exist_ok=True)
        with (d / "store_metrics.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            for sid in ("1", "2"):
                for arm in ARMS:
                    lost, waste, h2 = (10, 5, 4800) if arm == "O-Oracle" else (40, 20, 9600)
                    raw = (0.38 * lost + 0.62 * waste + (0.25 * 0.62 / 365 / 48) * h2) / 16.0
                    w.writerow({
                        "store_id": sid, "cell": "exposure_profile_p1", "seed": 20261223,
                        "arm": arm, "raw_cost": f"{raw:.6f}", "drain_cost": f"{raw + 1.0:.6f}",
                        "zs_cost": f"{raw + 2.0:.6f}", "fill_rate": "0.90" if arm == "O-Oracle" else "0.80",  # noqa: E501
                        "waste_units": waste, "lost_units": lost, "holding2": h2,
                        "end_on_hand": 10, "end_on_order": 5, "ordered_total": 300,
                        "fallback_count": 0, "latency_ms": 1.0,
                    })
    (root / "ci_darkstore_v2/frn-signal/run_b/manifest.json").write_text(
        json.dumps({"overdispersion": {"exposure_profile_p1": {
            "global_phi": 0.07, "daily_ar1_rho": 0.03,
        }}}),
        encoding="utf-8",
    )


def test_missing_artifacts_exits_3(tmp_path: Path, capsys: object) -> None:
    rc = main(["--artifacts-root", str(tmp_path)])
    assert rc == 3
    out = capsys.readouterr().out  # type: ignore[attr-defined]
    assert "SKIPPED_NO_DATA" in out


def test_nb_newsvendor_overdispersion_and_mean_scaling() -> None:
    for mu in (2.0, 5.0, 10.0, 20.0):
        po = nb_bayes_newsvendor(mu, 0.0)
        nb = nb_bayes_newsvendor(mu, 0.07)
        assert nb["expected_cost"] >= po["expected_cost"]
        assert po["critical_ratio"] == 0.38
    small = nb_bayes_newsvendor(2.0, 0.0)
    large = nb_bayes_newsvendor(20.0, 0.0)
    assert large["cost_per_unit"] < small["cost_per_unit"]


def test_portable_run_digest_identical_across_roots(tmp_path: Path) -> None:
    r1 = tmp_path / "alpha"
    r2 = tmp_path / "beta" / "nested"
    _write_synthetic_artifacts(r1)
    _write_synthetic_artifacts(r2)
    a1 = analyze(r1)
    a2 = analyze(r2)
    assert a1 is not None and a2 is not None
    assert next(iter(a1.keys())) == "where_it_fails"
    assert a1["is_analytical_bound"] is True
    assert a1["run_digest"] == a2["run_digest"]
    assert a1["runs"]["history_only"]["arms"]["B1"]["primary_check"]["inferred_measured_days"] == 16
    assert a1["runs"]["history_only"]["arms"]["B1"]["primary_check"]["abs_err_vs_raw"] < 1e-3
    assert main(["--artifacts-root", str(r1)]) == 0
    written = json.loads((r1 / "ci_darkstore_v2/frn_gap_anatomy.json").read_text(encoding="utf-8"))
    assert written["run_digest"] == a1["run_digest"]
