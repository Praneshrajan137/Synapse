"""Targeted tests for the 90-Day Shadow Audit CSV ingest, API endpoints, and UI hygiene."""

from __future__ import annotations

import csv
import json
import sys
import types
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.shadow_audit import SAMPLES_DIR, app
from synapse_replenishment.csv_ingest import CANONICAL_COLUMNS, build_order_card, ingest_csv

_PHANTOM_KEYS = (
    "sku",
    "store",
    "zero_streak_days",
    "expected_rate_per_day",
    "survival_prob",
    "anomaly_score",
    "dollars_at_risk_per_day",
    "on_hand",
    "reason",
)


def _fake_rank_phantom(
    records: Any,
    *,
    top_k: int = 10,
    overdispersion: float = 0.0,
    default_unit_margin: float = 1.0,
) -> list[dict[str, Any]]:
    """Test-only stub matching the censoring-and-phantom integration contract."""
    df = pd.DataFrame(records)
    if df.empty:
        return []
    out: list[dict[str, Any]] = []
    for (sku, store), grp in df.groupby(["sku", "store"]):
        last = grp.sort_values("date").iloc[-1]
        out.append(
            {
                "sku": str(sku),
                "store": str(store),
                "zero_streak_days": int((grp.tail(7)["sales"] == 0).sum()),
                "expected_rate_per_day": float(grp["sales"].mean()),
                "survival_prob": 0.05,
                "anomaly_score": 3.0,
                "dollars_at_risk_per_day": round(default_unit_margin * 2.0, 2),
                "on_hand": float(last["on_hand"]),
                "reason": "stub test anomaly",
            }
        )
    return out[:top_k]


