"""Tests for the explainable Phantom-Stock Anomaly Ranker."""

from __future__ import annotations

import dataclasses
import json
import math
from typing import Any

import numpy as np
import pandas as pd
import pytest

from synapse_replenishment.phantom import (
    PhantomCandidate,
    _zero_streak_log_survival,
    rank_phantom_anomalies,
)

EXPECTED_KEYS: set[str] = {f.name for f in dataclasses.fields(PhantomCandidate)}


def _make_planted_panel(seed: int = 20261231) -> tuple[pd.DataFrame, set[tuple[str, str]]]:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2026-01-01", periods=28, freq="D")
    stores = ["S1", "S2", "S3"]
    skus = [f"SKU_{i:02d}" for i in range(12)]
    planted: set[tuple[str, str]] = {
        ("S1", "SKU_00"),
        ("S1", "SKU_01"),
        ("S2", "SKU_02"),
        ("S2", "SKU_03"),
        ("S3", "SKU_04"),
    }
    rows: list[dict[str, Any]] = []
    for store in stores:
        for idx, sku in enumerate(skus):
            lam = 6.0 + 0.5 * idx
            oh = 45.0
            for day_i, dt in enumerate(dates):
                is_phantom = (store, sku) in planted and day_i >= 21
                sales = 0 if is_phantom else int(rng.poisson(lam))
                if not is_phantom:
                    oh = max(2.0, oh - sales + (25.0 if oh < 12.0 else 0.0))
                rows.append(
                    {
                        "date": dt.strftime("%Y-%m-%d"),
                        "sku": sku,
                        "store": store,
                        "sales": sales,
                        "on_hand": oh,
                        "price": 5.0,
                        "cost": 3.0,
                    }
                )
    return pd.DataFrame(rows), planted


def test_planted_phantom_recall_top5_exceeds_80_pct() -> None:
    df, planted = _make_planted_panel()
    ranked = rank_phantom_anomalies(df, top_k=5)
    assert len(ranked) == 5
    found = {(row["store"], row["sku"]) for row in ranked}
    recall = len(found & planted) / len(planted)
    assert recall > 0.80, f"expected >80% Top-5 recall, got {recall:.2%}: {found}"

    # Verify exact public contract and pure JSON serializability.
    encoded = json.dumps(ranked)
    decoded = json.loads(encoded)
    assert len(decoded) == 5
    for row in ranked:
        assert set(row.keys()) == EXPECTED_KEYS
        assert type(row["sku"]) is str
        assert type(row["store"]) is str
        assert type(row["zero_streak_days"]) is int
        assert type(row["expected_rate_per_day"]) is float
        assert type(row["survival_prob"]) is float
        assert type(row["anomaly_score"]) is float
        assert type(row["dollars_at_risk_per_day"]) is float
        assert type(row["on_hand"]) is float
        assert type(row["reason"]) is str
        assert math.isfinite(row["anomaly_score"])
        assert row["dollars_at_risk_per_day"] == pytest.approx(row["expected_rate_per_day"] * 2.0)


def test_poisson_limit_and_nb_survival_monotonic() -> None:
    p_exact = math.exp(_zero_streak_log_survival(4, 2.5, 0.0))
    p_tiny = math.exp(_zero_streak_log_survival(4, 2.5, 1e-12))
    p_nb = math.exp(_zero_streak_log_survival(4, 2.5, 0.5))
    assert p_exact == pytest.approx(math.exp(-10.0), rel=1e-12)
    assert p_tiny == pytest.approx(p_exact, rel=1e-6)
    # Overdispersion puts heavier mass at zero than Poisson.
    assert p_nb > p_exact


def test_single_store_degraded_mode_and_sequence_input() -> None:
    dates = pd.date_range("2026-02-01", periods=15, freq="D")
    records: list[dict[str, Any]] = []
    for i, dt in enumerate(dates):
        records.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "MILK_1L",
                "store": "ONLY_STORE",
                "sales": 0 if i >= 10 else 5,
                "on_hand": 18.0,
            }
        )
        records.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "HEALTHY",
                "store": "ONLY_STORE",
                "sales": 4,
                "on_hand": 20.0 - (i % 5),
            }
        )
    ranked = rank_phantom_anomalies(records, top_k=5, overdispersion=0.1, default_unit_margin=1.5)
    assert len(ranked) == 1
    top = ranked[0]
    assert top["sku"] == "MILK_1L"
    assert top["zero_streak_days"] == 5
    assert "single-store mode" in top["reason"]
    assert top["dollars_at_risk_per_day"] == pytest.approx(5.0 * 1.5)


def test_negative_on_hand_and_flat_sales_stock_flagged() -> None:
    dates = pd.date_range("2026-03-01", periods=6, freq="D")
    rows: list[dict[str, Any]] = []
    for i, dt in enumerate(dates):
        rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "NEG_SKU",
                "store": "S1",
                "sales": 3,
                "on_hand": -2.0 if i == 5 else 2.0 - i,
            }
        )
        rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "FLAT_SKU",
                "store": "S1",
                "sales": 4,
                "on_hand": 12.0,
            }
        )
        rows.append(
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "KNOWN_OOS",
                "store": "S1",
                "sales": 0 if i >= 3 else 4,
                "on_hand": 0.0 if i >= 3 else 10.0 - i,
                "stockout_flag": i >= 3,
            }
        )
    ranked = rank_phantom_anomalies(pd.DataFrame(rows), top_k=10)
    by_sku = {row["sku"]: row for row in ranked}
    assert "NEG_SKU" in by_sku
    assert "negative book on_hand" in by_sku["NEG_SKU"]["reason"]
    assert "FLAT_SKU" in by_sku
    assert "unchanged on_hand across sales days" in by_sku["FLAT_SKU"]["reason"]
    assert "KNOWN_OOS" not in by_sku


def test_defaulted_zero_on_hand_sales_only_not_flagged() -> None:
    dates = pd.date_range("2026-03-01", periods=6, freq="D")
    rows = [
        {
            "date": dt.strftime("%Y-%m-%d"),
            "sku": f"SQ_SKU_{k}",
            "store": "S1",
            "sales": 3 + k,
            "on_hand": 0.0,
        }
        for k in range(3)
        for dt in dates
    ]
    assert rank_phantom_anomalies(pd.DataFrame(rows), top_k=10) == []


def test_zero_variance_and_edge_cases() -> None:
    assert rank_phantom_anomalies([], top_k=5) == []
    dates = pd.date_range("2026-04-01", periods=10, freq="D")
    dead_df = pd.DataFrame(
        [
            {
                "date": dt.strftime("%Y-%m-%d"),
                "sku": "DEAD",
                "store": "S1",
                "sales": 0,
                "on_hand": 5.0,
            }
            for dt in dates
        ]
    )
    assert rank_phantom_anomalies(dead_df, top_k=5) == []
    assert rank_phantom_anomalies(dead_df, top_k=0) == []
    with pytest.raises(ValueError, match="Missing required"):
        rank_phantom_anomalies(pd.DataFrame([{"date": "2026-04-01", "sku": "A"}]))
    with pytest.raises(ValueError, match="overdispersion"):
        rank_phantom_anomalies(dead_df, overdispersion=-0.1)
