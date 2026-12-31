"""Fast synthetic tests (<5 SKUs) for VN2 loader, GlobalStockoutGBDTPolicy, Kill Gate & CI YAML."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from synapse_replenishment.datasets.vn2 import (
    download_vn2_archive,
    load_vn2_from_dir,
    make_synthetic_vn2,
    verify_sha256,
    write_synthetic_vn2_csvs,
)
from synapse_replenishment.policies_global import (
    GlobalStockoutGBDTPolicy,
    evaluate_vn2_arms,
    kill_gate_verdict,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "replenishment-scale.yml"
NOTEBOOK_PATH = REPO_ROOT / "notebooks" / "replenishment_v2_scale.ipynb"


def test_vn2_csv_roundtrip_and_stockout_flags(tmp_path: Path) -> None:
    ds = make_synthetic_vn2(n_skus=3, n_stores=2, n_weeks=18, seed=42, stockout_prob=0.25)
    assert ds.is_synthetic is True
    assert ds.n_series == 6 and ds.n_weeks == 18
    assert bool(ds.stockout_flag.any())
    write_synthetic_vn2_csvs(ds, tmp_path)
    loaded = load_vn2_from_dir(tmp_path)
    assert loaded.is_synthetic is False
    assert loaded.n_series == ds.n_series and loaded.n_weeks == ds.n_weeks
    np.testing.assert_allclose(loaded.sales, ds.sales)
    np.testing.assert_array_equal(loaded.stockout_flag, ds.stockout_flag)
    assert loaded.unit_hold_cost == pytest.approx(0.2)
    assert loaded.unit_lost_sale_cost == pytest.approx(1.0)
    assert loaded.lead_time_weeks == 2
    df = loaded.to_dataframe()
    for col in (
        "sku_id", "store_id", "week_index", "sales", "on_hand",
        "stockout_flag", "unit_hold_cost", "unit_lost_sale_cost", "lead_time_weeks",
    ):
        assert col in df.columns


def test_sha256_verification_and_https_guard(tmp_path: Path) -> None:
    payload = tmp_path / "sample.csv"
    payload.write_bytes(b"Store,Product,W0\nS0,P0,1\n")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    assert verify_sha256(payload, digest) == digest
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_sha256(payload, "0" * 64)
    with pytest.raises(ValueError, match="https://"):
        download_vn2_archive("http://example.com/vn2.zip", tmp_path, expected_sha256=digest)


def test_safe_extract_rejects_traversal(tmp_path: Path) -> None:
    from synapse_replenishment.datasets.vn2 import _safe_extract

    bad_zip = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.csv", "evil")
    with pytest.raises(ValueError, match="path traversal"):
        _safe_extract(bad_zip, tmp_path / "out")


def test_global_gbdt_policy_and_tau_monotonicity() -> None:
    ds = make_synthetic_vn2(n_skus=4, n_stores=2, n_weeks=28, seed=7, stockout_prob=0.2)
    oos = ds.stockout_flag
    low = GlobalStockoutGBDTPolicy(0.38, n_estimators=20, seed=7).fit(ds, train_end=22)
    high = GlobalStockoutGBDTPolicy(0.65, n_estimators=20, seed=7).fit(ds, train_end=22)
    assert low.active_backend in ("lightgbm", "fallback_mean_quantile")
    p_low = low.predict_target_stock(ds.sales, oos, ds, 22)
    p_high = high.predict_target_stock(ds.sales, oos, ds, 22)
    assert p_low.shape == (ds.n_series,)
    assert np.all(np.isfinite(p_low)) and np.all(p_low >= 0.0)
    assert float(p_high.mean()) >= float(p_low.mean()) - 1e-6


def test_evaluate_vn2_arms_and_kill_gate() -> None:
    ds = make_synthetic_vn2(n_skus=3, n_stores=1, n_weeks=24, seed=11, stockout_prob=0.15)
    res = evaluate_vn2_arms(ds, eval_weeks=6, resamples=100, seed=11)
    md = res["table_markdown"]
    expected_arms = (
        "A", "B1", "BSP-low-EW", "CBS", "Emp-NV", "DualBal", "B-Opt(analytic)", "Global-GBDT",
    )
    for arm in expected_arms:
        assert f"| {arm} |" in md
    assert res["kill_gate"]["verdict"] == "C-Residual: FREEZE"
    assert "C-Residual: FREEZE" in md


def test_vn2_bopt_no_blowup_and_pipeline_age() -> None:
    from synapse_replenishment.policies_global import _weekly_obs

    obs = _weekly_obs(0, np.array([5, 3]), np.array([[2, 0], [4, 1]]), lead_w=2, n_items=2)
    assert int(obs.landed_lead_hours[0, 0]) == 24 and int(obs.open_age_hours[0, 0]) == 24
    assert int(obs.landed_lead_hours[0, 1]) == 48 and int(obs.open_age_hours[0, 1]) == 0
    ds = make_synthetic_vn2(n_skus=3, n_stores=2, n_weeks=32, seed=20261231)
    res = evaluate_vn2_arms(ds, taus=(0.38, 0.50, 0.65), eval_weeks=12, seed=20261231, resamples=50)
    expected = (
        "A", "B1", "BSP-low-EW", "CBS", "Emp-NV", "DualBal", "B-Opt(analytic)", "Global-GBDT",
    )
    for tau, row in res["by_tau"].items():
        assert set(expected).issubset(row)
        assert all(np.isfinite(v) and v >= 0.0 for v in row.values())
        best = min(row.values())
        assert row["B-Opt(analytic)"] <= 1.5 * best, f"tau={tau}: {row}"


def test_kill_gate_threshold_logic() -> None:
    base_fail: dict[float, dict[str, float]] = {
        0.38: {"B-Opt(analytic)": 100.0, "Global-GBDT": 99.0, "C-Residual": 97.5},
        0.50: {"B-Opt(analytic)": 100.0, "Global-GBDT": 102.0, "C-Residual": 96.0},
        0.65: {"B-Opt(analytic)": 100.0, "Global-GBDT": 95.0, "C-Residual": 92.0},
    }
    assert kill_gate_verdict(base_fail)["verdict"] == "C-Residual: FREEZE"
    base_pass = {
        **base_fail,
        0.38: {"B-Opt(analytic)": 100.0, "Global-GBDT": 99.0, "C-Residual": 96.5},
    }
    assert kill_gate_verdict(base_pass)["verdict"] == "C-Residual: ADVANCE"


def test_workflow_yaml_and_notebook_valid() -> None:
    raw = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "disambiguate" not in raw
    assert "--skip-dp" not in raw
    assert "--skip-stress" not in raw
    doc: dict[Any, Any] = yaml.safe_load(raw)
    events = doc.get(True, doc.get("on"))
    assert isinstance(events, dict) and "workflow_dispatch" in events
    assert "paths" not in (events.get("workflow_dispatch") or {})
    assert "paths" not in events
    jobs = doc["jobs"]
    assert set(jobs) == {"vn2", "frn-eval"}
    total_timeout_min = int(jobs["vn2"]["timeout-minutes"]) + int(
        jobs["frn-eval"]["timeout-minutes"]
    )
    assert total_timeout_min <= 120  # <= 2.0 runner-hours cap
    nb = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    assert nb["nbformat"] == 4
    src = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert "ENABLE_CHRONOS3_TINY = False" in src
    assert "disambiguate" not in src
