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

    # GET /api/overrides preserves exact stored CSV strings (no unescaping).
    listed = client.get("/api/overrides").json()
    assert listed["total_overrides"] == 1
    assert listed["overrides"][0]["sku"].startswith("'")
    assert listed["overrides"][0]["note"].startswith("'")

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


def test_override_feedback_loop_updates_order_card_and_respects_opt_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Saved phantom_count closes the loop into Tab 3 Order Qty; apply_overrides=false opts out."""
    log_path = tmp_path / "overrides.csv"
    monkeypatch.setenv("SHADOW_AUDIT_LOG_PATH", str(log_path))
    client = TestClient(app)

    empty = client.get("/api/overrides")
    assert empty.status_code == 200
    assert empty.json() == {"overrides": [], "total_overrides": 0, "latest_phantom_counts": {}}

    before = client.post("/api/audit", data={"sample_name": "generic_fresh_sample.csv"}).json()
    before_card = {r["sku"]: r for r in before["order_card"]}["FRESH-BERRY-01"]
    assert before_card["on_hand"] == 14.0
    assert before_card["recommended_qty"] == 0
    assert "applied_override" not in before_card
    assert before["summary"]["applied_override_count"] == 0
    assert before["summary"]["total_overrides"] == 0

    saved = client.post(
        "/api/override",
        json={
            "kind": "phantom_count",
            "sku": "FRESH-BERRY-01",
            "store": "store_01",
            "previous_value": 14,
            "value": 0,
            "note": "Shelf empty",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["total_overrides"] == 1

    ov = client.get("/api/overrides").json()
    assert ov["total_overrides"] == 1
    assert ov["overrides"][0]["sku"] == "FRESH-BERRY-01"
    assert ov["latest_phantom_counts"]["FRESH-BERRY-01::store_01"]["value"] == 0.0
    assert ov["latest_phantom_counts"]["FRESH-BERRY-01::store_01"]["timestamp_utc"]

    after = client.post("/api/audit", data={"sample_name": "generic_fresh_sample.csv"}).json()
    after_card = {r["sku"]: r for r in after["order_card"]}["FRESH-BERRY-01"]
    assert after_card["on_hand"] == 0.0
    assert after_card["recommended_qty"] > 0
    assert after_card["applied_override"]["book_on_hand"] == 14.0
    assert after_card["applied_override"]["counted_on_hand"] == 0.0
    assert after_card["applied_override"]["timestamp_utc"]
    assert after["summary"]["applied_override_count"] == 1
    assert after["summary"]["total_overrides"] == 1
    # Original book anomaly in Tab 1 stays truthful.
    ph = {p["sku"]: p for p in after["phantom_top10"]}["FRESH-BERRY-01"]
    assert ph["on_hand"] == 14.0
    # Downloaded CSV reflects the updated order card.
    dl = client.get("/api/order-card.csv").text
    assert "FRESH-BERRY-01,store_01,0.0," in dl

    bypass = client.post(
        "/api/audit",
        data={"sample_name": "generic_fresh_sample.csv", "apply_overrides": "false"},
    ).json()
    bypass_card = {r["sku"]: r for r in bypass["order_card"]}["FRESH-BERRY-01"]
    assert bypass_card["on_hand"] == 14.0
    assert bypass_card["recommended_qty"] == 0
    assert "applied_override" not in bypass_card
    assert bypass["summary"]["applied_override_count"] == 0
    assert bypass["summary"]["total_overrides"] == 1


def test_overrides_history_capped_newest_first_and_keeps_older_latest_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_path = tmp_path / "overrides.csv"
    monkeypatch.setenv("SHADOW_AUDIT_LOG_PATH", str(log_path))
    client = TestClient(app)

    assert client.post(
        "/api/override",
        json={"kind": "phantom_count", "sku": "OLD-SKU", "store": "s1", "value": 2},
    ).status_code == 200
    for i in range(55):
        assert client.post(
            "/api/override",
            json={"kind": "order_qty", "sku": f"SKU-{i}", "store": "s1", "value": float(i)},
        ).status_code == 200

    ov = client.get("/api/overrides").json()
    assert ov["total_overrides"] == 56
    assert len(ov["overrides"]) == 50
    assert ov["overrides"][0]["sku"] == "SKU-54"
    assert ov["overrides"][-1]["sku"] == "SKU-5"
    assert ov["latest_phantom_counts"]["OLD-SKU::s1"]["value"] == 2.0


_DS_PRESETS = (
    "calm",
    "monsoon_double_whammy",
    "persistent_phantom",
    "mw_rationing",
    "markdown_cannibalization",
    "chiller_cap",
)


@pytest.fixture()
def stub_darkstore(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Inject synapse_darkstore.{world,engine} stubs for isolated API tests."""
    calls: list[dict[str, Any]] = []
    world_mod = types.ModuleType("synapse_darkstore.world")
    world_mod.PRESETS = _DS_PRESETS  # type: ignore[attr-defined]
    engine_mod = types.ModuleType("synapse_darkstore.engine")

    def _fake_compare(
        preset: str,
        *,
        seed: int = 20261231,
        horizon_days: int = 30,
        ablations: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        calls.append({
            "preset": preset, "seed": seed, "horizon_days": horizon_days, "ablations": ablations
        })
        return {
            "preset": preset,
            "is_cardboard": True,
            "cardboard_flags": ["synthetic_demand", "modeled_elasticity"],
            "rival_row1": {
                "net_profit": 3000.0,
                "fill_rate": 0.88,
                "lost_basket_rate": 0.06,
                "spoilage_pct": 5.2,
                "picker_walk_minutes": 42.0,
                "worst_store_profit": 410.0,
            },
            "synapse": {
                "net_profit": 3600.0,
                "fill_rate": 0.93,
                "lost_basket_rate": 0.03,
                "spoilage_pct": 3.4,
                "picker_walk_minutes": 38.5,
                "worst_store_profit": 520.0,
            },
            "delta": {"net_profit": 600.0, "fill_rate": 0.05},
            "worst_store": {"store": "S2", "rival_row1": 410.0, "synapse": 520.0},
            "warnings": ["CARDBOARD simulation only."],
            "where_it_fails": ["Fails if markdown elasticity <= 0.5.", "Synthetic rain surge."],
            "run_digest": "deadbeef1234567890abcdef",
            "conserved": True,
        }

    engine_mod.run_preset_comparison = _fake_compare  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "synapse_darkstore.world", world_mod)
    monkeypatch.setitem(sys.modules, "synapse_darkstore.engine", engine_mod)
    app.state.last_darkstore_pack = None
    return calls