@pytest.fixture()
def stub_phantom(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inject synapse_replenishment.phantom only inside isolated test runs."""
    mod = types.ModuleType("synapse_replenishment.phantom")
    mod.rank_phantom_anomalies = _fake_rank_phantom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "synapse_replenishment.phantom", mod)


@pytest.mark.parametrize(
    ("filename", "expected_schema"),
    [
        ("generic_fresh_sample.csv", "generic"),
        ("shopify_shaped_sample.csv", "shopify_orders_inventory"),
        ("square_shaped_sample.csv", "square_item_detail"),
    ],
)
def test_sample_csv_ingest_degrades_honestly(filename: str, expected_schema: str) -> None:
    raw = (SAMPLES_DIR / filename).read_bytes()
    assert len(raw) < 150 * 1024
    res = ingest_csv(raw)
    assert res.schema_detected == expected_schema
    assert tuple(res.df.columns) == CANONICAL_COLUMNS
    assert not res.df.empty
    assert "available_at" not in res.df.columns
    assert "declared_x_max" not in res.df.columns
    assert all("DATA_BLOCKED" not in w for w in res.warnings)
    if expected_schema != "generic":
        assert len(res.warnings) >= 1


def test_square_item_library_and_custom_column_map() -> None:
    sq_lib = (
        "Token,Item Name,Variation Name,SKU,Price,Default Unit Cost,"
        "Current Quantity Downtown,Current Quantity Harbor\n"
        "tok1,Sourdough,Loaf,BREAD-01,$6.50,$2.60,12,5\n"
    )
    res = ingest_csv(sq_lib)
    assert res.schema_detected == "square_item_library"
    assert set(res.df["store"]) == {"Downtown", "Harbor"}
    assert len(res.warnings) >= 1

    custom = "SaleDay,ItemCode,Shop,QtySold,StockLeft\n2026-12-01,X1,S1,4,2\n"
    mapped = ingest_csv(
        custom,
        column_map={
            "date": "SaleDay",
            "sku": "ItemCode",
            "store": "Shop",
            "sales": "QtySold",
            "on_hand": "StockLeft",
        },
    )
    assert mapped.schema_detected == "custom_mapped"
    assert float(mapped.df["sales"].iloc[0]) == 4.0


def test_api_endpoints_and_override_log(
    stub_phantom: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_path = tmp_path / "overrides.csv"
    monkeypatch.setenv("SHADOW_AUDIT_LOG_PATH", str(log_path))
    client = TestClient(app)

    home = client.get("/")
    assert home.status_code == 200
    assert "90-Day Shadow Audit" in home.text
    assert home.headers["x-content-type-options"] == "nosniff"

    samples = client.get("/api/samples").json()["samples"]
    names = {s["name"] for s in samples}
    assert {
        "generic_fresh_sample.csv",
        "shopify_shaped_sample.csv",
        "square_shaped_sample.csv",
    }.issubset(names)

    resp = client.post("/api/audit", data={"sample_name": "generic_fresh_sample.csv", "tau": "0.5"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["schema_detected"] == "generic"
    assert body["summary"]["is_synthetic_sample"] is True
    assert set(_PHANTOM_KEYS).issubset(body["phantom_top10"][0].keys())
    assert "savings" in body["shadow_diff"]

    # Override logging with formula-injection attempt on text cell & numeric safety.
    ov = client.post(
        "/api/override",
        json={
            "kind": "phantom_count",
            "sku": "=HYPERLINK(\"http://bad\")",
            "store": "store_01",
            "previous_value": 14,
            "value": 0,
            "note": "+cmd",
        },
    )
    assert ov.status_code == 200
    assert ov.json()["total_overrides"] == 1
    with log_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["sku"].startswith("'")
    assert rows[0]["note"].startswith("'")
    assert rows[0]["new_value"] == "0.0"

    # Order-card CSV download works cleanly.
    dl = client.get("/api/order-card.csv")
    assert dl.status_code == 200
    assert "sku,store,on_hand" in dl.text


def test_path_traversal_and_invalid_inputs_rejected(stub_phantom: None) -> None:
    client = TestClient(app)
    for bad in ("../secret.csv", "..\\secret.csv", "api/shadow_audit.py", "missing.csv"):
        r = client.post("/api/audit", data={"sample_name": bad})
        assert r.status_code == 400
    assert (
        client.post(
            "/api/audit", data={"sample_name": "generic_fresh_sample.csv", "tau": "1.5"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/audit",
            data={"sample_name": "generic_fresh_sample.csv", "column_map": "{not json"},
        ).status_code
        == 400
    )


def test_tau_slider_monotonic_order_quantities() -> None:
    df = ingest_csv((SAMPLES_DIR / "generic_fresh_sample.csv").read_bytes()).df
    low = {r["sku"]: r["recommended_qty"] for r in build_order_card(df, tau=0.10)}
    mid = {r["sku"]: r["recommended_qty"] for r in build_order_card(df, tau=0.50)}
    high = {r["sku"]: r["recommended_qty"] for r in build_order_card(df, tau=0.90)}
    for sku in low:
        assert low[sku] <= mid[sku] <= high[sku]
    assert sum(low.values()) < sum(high.values())


def test_audit_xss_safe_text_and_upload(stub_phantom: None) -> None:
    evil_csv = (
        b"date,sku,store,sales,on_hand,price,cost\n"
        b'2026-12-01,"<script>alert(1)</script>",store_a,3,5,6.0,3.0\n'
    )
    client = TestClient(app)
    resp = client.post(
        "/api/audit",
        files={"file": ("upload.csv", evil_csv, "text/csv")},
        data={"tau": "0.5", "column_map": json.dumps({})},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("application/json")
    assert resp.json()["order_card"][0]["sku"] == "<script>alert(1)</script>"
    app_js = (Path(__file__).resolve().parents[2] / "web_shadow" / "app.js").read_text(
        encoding="utf-8"
    )
    assert "innerHTML" not in app_js


def test_auto_sku_fifo_and_phantom_cross_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    """Default auto mode beats 1.2x on all 3 samples and cross-flags phantom SKUs on Tab 3."""
    from synapse_replenishment.csv_ingest import run_shadow_diff

    for name in (
        "generic_fresh_sample.csv",
        "shopify_shaped_sample.csv",
        "square_shaped_sample.csv",
    ):
        df = ingest_csv((SAMPLES_DIR / name).read_bytes()).df
        sd = run_shadow_diff(df)
        assert sd["tau_mode"] == "auto_sku"
        assert sd["savings"]["total_dollars"] > 0.0, f"auto_sku lost on {name}: {sd['savings']}"

    # Cross-flag check through live API with real phantom.py
    client = TestClient(app)
    resp = client.post("/api/audit", data={"sample_name": "generic_fresh_sample.csv"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["shadow_diff"]["tau_mode"] == "auto_sku"
    assert body["summary"]["missing_on_hand"] is False
    cards = {r["sku"]: r for r in body["order_card"]}
    assert cards["FRESH-BERRY-01"]["phantom_flagged"] is True
    assert "Count shelf before ordering" in cards["FRESH-BERRY-01"]["phantom_note"]
    assert cards["FRESH-BERRY-01"]["expected_rate_per_day"] is not None
    assert not cards["FRESH-BERRY-01"]["why_differs"].startswith("+")

    sq = client.post("/api/audit", data={"sample_name": "square_shaped_sample.csv"}).json()
    assert sq["summary"]["missing_on_hand"] is True
    assert sq["summary"]["phantom_flagged_count"] == 0


def test_missing_phantom_module_raises_import_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "synapse_replenishment.phantom", None)
    client = TestClient(app, raise_server_exceptions=True)
    with pytest.raises(ImportError):
        client.post("/api/audit", data={"sample_name": "generic_fresh_sample.csv"})
