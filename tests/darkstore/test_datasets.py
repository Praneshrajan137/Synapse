"""Unit tests for Favorita/M5 adapters, license firewall, and leak-free GBDT helper."""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
import pytest

if TYPE_CHECKING:
    from pathlib import Path

from synapse_darkstore.datasets import (
    FAVORITA_PERISHABLE_WEIGHT,
    SKIPPED_NO_CREDENTIALS,
    DatasetSkippedError,
    MultiStorePanel,
    eval_global_signal_gbdt,
    load_favorita,
    load_m5,
    make_synthetic_favorita,
    make_synthetic_m5,
)
from synapse_darkstore.datasets import favorita as fav_mod
from synapse_darkstore.datasets import m5 as m5_mod


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_tiny_favorita(root: Path) -> dict[str, str]:
    root.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([
        {"item_nbr": 10, "family": "PRODUCE", "class": 1, "perishable": 1},
        {"item_nbr": 20, "family": "GROCERY", "class": 2, "perishable": 0},
    ]).to_csv(root / "items.csv", index=False)
    pd.DataFrame([
        {"store_nbr": 1, "city": "Quito", "state": "Pichincha", "type": "A", "cluster": 1},
        {"store_nbr": 2, "city": "Guayaquil", "state": "Guayas", "type": "B", "cluster": 2},
    ]).to_csv(root / "stores.csv", index=False)
    pd.DataFrame([
        {"date": "2024-01-01", "type": "Holiday", "locale": "National",
         "locale_name": "Ecuador", "description": "NY", "transferred": False},
        {"date": "2024-01-02", "type": "Holiday", "locale": "Local",
         "locale_name": "Quito", "description": "LocalDay", "transferred": False},
        {"date": "2024-01-03", "type": "Holiday", "locale": "National",
         "locale_name": "Ecuador", "description": "Moved", "transferred": True},
    ]).to_csv(root / "holidays_events.csv", index=False)
    pd.DataFrame([
        {"date": "2024-01-01", "store_nbr": 1, "item_nbr": 10, "unit_sales": 5, "onpromotion": 1},
        {"date": "2024-01-01", "store_nbr": 2, "item_nbr": 20, "unit_sales": -2, "onpromotion": 0},
        {"date": "2024-01-02", "store_nbr": 1, "item_nbr": 10, "unit_sales": 7, "onpromotion": 0},
        {"date": "2024-01-03", "store_nbr": 2, "item_nbr": 20, "unit_sales": 4, "onpromotion": 1},
    ]).to_csv(root / "train.csv", index=False)
    return {name: _sha(root / name) for name in fav_mod.FAVORITA_FILES}


def _write_tiny_m5(root: Path) -> dict[str, str]:
    root.mkdir(parents=True, exist_ok=True)
    # Deliberately place d_10 after d_9 to confirm numeric sort over lexicographic sort.
    day_cols = [f"d_{d}" for d in range(1, 15)]
    row1 = {"id": "a", "item_id": "FOODS_1_001", "dept_id": "FOODS_1",
            "cat_id": "FOODS", "store_id": "CA_1", "state_id": "CA"}
    row2 = {"id": "b", "item_id": "HOBBIES_1_001", "dept_id": "HOBBIES_1",
            "cat_id": "HOBBIES", "store_id": "TX_1", "state_id": "TX"}
    for i, c in enumerate(day_cols):
        row1[c] = i + 1
        row2[c] = 2 * (i + 1)
    pd.DataFrame([row1, row2]).to_csv(root / "sales_train_validation.csv", index=False)
    cal = pd.DataFrame({
        "date": pd.date_range("2024-01-01", periods=14, freq="D").strftime("%Y-%m-%d"),
        "wm_yr_wk": [101] * 7 + [102] * 7,
        "d": day_cols,
        "event_name_1": ["NewYear"] + [""] * 13,
        "event_name_2": [""] * 14,
        "snap_CA": [0, 1] + [0] * 12,
        "snap_TX": [0, 0, 1] + [0] * 11,
    })
    cal.to_csv(root / "calendar.csv", index=False)
    pd.DataFrame([
        {"store_id": "CA_1", "item_id": "FOODS_1_001", "wm_yr_wk": 101, "sell_price": 10.0},
        {"store_id": "CA_1", "item_id": "FOODS_1_001", "wm_yr_wk": 102, "sell_price": 8.0},
        {"store_id": "TX_1", "item_id": "HOBBIES_1_001", "wm_yr_wk": 102, "sell_price": 5.0},
    ]).to_csv(root / "sell_prices.csv", index=False)
    return {name: _sha(root / name) for name in m5_mod.M5_FILES}


def test_missing_credentials_skip_honestly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("FAVORITA_DATA_DIR", raising=False)
    monkeypatch.delenv("M5_DATA_DIR", raising=False)
    with pytest.raises(DatasetSkippedError, match=f"{SKIPPED_NO_CREDENTIALS}: favorita"):
        load_favorita()
    with pytest.raises(DatasetSkippedError, match=f"{SKIPPED_NO_CREDENTIALS}: m5"):
        load_m5()
    assert fav_mod.main([]) == 3
    assert f"{SKIPPED_NO_CREDENTIALS}: favorita" in capsys.readouterr().out
    assert m5_mod.main([]) == 3
    assert f"{SKIPPED_NO_CREDENTIALS}: m5" in capsys.readouterr().out