def test_darkstore_presets_and_run_validation(stub_darkstore: list[dict[str, Any]]) -> None:
    client = TestClient(app)
    presets_resp = client.get("/api/darkstore/presets")
    assert presets_resp.status_code == 200
    assert presets_resp.json() == {"presets": list(_DS_PRESETS), "is_cardboard": True}

    ok = client.post(
        "/api/darkstore/run",
        json={
            "preset": "monsoon_double_whammy",
            "seed": 42,
            "horizon_days": 14,
            "ablations": {"use_evsi_audit": False, "use_markdown_opt": True},
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["is_cardboard"] is True
    assert body["conserved"] is True
    assert body["run_digest"] == "deadbeef1234567890abcdef"
    assert body["where_it_fails"][0].startswith("Fails if")
    assert stub_darkstore[0]["ablations"] == {"use_evsi_audit": False, "use_markdown_opt": True}

    assert client.post("/api/darkstore/run", json={"preset": "not_a_preset"}).status_code == 400
    assert client.post(
        "/api/darkstore/run", json={"preset": "calm", "horizon_days": 6}
    ).status_code == 400
    assert client.post(
        "/api/darkstore/run", json={"preset": "calm", "horizon_days": 61}
    ).status_code == 400
    assert client.post(
        "/api/darkstore/run", json={"preset": "calm", "ablations": {"evil_key": True}}
    ).status_code == 400
    assert client.post(
        "/api/darkstore/run", json={"preset": "calm", "ablations": {"use_evsi_audit": "yes"}}
    ).status_code == 400


def test_darkstore_proof_pack_lifecycle_and_honesty_order(
    stub_darkstore: list[dict[str, Any]],
) -> None:
    client = TestClient(app)
    assert client.get("/api/darkstore/proof-pack.json").status_code == 404

    assert client.post(
        "/api/darkstore/run", json={"preset": "persistent_phantom", "seed": 7, "horizon_days": 21}
    ).status_code == 200
    dl = client.get("/api/darkstore/proof-pack.json")
    assert dl.status_code == 200
    assert 'filename="darkstore_proof_pack.json"' in dl.headers["content-disposition"]
    pack = json.loads(dl.text)
    assert next(iter(pack.keys())) == "where_it_fails"
    assert pack["schema_version"] == "1.0"
    assert pack["is_cardboard"] is True
    assert pack["run_digest"] == "deadbeef1234567890abcdef"
    assert pack["replay_config"] == {
        "preset": "persistent_phantom", "seed": 7, "horizon_days": 21, "ablations": {}
    }

    replayed = client.get("/api/darkstore/proof-pack.json?preset=calm&seed=99&horizon_days=10")
    assert replayed.status_code == 200
    assert json.loads(replayed.text)["replay_config"]["preset"] == "calm"
    assert client.get("/api/darkstore/proof-pack.json?preset=bogus").status_code == 400
    assert client.get(
        "/api/darkstore/proof-pack.json?preset=calm&horizon_days=3"
    ).status_code == 400


def test_darkstore_missing_module_raises_import_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "synapse_darkstore.world", None)
    monkeypatch.setitem(sys.modules, "synapse_darkstore.engine", None)
    client = TestClient(app, raise_server_exceptions=True)
    with pytest.raises(ImportError):
        client.get("/api/darkstore/presets")
    with pytest.raises(ImportError):
        client.post("/api/darkstore/run", json={"preset": "calm"})


def test_web_shadow_zero_unsafe_dom_sinks_and_tab4_present() -> None:
    web_dir = Path(__file__).resolve().parents[2] / "web_shadow"
    for name in ("app.js", "index.html"):
        text = (web_dir / name).read_text(encoding="utf-8")
        for sink in (
            "innerHTML", "outerHTML", "insertAdjacentHTML",
            "document.write", "eval(", "new Function",
        ):
            assert sink not in text, f"unsafe sink {sink} in {name}"
    html = (web_dir / "index.html").read_text(encoding="utf-8")
    assert "Dark-Store Sandbox (No CSV Needed)" in html
    assert "Where this fails" in html
    assert "CARDBOARD SIMULATION" in html
    assert "Download 10-Min Proof Pack" in html


def test_darkstore_real_contract_calm_and_mw_rationing() -> None:
    """Real (non-stubbed) contract check across calm and negative-delta mw_rationing."""
    app.state.last_darkstore_pack = None
    client = TestClient(app)
    try:
        for preset in ("calm", "mw_rationing"):
            resp = client.post(
                "/api/darkstore/run",
                json={"preset": preset, "seed": 20261231, "horizon_days": 7},
            )
            assert resp.status_code == 200
            pack = json.loads(resp.text)
            assert next(iter(pack.keys())) == "where_it_fails"
            assert pack["is_cardboard"] is True
            assert pack["conserved"] is True
            assert isinstance(pack["delta"], (int, float))
            assert isinstance(pack["worst_store"], (int, float))
            for arm in ("rival_row1", "synapse"):
                sp = pack[arm]["spoilage_pct"]
                assert isinstance(sp, (int, float)) and 0.0 <= sp <= 1.0
            if preset == "mw_rationing":
                assert pack["delta"] < 0.0
                assert len(pack["where_it_fails"]) >= 1
    finally:
        app.state.last_darkstore_pack = None


def test_csv_ingest_returns_clamped_and_warned() -> None:
    lines = ["date,sku,store,sales,on_hand,price,cost"]
    for i in range(12):
        sales = -2 if i == 0 else 4
        oh = -1 if i == 1 else 5
        sku = "A1" if i % 2 == 0 else "B2"
        lines.append(f"2026-12-{i + 1:02d},{sku},s1,{sales},{oh},6.0,3.0")
    res = ingest_csv("\n".join(lines))
    joined = " | ".join(res.warnings)
    assert "1 negative sales value(s) clamped to 0" in joined
    assert "1 negative on_hand value(s) clamped to 0" in joined
    assert "z-scored/pre-scaled" not in joined
    assert "Only 1 SKU" not in joined
    assert bool((res.df["sales"] >= 0.0).all())
    assert bool((res.df["on_hand"] >= 0.0).all())
    # Verify Shopify & Square paths also preserve negatives for warning detection.
    sh = ingest_csv(
        "Created at,Location,Lineitem sku,Lineitem quantity,Lineitem price,On hand (current)\n"
        "2026-12-01,Main,S1,-2,6.0,-1\n"
    )
    sh_w = " | ".join(sh.warnings)
    assert "1 negative sales value(s) clamped to 0" in sh_w
    assert "1 negative on_hand value(s) clamped to 0" in sh_w
    sq = ingest_csv("Date,SKU,Qty,Gross Sales,Location\n2026-12-01,S1,-3,15.0,Main\n")
    assert "1 negative sales value(s) clamped to 0" in " | ".join(sq.warnings)


def test_csv_ingest_zscored_single_sku_warnings() -> None:
    lines = ["date,sku,store,sales,on_hand"]
    for i in range(35):
        day = (pd.Timestamp("2026-10-01") + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
        sales = -1.2 if i < 15 else 0.8
        oh = -0.5 if i < 10 else 1.1
        lines.append(f"{day},PASTRY_TOTAL,s1,{sales},{oh}")
    res = ingest_csv("\n".join(lines))
    joined = " | ".join(res.warnings)
    assert "15 negative sales value(s) clamped to 0" in joined
    assert "10 negative on_hand value(s) clamped to 0" in joined
    assert "z-scored/pre-scaled" in joined
    assert "Only 1 SKU across 35 rows" in joined
    assert bool((res.df["sales"] >= 0.0).all())
    assert bool((res.df["on_hand"] >= 0.0).all())


def test_csv_ingest_clean_positive_multi_sku_no_false_alarms() -> None:
    lines = ["date,sku,store,sales,on_hand,price,cost"]
    for i in range(34):
        sku = "SKU-A" if i % 2 == 0 else "SKU-B"
        lines.append(f"2026-11-{(i % 28) + 1:02d},{sku},s1,{i % 5},{i % 7},5.0,3.0")
    res = ingest_csv("\n".join(lines))
    joined = " | ".join(res.warnings)
    for bad in ("negative sales", "negative on_hand", "z-scored/pre-scaled", "Only 1 SKU"):
        assert bad not in joined
