"""Zero-network unit tests for scripts/bakery_foodwaste_audit.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from pathlib import Path


def _load_mod() -> Any:
    path = "scripts/bakery_foodwaste_audit.py"
    spec = importlib.util.spec_from_file_location("bakery_foodwaste_audit", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["bakery_foodwaste_audit"] = mod
    spec.loader.exec_module(mod)
    return mod


def _write_synth(data_dir: Path, *, plant_mismatch: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:  # noqa: E501
    rng = np.random.default_rng(7)
    dates = pd.date_range("2023-01-01", periods=100, freq="D")
    rows_tr: list[dict[str, Any]] = []
    rows_te: list[dict[str, Any]] = []
    rows_tu: list[dict[str, Any]] = []
    rid = 0
    for st_idx, st in enumerate(("store_0", "store_1")):
        base = 10.0 + 3.0 * st_idx
        for i, dt in enumerate(dates):
            temp = 12.0 + 8.0 * np.sin(i / 7.0) + rng.normal(0.0, 1.5)
            sales = round(base + 0.5 * temp + 2.0 * (dt.dayofweek >= 5) + rng.normal(0.0, 1.0), 3)
            unsold = 0.0 if (i % 13 == 0) else round(max(0.2, 2.0 + rng.normal(0.0, 0.5)), 3)
            ordered = round(sales + unsold, 3)
            rec = {
                "date": dt.strftime("%Y-%m-%d"),
                "store": st,
                "is_state_holiday": "state_holiday" if i % 29 == 0 else "normal_day",
                "is_school_holiday": "school_holiday" if i % 11 == 0 else "normal_day",
                "is_special_day": "special_day" if i % 17 == 0 else "normal_day",
                "temperature_max": round(temp + 3.0, 2),
                "temperature_min": round(temp - 3.0, 2),
                "temperature_mean": round(temp, 2),
                "sunshine_sum": int(max(0, 120 + 20 * temp)),
                "precipitation_sum": round(max(0.0, 3.0 - 0.1 * temp), 2),
            }
            if i < 72:
                rows_tr.append({**rec, "sales": sales, "unsold": unsold, "ordered": ordered})
            else:
                rows_te.append({"row_id": rid, **rec})
                rows_tu.append({"row_id": rid, "sales": sales})
                rid += 1
    if plant_mismatch:
        rows_tr[10]["ordered"] = round(float(rows_tr[10]["ordered"]) + 1.0, 3)
    data_dir.mkdir(parents=True, exist_ok=True)
    tr, te, tu = pd.DataFrame(rows_tr), pd.DataFrame(rows_te), pd.DataFrame(rows_tu)
    tr.to_csv(data_dir / "train.csv", index=False)
    te.to_csv(data_dir / "test.csv", index=False)
    tu.to_csv(data_dir / "truth.csv", index=False)
    return tr, te, tu


def test_missing_data_exits_3_and_prints_skip(tmp_path: Path, capsys: Any) -> None:
    mod = _load_mod()
    rc = mod.main(["--data-dir", str(tmp_path / "missing"), "--output-json", str(tmp_path / "o.json")])  # noqa: E501
    assert rc == 3
    assert "SKIPPED_NO_DATA" in capsys.readouterr().out
    assert not (tmp_path / "o.json").exists()


def test_conservation_flags_planted_mismatch(tmp_path: Path) -> None:
    mod = _load_mod()
    clean_dir = tmp_path / "clean"
    bad_dir = tmp_path / "bad"
    _write_synth(clean_dir, plant_mismatch=False)
    _write_synth(bad_dir, plant_mismatch=True)
    out_c, out_b = tmp_path / "c.json", tmp_path / "b.json"
    assert mod.main(["--data-dir", str(clean_dir), "--output-json", str(out_c)]) == 0
    assert mod.main(["--data-dir", str(bad_dir), "--output-json", str(out_b)]) == 0
    dc = json.loads(out_c.read_text(encoding="utf-8"))
    db = json.loads(out_b.read_text(encoding="utf-8"))
    assert dc["section_a_conservation"]["raw_residual"]["max_abs_err"] < 1e-6
    assert db["section_a_conservation"]["raw_residual"]["max_abs_err"] >= 0.99
    assert db["section_a_conservation"]["affine_identity"]["max_abs_err"] > 0.5


def test_strict_anti_leakage_future_sales_and_day_d_weather(tmp_path: Path) -> None:
    mod = _load_mod()
    base_dir = tmp_path / "base"
    mut_dir = tmp_path / "mut"
    _write_synth(base_dir)
    _write_synth(mut_dir)
    te_m = pd.read_csv(mut_dir / "test.csv")
    tu_m = pd.read_csv(mut_dir / "truth.csv")
    target_date = sorted(te_m["date"].unique())[5]
    # Mutate day-d realized weather and future sales (>= d)
    mask_te = te_m["date"] >= target_date
    for col in mod.WX_COLS:
        te_m.loc[te_m["date"] == target_date, col] = te_m.loc[te_m["date"] == target_date, col] + 50.0  # noqa: E501
    tu_m.loc[tu_m["row_id"].isin(te_m.loc[mask_te, "row_id"]), "sales"] += 100.0
    te_m.to_csv(mut_dir / "test.csv", index=False)
    tu_m.to_csv(mut_dir / "truth.csv", index=False)
    tr_b, ev_b, _ = mod._load_and_verify(base_dir, None)
    tr_m, ev_m, _ = mod._load_and_verify(mut_dir, None)
    u_min = float(tr_b["unsold"].min())
    ef_b, pb = mod._fit_predict_arms(tr_b, ev_b, u_min)
    ef_m, pm = mod._fit_predict_arms(tr_m, ev_m, u_min)
    idx = (ef_b["date"] == pd.Timestamp(target_date)).to_numpy()
    assert bool(idx.any())
    assert list(ef_b["row_id"]) == list(ef_m["row_id"])
    for arm in ("lgbm_history_only", "lgbm_calendar_only", "lgbm_calendar_weather_lag1"):
        np.testing.assert_array_equal(pb[arm][idx], pm[arm][idx])
    assert not np.array_equal(
        pb["lgbm_calendar_realized_weather_ORACLE"][idx],
        pm["lgbm_calendar_realized_weather_ORACLE"][idx],
    )


def test_newsvendor_monotonicity_and_determinism(tmp_path: Path) -> None:
    mod = _load_mod()
    data_dir = tmp_path / "data"
    _write_synth(data_dir)
    out1, out2 = tmp_path / "r1.json", tmp_path / "r2.json"
    assert mod.main(["--data-dir", str(data_dir), "--output-json", str(out1), "--export-shadow-csv"]) == 0  # noqa: E501
    assert mod.main(["--data-dir", str(data_dir), "--output-json", str(out2), "--export-shadow-csv"]) == 0  # noqa: E501
    d1 = json.loads(out1.read_text(encoding="utf-8"))
    d2 = json.loads(out2.read_text(encoding="utf-8"))
    assert list(d1.keys())[0] == "where_it_fails"
    assert d1["is_scaled_units"] is True and d1["currency_claimed"] is None
    assert d1["run_digest"] == d2["run_digest"]
    nv50 = d1["section_b_locked_test"]["newsvendor"]["0.50"]
    nv85 = d1["section_b_locked_test"]["newsvendor"]["0.85"]
    for arm in mod.ALL_MODEL_ARMS:
        assert nv85[arm]["total_ordered_scaled"] >= nv50[arm]["total_ordered_scaled"]
        assert nv85[arm]["lost_units_scaled"] <= nv50[arm]["lost_units_scaled"]
    wedge = d1["section_c_shadow_csv_wedge"]
    assert wedge["schema_detected"] == "generic"
    assert (data_dir / "bakery_shadow_export.csv").exists()