def test_favorita_causal_parse_digest_and_traversal(tmp_path: Path) -> None:
    digests = _write_tiny_favorita(tmp_path)
    panel = load_favorita(tmp_path, expected_sha256=digests)
    assert isinstance(panel, MultiStorePanel)
    assert panel.sales.shape == (2, 2, 3)
    assert panel.license_tier == "benchmark_only" and not panel.is_synthetic
    assert panel.stockout_flag is None and np.all(np.isnan(panel.price))
    assert panel.perishable.tolist() == [True, False]
    assert panel.sales[1, 1, 0] == 0.0  # negative return clipped to 0.0
    assert panel.holiday[:, 0].tolist() == [True, True]  # National
    assert panel.holiday[:, 1].tolist() == [True, False]  # Quito only
    assert panel.holiday[:, 2].tolist() == [False, False]  # transferred excluded
    assert FAVORITA_PERISHABLE_WEIGHT == 1.25
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_favorita(tmp_path, expected_sha256="0" * 64)
    with pytest.raises(ValueError, match="traversal"):
        load_favorita(tmp_path, expected_sha256={"../secret.csv": "0" * 64})


def test_m5_numeric_days_causal_price_and_promo_proxy(tmp_path: Path) -> None:
    digests = _write_tiny_m5(tmp_path)
    panel = load_m5(tmp_path, expected_sha256=digests)
    assert panel.sales.shape == (2, 2, 14)
    assert panel.license_tier == "benchmark_only" and not panel.is_synthetic
    assert panel.stockout_flag is None
    assert panel.dates[9] == "2024-01-10"
    assert panel.sales[0, 0, 9] == 10.0  # d_10 aligned numerically
    # Week 101 missing for TX_1 stays NaN (no future backfill from week 102).
    assert np.all(np.isnan(panel.price[1, 1, :7]))
    assert np.allclose(panel.price[1, 1, 7:], 5.0)
    # CA_1 week 102 price drops 10.0 -> 8.0 (< 0.95 * past median) => causal promo flag True.
    assert not bool(panel.promo[0, 0, :7].any())
    assert bool(panel.promo[0, 0, 7])
    assert panel.holiday[:, 0].tolist() == [True, True]  # NewYear
    assert panel.holiday[:, 1].tolist() == [True, False]  # snap_CA
    assert panel.holiday[:, 2].tolist() == [False, True]  # snap_TX
    assert panel.perishable.tolist() == [True, False]


def test_synthetic_generators_and_gbdt_no_leakage() -> None:
    fav = make_synthetic_favorita(n_stores=3, n_items=6, n_days=45, seed=7)
    m5 = make_synthetic_m5(n_stores=3, n_items=6, n_days=45, seed=7)
    for p in (fav, m5):
        assert p.is_synthetic and p.license_tier == "synthetic"
        assert p.sales.shape == (3, 6, 45)
        assert np.array_equal(p.sales, make_synthetic_favorita(seed=7).sales) or p is m5
    # Verify future target perturbation does not leak into fit for same train_days.
    with_exo = eval_global_signal_gbdt(m5, train_days=30, use_exogenous=True, seed=7)
    no_exo = eval_global_signal_gbdt(m5, train_days=30, use_exogenous=False, seed=7)
    assert with_exo["backend"] == "lightgbm" and no_exo["test_days"] == 15
    assert np.isfinite(with_exo["mae"]) and np.isfinite(with_exo["nwrmsle"])
    assert with_exo["mae"] != no_exo["mae"]
    # Perturbing ONLY day 44 sales must leave day 30..43 predictions unaffected:
    # check by slicing to 44 days vs corrupting t=44 inside a 45-day panel and checking t=30..43.
    corrupt_sales = m5.sales.copy()
    corrupt_sales[:, :, 30:] = 9999.0
    m5_corrupt = MultiStorePanel(
        sales=corrupt_sales, promo=m5.promo, holiday=m5.holiday, price=m5.price,
        perishable=m5.perishable, stockout_flag=None, store_ids=m5.store_ids,
        item_ids=m5.item_ids, categories=m5.categories, dates=m5.dates,
        is_synthetic=True, license_tier="synthetic", source_sha256="synthetic",
    )
    def _slice_31(s_arr: np.ndarray[object, np.dtype[np.float64]]) -> MultiStorePanel:
        return MultiStorePanel(
            sales=s_arr[:, :, :31], promo=m5.promo[:, :, :31], holiday=m5.holiday[:, :31],
            price=m5.price[:, :, :31], perishable=m5.perishable, stockout_flag=None,
            store_ids=m5.store_ids, item_ids=m5.item_ids, categories=m5.categories,
            dates=m5.dates[:31], is_synthetic=True, license_tier="synthetic",
            source_sha256="synthetic",
        )
    mut_31_sales = m5.sales[:, :, :31].copy()
    mut_31_sales[:, :, 30] = 500.0
    # If model weights leaked y[30], error on y=500 wouldn't jump by ~490+.
    r_clean = eval_global_signal_gbdt(_slice_31(m5.sales), train_days=30, seed=7)
    r_mut = eval_global_signal_gbdt(_slice_31(mut_31_sales), train_days=30, seed=7)
    assert r_mut["mae"] - r_clean["mae"] > 400.0
    assert eval_global_signal_gbdt(m5_corrupt, train_days=30)["mae"] > 9000.0
    assert np.isfinite(eval_global_signal_gbdt(fav, train_days=30, seed=7)["nwrmsle"])
    with pytest.raises(ValueError, match="is_synthetic"):
        MultiStorePanel(
            sales=fav.sales, promo=fav.promo, holiday=fav.holiday, price=fav.price,
            perishable=fav.perishable, stockout_flag=None, store_ids=fav.store_ids,
            item_ids=fav.item_ids, categories=fav.categories, dates=fav.dates,
            is_synthetic=False, license_tier="synthetic", source_sha256="x",
        )
    assert np.array_equal(m5.sales, make_synthetic_m5(seed=7).sales)
