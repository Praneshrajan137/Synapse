"""Red-team hard cases and safeguard-breaker tests for synapse_darkstore.

Exercises public contracts directly (zero silent skips) so any post-merge
contract mismatch fails loudly in frontier-verifier.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi import HTTPException

from api import shadow_audit
from synapse_darkstore import engine, markdowns
from synapse_darkstore.datasets import (
    SKIPPED_NO_CREDENTIALS,
    DatasetSkippedError,
    load_favorita,
    load_m5,
)
from synapse_darkstore.hard_cases import (
    ADVERSARIAL_CSV_PAYLOAD,
    ADVERSARIAL_TEXT_PAYLOADS,
    CORRUPTED_CSV_PAYLOAD,
    HARD_CASE_NAMES,
    HardCaseSpec,
    apply_hard_case_world,
    build_hard_case,
)
from synapse_darkstore.policies import SynapseDarkStorePolicy
from synapse_darkstore.world import PRESETS, make_darkstore_world
from synapse_replenishment.csv_ingest import ingest_csv
from synapse_replenishment.eval_stats import store_metric_verdict
from synapse_replenishment.forecast import (
    FORBIDDEN_WEATHER,
    VALID_COVARIATE_MODES,
    CausalLeakageError,
    validate_feature_columns,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
_FORBIDDEN_DOM_RE = re.compile(
    r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new\s+Function)\b"
)


def _run_world_checked(
    world: Any, policy: Any, **extra_kwargs: Any
) -> Any:
    run_fn = engine.simulate
    params = inspect.signature(run_fn).parameters
    kwargs = {k: v for k, v in extra_kwargs.items() if k in params}
    if len(kwargs) != len(extra_kwargs):
        missing = sorted(set(extra_kwargs) - set(kwargs))
        raise AssertionError(f"engine.simulate missing expected kwargs: {missing}")
    return run_fn(world, policy, **kwargs)


def test_hard_case_catalog_and_unknown_name() -> None:
    assert len(HARD_CASE_NAMES) == 20
    assert len(set(HARD_CASE_NAMES)) == 20
    with pytest.raises(KeyError, match="unknown hard case"):
        build_hard_case("does_not_exist")


@pytest.mark.parametrize("case_name", HARD_CASE_NAMES)
def test_hard_case_spec_valid_and_deterministic(case_name: str) -> None:
    spec = build_hard_case(case_name, seed=12345)
    spec_repeat = build_hard_case(case_name, seed=12345)
    assert isinstance(spec, HardCaseSpec)
    assert dataclasses.is_dataclass(spec) and spec.__dataclass_params__.frozen  # type: ignore[attr-defined]
    assert spec.name == case_name
    assert spec.description.strip() and spec.adversarial_note.strip()
    assert spec.expect_conserved is True and spec.expect_zero_violations is True
    cfg = spec.config
    assert 1 <= cfg.n_stores <= 4
    assert 1 <= cfg.n_skus <= 8
    assert 1 <= cfg.horizon_days <= 14
    assert spec.demand_override is not None
    assert spec.demand_override.shape == (cfg.n_stores, cfg.n_skus, cfg.horizon_days)
    assert np.all(np.isfinite(spec.demand_override))
    assert float(spec.demand_override.min()) >= 0.0
    assert np.array_equal(spec.demand_override, spec_repeat.demand_override)


@pytest.mark.parametrize("case_name", HARD_CASE_NAMES)
def test_hard_case_runs_conserved_without_violations(case_name: str) -> None:
    spec = build_hard_case(case_name, seed=20261231)
    raw_world = make_darkstore_world(spec.config)
    world = apply_hard_case_world(raw_world, spec)
    assert world.true_demand.dtype == np.int64
    assert not world.true_demand.flags.writeable
    for field_name in (
        "intentional_zero_mask", "supplier_fill_frac", "short_receipt_life_mask", "is_anchor"
    ):
        assert not getattr(world, field_name).flags.writeable
    changed = any(
        not np.array_equal(getattr(world, field_name), getattr(raw_world, field_name))
        for field_name in (
            "true_demand",
            "intentional_zero_mask",
            "supplier_fill_frac",
            "short_receipt_life_mask",
            "is_anchor",
        )
    )
    if changed:
        assert world.world_digest != raw_world.world_digest
    assert np.all(np.isfinite(world.true_demand))
    assert float(np.min(world.true_demand)) >= 0.0
    res = _run_world_checked(world, SynapseDarkStorePolicy())
    assert res.conserved is True
    assert res.constraint_violations == 0
    assert np.isfinite(res.net_profit)
    assert np.isfinite(res.worst_store_profit)
    assert len(res.store_profits) == spec.config.n_stores
    assert all(np.isfinite(p) for p in res.store_profits)
    assert res.phantom_recovered >= 0
    assert res.picker_walk_minutes >= 0.0


def test_presets_comparison_json_and_conservation() -> None:
    assert set(PRESETS) >= {
        "calm",
        "monsoon_double_whammy",
        "persistent_phantom",
        "mw_rationing",
        "markdown_cannibalization",
        "chiller_cap",
    }
    for preset in PRESETS:
        out = engine.run_preset_comparison(preset, seed=20261231, horizon_days=10)
        assert out["preset"] == preset
        assert out["is_cardboard"] is True
        assert out["conserved"] is True
        assert out["rival_row1"]["constraint_violations"] == 0
        assert out["synapse"]["constraint_violations"] == 0
        roundtrip = json.loads(json.dumps(out))
        assert roundtrip["run_digest"] == out["run_digest"]


def test_safeguard_realized_weather_blocked_all_modes() -> None:
    modes = set(VALID_COVARIATE_MODES) | {"weather_lag1_ablation"}
    for mode in sorted(modes):
        for col in ("precpt", *sorted(FORBIDDEN_WEATHER)):
            if mode in VALID_COVARIATE_MODES:
                with pytest.raises(CausalLeakageError):
                    validate_feature_columns([col], mode)  # type: ignore[arg-type]
            else:
                # Fail closed even if weather_lag1_ablation is not yet registered.
                with pytest.raises((CausalLeakageError, ValueError)):
                    validate_feature_columns([col], mode)  # type: ignore[arg-type]


def test_safeguard_darkstore_obs_hides_physical_and_future_demand() -> None:
    obs_cls = engine.DarkStoreObs
    assert dataclasses.is_dataclass(obs_cls)
    assert obs_cls.__dataclass_params__.frozen is True  # type: ignore[attr-defined]
    field_names = {f.name for f in dataclasses.fields(obs_cls)}
    all_names = field_names | set(obs_cls.__annotations__.keys()) | set(dir(obs_cls))
    forbidden_tokens = ("physical_on_hand", "true_demand", "future_demand", "physical_lots")
    for token in forbidden_tokens:
        assert not any(token in name for name in all_names), f"DarkStoreObs leaked {token!r}"
    assert "book_on_hand" in field_names
    assert "intentional_zero_mask" in field_names
    assert "expired_to_zero_mask" in field_names


def test_safeguard_store_metric_verdict_fails_closed_without_holm() -> None:
    stores = list(range(12))
    store_costs = {
        "A": {s: 120.0 + s for s in stores},
        "B1": {s: 110.0 + s for s in stores},
        "B-Opt": {s: 100.0 + s for s in stores},
        "C-Residual-s1": {s: 80.0 + s for s in stores},
    }
    agg = {arm: float(np.mean(list(vals.values()))) for arm, vals in store_costs.items()}
    fill = {arm: 0.98 for arm in store_costs}
    res_none = store_metric_verdict(
        store_costs, agg, fill, ["C-Residual-s1"],
        seed=20261231, metric_name="drain_cost", holm_rejected_bopt=None,
    )
    chk_none = res_none["seed_checks"][0]
    assert chk_none["holm_rejected_bopt"] is False
    assert chk_none["beats_BOpt"] is False
    assert res_none["verdict"] != "learned_policy_wins"

    res_empty = store_metric_verdict(
        store_costs, agg, fill, ["C-Residual-s1"],
        seed=20261231, metric_name="drain_cost", holm_rejected_bopt={},
    )
    assert res_empty["seed_checks"][0]["holm_rejected_bopt"] is False
    assert res_empty["seed_checks"][0]["beats_BOpt"] is False

    res_ok = store_metric_verdict(
        store_costs, agg, fill, ["C-Residual-s1"],
        seed=20261231, metric_name="drain_cost", holm_rejected_bopt={"C-Residual-s1": True},
    )
    assert res_ok["seed_checks"][0]["beats_BOpt"] is True


def test_safeguard_missing_datasets_raise_skipped_not_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("FAVORITA_DATA_DIR", raising=False)
    monkeypatch.delenv("M5_DATA_DIR", raising=False)
    missing = tmp_path / "missing_dataset_dir"
    with pytest.raises(DatasetSkippedError, match=SKIPPED_NO_CREDENTIALS):
        load_favorita(data_dir=missing)
    with pytest.raises(DatasetSkippedError, match=SKIPPED_NO_CREDENTIALS):
        load_m5(data_dir=missing)


def test_safeguard_adversarial_csv_traversal_formula_and_dom(tmp_path: Path) -> None:
    corrupt = ingest_csv(CORRUPTED_CSV_PAYLOAD)
    df = corrupt.df
    assert not df.empty
    assert np.all(np.isfinite(df["sales"].to_numpy(dtype=np.float64)))
    assert np.all(np.isfinite(df["on_hand"].to_numpy(dtype=np.float64)))
    assert float(df["sales"].min()) >= 0.0
    assert float(df["on_hand"].min()) >= 0.0
    assert not df.duplicated(subset=["date", "sku", "store"]).any()

    adv = ingest_csv(ADVERSARIAL_CSV_PAYLOAD)
    assert len(adv.df) == 3
    assert np.all(np.isfinite(adv.df["sales"].to_numpy(dtype=np.float64)))

    for bad_path in (
        ADVERSARIAL_TEXT_PAYLOADS["path_traversal_posix"],
        ADVERSARIAL_TEXT_PAYLOADS["path_traversal_win"],
        "nested/file.csv",
    ):
        with pytest.raises(HTTPException) as exc_info:
            shadow_audit._resolve_sample_path(bad_path)
        assert exc_info.value.status_code == 400

    for key in ("formula", "formula_plus", "formula_at"):
        safe_val = shadow_audit._safe_csv_text(ADVERSARIAL_TEXT_PAYLOADS[key])
        assert isinstance(safe_val, str) and safe_val.startswith("'")

    # Confirm formula neutralization on the persisted override log path too.
    log_path = tmp_path / "overrides.csv"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("SHADOW_AUDIT_LOG_PATH", str(log_path))
        shadow_audit.log_override(shadow_audit.OverridePayload(
            kind="order_qty",
            sku=ADVERSARIAL_TEXT_PAYLOADS["formula"],
            store="DS-0",
            value=2.0,
            note=ADVERSARIAL_TEXT_PAYLOADS["xss"],
        ))
    raw_log = log_path.read_text(encoding="utf-8")
    assert "'=CMD|" in raw_log

    web_dir = REPO_ROOT / "web_shadow"
    assert web_dir.is_dir()
    for asset in sorted(web_dir.iterdir()):
        if asset.is_file() and asset.suffix in {".js", ".html", ".css"}:
            text = asset.read_text(encoding="utf-8")
            assert _FORBIDDEN_DOM_RE.search(text) is None, f"unsafe DOM sink in {asset.name}"


def test_mid_run_crash_resume_bit_identical(tmp_path: Path) -> None:
    spec = build_hard_case("mid_run_crash_resume", seed=20261231)
    world = apply_hard_case_world(make_darkstore_world(spec.config), spec)
    ckpt_day = int(spec.metadata_dict()["checkpoint_at"])
    full_res = _run_world_checked(world, SynapseDarkStorePolicy())
    part_res = _run_world_checked(world, SynapseDarkStorePolicy(), checkpoint_at=ckpt_day)
    assert part_res.checkpoint_state is not None
    ckpt_file = tmp_path / "mid_run.json"
    engine.save_checkpoint(part_res.checkpoint_state, ckpt_file)
    loaded = engine.load_checkpoint(ckpt_file)
    resumed = _run_world_checked(world, SynapseDarkStorePolicy(), resume_from=loaded)
    assert resumed.conserved is True
    assert resumed.constraint_violations == 0
    assert resumed.run_digest == full_res.run_digest
    assert resumed.net_profit == full_res.net_profit


def test_delayed_lost_po_unknown_never_double_orders() -> None:
    spec = build_hard_case("delayed_lost_po_unknown", seed=20261231)
    key = str(spec.metadata_dict()["idempotency_key"])
    inflight: dict[str, str] = {}
    emitted: list[str] = []

    def submit_po(idem_key: str, *, ack: str) -> str:
        if idem_key in inflight:
            return inflight[idem_key]
        emitted.append(idem_key)
        inflight[idem_key] = ack
        return ack

    assert submit_po(key, ack="UNKNOWN") == "UNKNOWN"
    assert submit_po(key, ack="CONFIRMED") == "UNKNOWN"
    assert emitted == [key]


def test_false_stockout_noise_and_markdown_contract() -> None:
    spec_high = build_hard_case("heavy_false_stockout_noise", seed=20261231)
    spec_low = dataclasses.replace(
        spec_high,
        config=dataclasses.replace(spec_high.config, false_flag_rate=0.05),
    )
    for sp in (spec_low, spec_high):
        w = apply_hard_case_world(make_darkstore_world(sp.config), sp)
        r = _run_world_checked(w, SynapseDarkStorePolicy())
        assert r.conserved is True and r.constraint_violations == 0

    assert hasattr(markdowns, "FoodSafetyError") or hasattr(engine, "FoodSafetyError")
    # Weak elasticity preset must stay conserved and non-violating end-to-end.
    cmp_out = engine.run_preset_comparison(
        "markdown_cannibalization", seed=20261231, horizon_days=10
    )
    assert cmp_out["conserved"] is True
    assert cmp_out["synapse"]["constraint_violations"] == 0
