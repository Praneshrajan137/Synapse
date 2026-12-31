"""End-to-end decision fixture tests executed through real production entry points."""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from synapse_replenishment.adapters import (
    from_erpnext_batch_export,
    from_square_events,
    load_snapshot_json,
    replay_bitemporal_events,
)
from synapse_replenishment.constraints import (
    check_physical_cycle_feasibility,
    is_feasible_order,
    wrap_guard_pack_aware,
)
from synapse_replenishment.contracts import (
    AsOfEvent,
    AsOfSnapshot,
    DecisionStatus,
    EventType,
    ModelWorld,
    ModelWorldSet,
    ReviewDisposition,
)
from synapse_replenishment.decide import decide_batch, decide_order
from synapse_replenishment.decision_card import render_decision_card_v3
from synapse_replenishment.env import OPEN_ORDER_SLOTS, V2Config, V2Observation, run_tape
from synapse_replenishment.learned_policy import (
    ForecastStochasticOptPolicy,
    ResidualPolicyNet,
    _can_use_analytic_single_period,
    load_checkpoint,
    save_checkpoint,
)
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.tape import ScenarioTape

_FIXTURES_DIR = Path(__file__).parent / "fixtures"


class _OneShotOrderPolicy:
    """Places a fixed order ``qty`` at hour 0 only (and 0 thereafter)."""

    def __init__(self, qty: int) -> None:
        self._qty = int(qty)
        self._placed = False

    def start(self, n_items: int) -> None:
        self._n_items = n_items
        self._placed = False

    def decide(self, obs: V2Observation) -> np.ndarray:
        out = np.zeros(self._n_items, dtype=np.int64)
        if not self._placed and bool(obs.deciding.any()):
            out[obs.deciding] = self._qty
            self._placed = True
        return out


def _single_item_tape(
    *,
    demand: np.ndarray,
    supplier: SupplierSpec,
    shelf_life_hours: int,
    case_pack: int = 1,
    name: str = "fixture",
) -> ScenarioTape:
    hours = int(demand.shape[0])
    n_days = (hours + 23) // 24
    return ScenarioTape(
        name=name,
        demand=demand.astype(np.int64).reshape(hours, 1),
        shelf_life_hours=np.array([shelf_life_hours], dtype=np.int64),
        suppliers=(supplier,),
        item_supplier=np.array([0], dtype=np.int64),
        case_pack=np.array([case_pack], dtype=np.int64),
        item_names=("sku0",),
        store_ids=np.array([1], dtype=np.int64),
        prices=np.array([1.0], dtype=np.float64),
        arrival_override=None,
        data_quality_ok=np.ones((hours, 1), dtype=bool),
        day_of_week_start=0,
        known_dow=np.arange(n_days, dtype=np.int64) % 7,
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="synthetic_planted",
        covariate_mode="history_only",
    )


def test_fixture1_empty_stock_receipt_plus_1h_demand_4() -> None:
    # Delivery at 01:00 with lead_time=1 => cutoff at 00:00 (order arrives at hour 1).
    sup = SupplierSpec("express_1h", (1,), 1)
    demand = np.zeros(24, dtype=np.int64)
    demand[1] = 4
    tape = _single_item_tape(demand=demand, supplier=sup, shelf_life_hours=48, name="fix1")
    init = np.array([0], dtype=np.int64)
    cfg = V2Config(enforce_case_pack=False, record_decisions=True)

    out_0 = run_tape(tape, _OneShotOrderPolicy(0), measured_start_hour=0, initial_on_hand=init,
                     config=cfg)
    assert out_0.conserved is True
    assert int(out_0.sold[0]) == 0
    assert int(out_0.lost[0]) == 4
    assert int(out_0.end_on_hand[0]) == 0

    out_6 = run_tape(tape, _OneShotOrderPolicy(6), measured_start_hour=0, initial_on_hand=init,
                     config=cfg)
    assert out_6.conserved is True
    assert int(out_6.sold[0]) == 4
    assert int(out_6.lost[0]) == 0
    assert int(out_6.end_on_hand[0]) == 2


def test_fixture2_overlapping_pending_receipt_disables_analytic_and_crn_matches() -> None:
    # Pending receipt arrives at d=4 <= lead=6 and stays alive until 4+24=28 > lead=6.
    assert (
        _can_use_analytic_single_period(
            lead_time=6,
            shelf_life=24,
            init_qty=np.zeros(0, dtype=np.int64),
            init_hte=np.zeros(0, dtype=np.int64),
            open_due_init=[4],
            future_cutoffs={12: 18},
            ar1_rho=0.0,
            correlation_mode="shared_rollout",
        )
        is False
    )
    # Later cutoff arriving strictly inside (lead_time, lead_time + shelf_life) also refuses.
    assert (
        _can_use_analytic_single_period(
            lead_time=6,
            shelf_life=24,
            init_qty=np.zeros(0, dtype=np.int64),
            init_hte=np.zeros(0, dtype=np.int64),
            open_due_init=[],
            future_cutoffs={12: 18},
            ar1_rho=0.0,
            correlation_mode="shared_rollout",
        )
        is False
    )
    # Even without future cutoffs, an overlapping open receipt alive past lead_time refuses.
    assert (
        _can_use_analytic_single_period(
            lead_time=6,
            shelf_life=24,
            init_qty=np.zeros(0, dtype=np.int64),
            init_hte=np.zeros(0, dtype=np.int64),
            open_due_init=[4],
            future_cutoffs={},
            ar1_rho=0.0,
            correlation_mode="shared_rollout",
        )
        is False
    )

    sup = SupplierSpec("twice_daily", (6, 18), 6)
    hf = np.full((240, 1), 0.5, dtype=np.float64)
    obs = V2Observation(
        hour_of_day=0,
        day_of_week=0,
        deciding=np.array([True]),
        sales=np.zeros((0, 1), dtype=np.int64),
        receipts=np.zeros((0, 1), dtype=np.int64),
        on_hand=np.array([[2, 0]], dtype=np.int64),
        hours_to_expiry=np.array([[10, -1]], dtype=np.int64),
        open_qty=np.array([[4] + [0] * (OPEN_ORDER_SLOTS - 1)], dtype=np.int64),
        open_age_hours=np.array([[2] + [-1] * (OPEN_ORDER_SLOTS - 1)], dtype=np.int64),
        landed_lead_hours=np.full((1, OPEN_ORDER_SLOTS), -1, dtype=np.int64),
        case_pack=np.array([1], dtype=np.int64),
        data_quality_ok=np.array([True]),
    )
    pol_auto = ForecastStochasticOptPolicy(
        (sup,),
        np.array([0], dtype=np.int64),
        np.array([24], dtype=np.int64),
        overdispersion=0.1,
        hourly_forecast=hf,
        n_samples=16,
        use_analytic_when_exact=True,
        correlation_mode="shared_rollout",
    )
    pol_crn = ForecastStochasticOptPolicy(
        (sup,),
        np.array([0], dtype=np.int64),
        np.array([24], dtype=np.int64),
        overdispersion=0.1,
        hourly_forecast=hf,
        n_samples=16,
        use_analytic_when_exact=False,
        correlation_mode="shared_rollout",
    )
    pol_auto.start(1)
    pol_crn.start(1)
    q_auto = pol_auto.decide(obs)
    q_crn = pol_crn.decide(obs)
    assert pol_auto.analytic_evals == 0
    assert pol_auto.crn_evals == 1
    np.testing.assert_array_equal(q_auto, q_crn)

    # Confirm CRN policy runs cleanly inside run_tape with exact conservation.
    demand = np.full(72, 1, dtype=np.int64)
    tape = _single_item_tape(demand=demand, supplier=sup, shelf_life_hours=24, name="fix2_crn")
    out = run_tape(
        tape,
        ForecastStochasticOptPolicy(
            (sup,),
            np.array([0], dtype=np.int64),
            np.array([24], dtype=np.int64),
            overdispersion=0.1,
            hourly_forecast=hf,
            n_samples=16,
            use_analytic_when_exact=True,
            correlation_mode="shared_rollout",
        ),
        measured_start_hour=0,
        initial_on_hand=np.array([2], dtype=np.int64),
        config=V2Config(enforce_case_pack=True, record_decisions=True),
    )
    assert out.conserved is True
    assert len(out.decisions) > 0


def test_fixture3_two_world_decisions_and_break_tests() -> None:
    snap_a, ws_a = load_snapshot_json(_FIXTURES_DIR / "fixture3_two_world_agree.json")
    rec_a = decide_order(snap_a, ws_a)
    assert rec_a.decision_status == DecisionStatus.SUPPORTED_PROPOSAL
    assert rec_a.proposed_qty == 10
    assert rec_a.delta_vs_incumbent_by_world["low"] == pytest.approx(6.0)
    assert rec_a.delta_vs_incumbent_by_world["high"] == pytest.approx(6.0)

    snap_b, ws_b = load_snapshot_json(_FIXTURES_DIR / "fixture3_two_world_ambiguous.json")
    rec_b = decide_order(snap_b, ws_b)
    assert rec_b.decision_status == DecisionStatus.AMBIGUOUS_REVIEW
    assert rec_b.mmr_qty == 22
    # Pure censoring (`id`, no promo_active) must NOT trigger fake promo_flag EVSI:
    # review defers safely to incumbent Q_0=10 (delta=0), while regret_spread=30.0.
    assert rec_b.review_disposition == ReviewDisposition.AUTO_SAFE_DEFER
    assert rec_b.proposed_qty == 10
    assert rec_b.delta_vs_incumbent_by_world["low"] == pytest.approx(0.0)
    assert rec_b.delta_vs_incumbent_by_world["high"] == pytest.approx(0.0)
    assert rec_b.factor_regret_share[0].regret_spread == pytest.approx(30.0)

    # Raw censoring x_min=6 => Low world (4, 6) vs High world (4, 30) => S_strict empty.
    ws_raw = ModelWorldSet(
        worlds=(
            ModelWorld("low_raw", "id", ((4, 0.5), (6, 0.5)), prob=0.5),
            ModelWorld("high_raw", "id", ((4, 0.5), (30, 0.5)), prob=0.5),
        ),
        declared_x_max=32,
        x_max_source="fixture_raw_censoring",
    )
    rec_raw = decide_order(snap_a, ws_raw)
    assert rec_raw.decision_status == DecisionStatus.AMBIGUOUS_REVIEW
    assert rec_raw.safe_interval is None
    assert rec_raw.safe_action_set == ()

    # tau = 0.4 (c_o=3, c_u=2), Q_0 = 4 => NO_CHANGE_CONFIRMED.
    snap_nc, ws_nc = load_snapshot_json(_FIXTURES_DIR / "fixture3_two_world_no_change.json")
    rec_nc = decide_order(snap_nc, ws_nc)
    assert rec_nc.decision_status == DecisionStatus.NO_CHANGE_CONFIRMED

    # Break-test 1: Fixed order cost + MOQ breaks agreement / no-change.
    snap_fixed = AsOfSnapshot(
        sku_id="SKU-FIX3-FIXED-MOQ",
        store_id="STORE-01",
        as_of="2026-12-24T06:00:00Z",
        on_hand=0,
        incumbent_qty=6,
        case_pack=1,
        moq=10,
        max_qty=32,
        shelf_life_days=1,
        cost_overage=1.0,
        cost_underage=4.0,
        fixed_order_cost=12.0,
        declared_x_max=32,
        x_max_source="fixture_fixed_moq_break",
    )
    rec_fixed = decide_order(snap_fixed, ws_a)
    assert rec_fixed.decision_status != DecisionStatus.SUPPORTED_PROPOSAL
    assert rec_fixed.decision_status == DecisionStatus.INFEASIBLE_INCUMBENT

    # Break-test 2: CVaR risk term breaks tau=0.4 NO_CHANGE_CONFIRMED.
    snap_cvar = AsOfSnapshot(
        sku_id="SKU-FIX3-CVAR-BREAK",
        store_id="STORE-01",
        as_of="2026-12-24T06:00:00Z",
        on_hand=0,
        incumbent_qty=4,
        case_pack=1,
        moq=0,
        max_qty=32,
        shelf_life_days=1,
        cost_overage=3.0,
        cost_underage=2.0,
        cvar_alpha=0.5,
        cvar_weight=1.0,
        declared_x_max=32,
        x_max_source="fixture_cvar_break",
    )
    rec_cvar = decide_order(snap_cvar, ws_nc)
    assert rec_cvar.decision_status != DecisionStatus.NO_CHANGE_CONFIRMED


def test_fixture4_physical_constraint_age0_age1_orthogonal() -> None:
    expected_age0 = {6: 1.0, 4: 0.0, 2: 0.0}
    for pack, exp_waste in expected_age0.items():
        res = check_physical_cycle_feasibility(
            demand_per_day=2.0, shelf_days=2, case_pack=pack, receipt_age_days=0
        )
        assert res["full_service_waste_per_day_floor"] == pytest.approx(exp_waste)
        assert res["constraint_binding_flag"] is (exp_waste > 0.0)

    expected_age1 = {6: 4.0, 4: 2.0, 2: 0.0}
    for pack, exp_waste in expected_age1.items():
        res = check_physical_cycle_feasibility(
            demand_per_day=2.0, shelf_days=2, case_pack=pack, receipt_age_days=1
        )
        assert res["full_service_waste_per_day_floor"] == pytest.approx(exp_waste)
        assert res["constraint_binding_flag"] is (exp_waste > 0.0)

    snap, ws = load_snapshot_json(_FIXTURES_DIR / "fixture4_pack_cycle.json")
    rec = decide_order(snap, ws)
    # Orthogonal: constraint_binding_flag=True even when decision_status is SUPPORTED_PROPOSAL
    # or NO_CHANGE_CONFIRMED (not collapsed into decision_status).
    assert rec.constraint_binding_flag is True
    assert rec.decision_status in {
        DecisionStatus.SUPPORTED_PROPOSAL,
        DecisionStatus.NO_CHANGE_CONFIRMED,
        DecisionStatus.AMBIGUOUS_REVIEW,
    }
    assert len(rec.counterfactual_levers) > 0


def test_fixture5_bitemporal_square_erpnext_and_use_by_immutability() -> None:
    as_of = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    events = [
        # Late-arriving sale occurred BEFORE physical count, arrived AFTER count, BEFORE as_of.
        AsOfEvent(
            event_id="e_late_sale",
            event_seq=1,
            occurred_at=datetime(2026, 12, 24, 9, 0, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 11, 0, tzinfo=UTC),
            event_type=EventType.SALE,
            qty_or_delta=3,
            batch_id="B1",
            use_by="2026-12-27",
        ),
        AsOfEvent(
            event_id="e_phys",
            event_seq=2,
            occurred_at=datetime(2026, 12, 24, 10, 0, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 10, 5, tzinfo=UTC),
            event_type=EventType.PHYSICAL_COUNT,
            qty_or_delta=5,
            batch_id="B1",
            use_by="2026-12-27",
        ),
        AsOfEvent(
            event_id="e_delta",
            event_seq=3,
            occurred_at=datetime(2026, 12, 24, 11, 30, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 11, 35, tzinfo=UTC),
            event_type=EventType.DELTA_ADJUSTMENT,
            qty_or_delta=2,
            batch_id="B1",
            use_by="2026-12-27",
        ),
        # Future event: occurred before as_of, available_at AFTER as_of => must be ignored.
        AsOfEvent(
            event_id="e_future",
            event_seq=4,
            occurred_at=datetime(2026, 12, 24, 10, 30, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 13, 0, tzinfo=UTC),
            event_type=EventType.SALE,
            qty_or_delta=4,
            batch_id="B1",
            use_by="2026-12-27",
        ),
    ]
    replayed = replay_bitemporal_events(events, as_of=as_of, initial_on_hand=10)
    # 10 - 3 (sale) -> reset to 5 (physical count) -> +2 (delta) = 7; e_future ignored.
    assert replayed["on_hand"] == 7
    assert replayed["applied_events"] == ["e_late_sale", "e_phys", "e_delta"]
    assert replayed["ignored_future_event_ids"] == ["e_future"]
    assert replayed["conservation_ok"] is True

    # Mutating use_by on an existing batch_id is strictly forbidden.
    mut_events = [
        events[1],
        AsOfEvent(
            event_id="e_bad_use_by",
            event_seq=9,
            occurred_at=datetime(2026, 12, 24, 11, 0, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 11, 5, tzinfo=UTC),
            event_type=EventType.DELTA_ADJUSTMENT,
            qty_or_delta=0,
            batch_id="B1",
            use_by="2026-12-30",
        ),
    ]
    with pytest.raises(ValueError, match="USE_BY_MUTATION_FORBIDDEN"):
        replay_bitemporal_events(mut_events, as_of=as_of, initial_on_hand=5, strict_use_by=True)

    # Square adapter: ignores sq-future-hidden, applies late sale before physical count => OH=5.
    sq_doc = json.loads((_FIXTURES_DIR / "fixture5_square_events.json").read_text(encoding="utf-8"))
    sq_snap = from_square_events(sq_doc, as_of=sq_doc["as_of"])
    assert sq_snap.on_hand == 5
    assert sq_snap.data_quality_ok is True

    # ERPNext backdated batch conflict => DATA_BLOCKED.
    erp_doc = json.loads(
        (_FIXTURES_DIR / "fixture5_erpnext_backdated.json").read_text(encoding="utf-8")
    )
    erp_snap = from_erpnext_batch_export(erp_doc, as_of=erp_doc["as_of"])
    assert erp_snap.data_quality_ok is False
    assert "ERPNEXT_BACKDATED_BATCH_CONFLICT" in erp_snap.data_quality_reasons
    ws_dummy = ModelWorldSet(
        worlds=(ModelWorld("w0", "age", ((6, 1.0),), prob=1.0),),
        declared_x_max=24,
        x_max_source="fixture_erpnext_cap",
    )
    rec_erp = decide_order(erp_snap, ws_dummy)
    assert rec_erp.decision_status == DecisionStatus.DATA_BLOCKED


def test_fixture6_infeasible_incumbent_and_pack_aware_guard() -> None:
    snap, ws = load_snapshot_json(_FIXTURES_DIR / "fixture6_infeasible_incumbent.json")
    ok, reasons = is_feasible_order(snap.incumbent_qty, case_pack=snap.case_pack)
    assert ok is False
    assert "NOT_PACK_MULTIPLE" in reasons

    rec = decide_order(snap, ws)
    assert rec.decision_status == DecisionStatus.INFEASIBLE_INCUMBENT
    assert rec.review_disposition == ReviewDisposition.SAFETY_ESCALATE
    assert rec.proposed_qty % 6 == 0
    assert "CONSTRAINT_REPAIR" in rec.reason_codes

    # Pack-aware guard preserves pack=6 feasibility (never outputs infeasible 3).
    q_guarded, _ = wrap_guard_pack_aware(0, 6, case_pack=6)
    assert q_guarded % 6 == 0

    # q_I = 0 phantom lock holds without bypass, and unlocks with repair/exploration bypass.
    q_locked, _ = wrap_guard_pack_aware(12, 0, case_pack=6)
    assert q_locked == 0
    q_repair, _ = wrap_guard_pack_aware(12, 0, case_pack=6, bypass_for_repair=True)
    assert q_repair == 12
    q_explore, _ = wrap_guard_pack_aware(6, 0, case_pack=6, bypass_for_exploration=True)
    assert q_explore == 6


def test_fixture7_data_blocked_modes_and_checkpoint_guards(tmp_path: Path) -> None:
    # 1. Stale TTL.
    snap_stale, ws_stale = load_snapshot_json(
        _FIXTURES_DIR / "fixture7_data_blocked_stale.json", allow_data_blocked=True
    )
    rec_stale = decide_order(snap_stale, ws_stale)
    assert rec_stale.decision_status == DecisionStatus.DATA_BLOCKED

    # 2. Missing x_max_source.
    snap_nox = AsOfSnapshot(
        sku_id="SKU-NOX",
        store_id="STORE-01",
        as_of="2026-12-24T06:00:00Z",
        on_hand=2,
        incumbent_qty=6,
        case_pack=6,
        declared_x_max=24,
        x_max_source=None,
    )
    assert decide_order(snap_nox, ws_stale).decision_status == DecisionStatus.DATA_BLOCKED

    # 3. Negative on_hand.
    snap_neg = AsOfSnapshot(
        sku_id="SKU-NEG",
        store_id="STORE-01",
        as_of="2026-12-24T06:00:00Z",
        on_hand=-1,
        incumbent_qty=6,
        case_pack=6,
        declared_x_max=24,
        x_max_source="cap_ok",
    )
    assert decide_order(snap_neg, ws_stale).decision_status == DecisionStatus.DATA_BLOCKED

    # 4. NaN checkpoint weight rejected on save AND load.
    import torch

    from synapse_replenishment.learned_policy import _feature_names_for_mode

    feat_names = _feature_names_for_mode("history_only")
    net = ResidualPolicyNet(d_in=len(feat_names), n_actions=3, hidden1=8, hidden2=8)
    ckpt_ok = tmp_path / "ok.json"
    sha_ok = save_checkpoint(
        ckpt_ok,
        net,
        feat_mean=np.zeros(len(feat_names)),
        feat_std=np.ones(len(feat_names)),
        alpha_grid=(0.5, 1.0, 1.5),
        feature_names=feat_names,
        covariate_mode="history_only",
    )
    assert len(sha_ok) == 64

    # 5. Mismatched covariate_mode rejected on load.
    with pytest.raises(ValueError, match="covariate_mode"):
        load_checkpoint(ckpt_ok, expected_covariate_mode="promo_known_hypothetical")

    # Inject NaN into checkpoint JSON and verify load rejects it loudly.
    bad_text = ckpt_ok.read_text(encoding="utf-8").replace('"feat_mean":[0.0,', '"feat_mean":[NaN,')
    ckpt_nan = tmp_path / "nan.json"
    ckpt_nan.write_text(bad_text, encoding="utf-8", newline="\n")
    with pytest.raises(ValueError):
        load_checkpoint(ckpt_nan)

    # Also verify save_checkpoint rejects NaN weights directly.
    with torch.no_grad():
        next(net.parameters()).fill_(float("nan"))
    with pytest.raises(ValueError, match="non-finite"):
        save_checkpoint(
            tmp_path / "save_nan.json",
            net,
            feat_mean=np.zeros(len(feat_names)),
            feat_std=np.ones(len(feat_names)),
            alpha_grid=(0.5, 1.0, 1.5),
            feature_names=feat_names,
            covariate_mode="history_only",
        )


def test_fixture8_batch_budget_aisles_lichen_and_cli_replay(tmp_path: Path) -> None:
    raw_batch = json.loads(
        (_FIXTURES_DIR / "fixture8_batch_aisles.json").read_text(encoding="utf-8")
    )
    items = [load_snapshot_json(item, allow_data_blocked=True) for item in raw_batch["items"]]
    # daily_budget_minutes=0.5, t_rev_seconds=30 => K_max = 1 slot.
    batch = decide_batch(
        items,
        daily_budget_minutes=0.5,
        t_rev_seconds=30.0,
        hourly_wage=300.0,
        walk_cost_per_check=10.0,
    )
    assert batch["k_max"] == 1
    assert batch["summary"]["flagged_high_evsi"] <= 1
    assert batch["summary"]["safety_escalate"] == 1
    assert "dairy" in batch["aisle_batches"]
    assert set(batch["aisle_batches"]["dairy"]["sku_ids"]) == {"SKU-AISLE-A1", "SKU-AISLE-A2"}

    # Patched Li-Chen skips intentional_zero_incumbent=True.
    by_sku = {r.sku_id: r for r in batch["records"]}
    skip_phys = next(
        (v for v in by_sku["SKU-SKIP-ZERO"].voi_recommendations if v.channel == "physical_count"),
        None,
    )
    assert skip_phys is None or (
        "intentional" in skip_phys.reason.lower() or not skip_phys.triggered
    )

    # Decision Card v3 renders clean advisory text without v2 boilerplate.
    card_dict, card_md = render_decision_card_v3(by_sku["SKU-AISLE-A1"])
    assert card_dict["schema_version"] == "synapse.replenishment.decision_card.v3"
    assert "ADVISORY" in card_md.upper()

    # Subprocess CLI decide + verify-replay (0 exact, 1 on 1-bit tamper).
    out_single = tmp_path / "single"
    proc_decide = subprocess.run(
        [
            sys.executable,
            "-m",
            "synapse_replenishment.cli",
            "decide",
            "--input",
            str(_FIXTURES_DIR / "fixture3_two_world_agree.json"),
            "--output",
            str(out_single),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc_decide.returncode == 0, proc_decide.stderr
    rec_path = out_single / "decision_record.json"
    assert rec_path.is_file()
    assert (out_single / "decision_summary.csv").is_file()
    assert (out_single / "decision_card.json").is_file()
    assert (out_single / "decision_card.md").is_file()

    proc_ok = subprocess.run(
        [
            sys.executable,
            "-m",
            "synapse_replenishment.cli",
            "verify-replay",
            "--record",
            str(rec_path),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr

    # 1-field tamper => exit code 1.
    tampered_doc = json.loads(rec_path.read_text(encoding="utf-8"))
    tampered_doc["proposed_qty"] = int(tampered_doc["proposed_qty"]) + 1
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered_doc), encoding="utf-8", newline="\n")
    proc_bad = subprocess.run(
        [
            sys.executable,
            "-m",
            "synapse_replenishment.cli",
            "verify-replay",
            "--record",
            str(tampered_path),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert proc_bad.returncode == 1, proc_bad.stdout + proc_bad.stderr


def test_p0_p1_skeptic_regressions() -> None:
    # P0 #1: Pending receipt arriving on day `due` must be simulated through expiry.
    snap_p1 = AsOfSnapshot(
        sku_id="SKU-P01-PEND",
        store_id="STORE-01",
        as_of="2026-12-24T06:00:00Z",
        on_hand=0,
        pending_receipts=((1, 6),),
        incumbent_qty=0,
        case_pack=1,
        max_qty=0,
        shelf_life_days=2,
        receipt_age_days=0,
        lead_time_days=0,
        cost_overage=1.0,
        cost_underage=4.0,
        expected_daily_demand=2.0,
        declared_x_max=2,
        x_max_source="p0_1_pending_expiry",
    )
    ws_p1 = ModelWorldSet(
        worlds=(ModelWorld("det2", "stat", ((2, 1.0),), prob=1.0),),
        declared_x_max=2,
        x_max_source="p0_1_pending_expiry",
    )
    rec_p1 = decide_order(snap_p1, ws_p1)
    assert rec_p1.incumbent_cost_by_world["det2"] == pytest.approx(10.0)

    # P0 #2: promo_flag VOI must yield EVSI=0.0 on pure censoring (`id`) two-world ambiguities,
    # and positive EVSI only when explicit `promo_active` differs across worlds.
    snap_id, ws_id = load_snapshot_json(_FIXTURES_DIR / "fixture3_two_world_ambiguous.json")
    rec_id = decide_order(snap_id, ws_id)
    promo_id = next(v for v in rec_id.voi_recommendations if v.channel == "promo_flag")
    assert promo_id.evsi_bayes == pytest.approx(0.0)
    assert promo_id.voi_1day == pytest.approx(0.0)
    assert promo_id.triggered is False

    ws_promo = ModelWorldSet(
        worlds=(
            ModelWorld("no_promo", "stat", ((4, 0.5), (10, 0.5)), prob=0.5, promo_active=False),
            ModelWorld("promo_on", "stat", ((4, 0.5), (30, 0.5)), prob=0.5, promo_active=True),
        ),
        declared_x_max=32,
        x_max_source="p0_2_explicit_promo_active",
    )
    rec_promo = decide_order(snap_id, ws_promo)
    promo_on = next(v for v in rec_promo.voi_recommendations if v.channel == "promo_flag")
    assert promo_on.evsi_bayes == pytest.approx(10.0)
    assert promo_on.triggered is True

    # P0 #5: Store-level PHYSICAL_COUNT (batch_id=None) reconciles batches so sum == on_hand.
    as_of = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
    deficit_events = [
        AsOfEvent(
            event_id="r_old",
            event_seq=1,
            occurred_at=datetime(2026, 12, 24, 8, 0, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 8, 5, tzinfo=UTC),
            event_type=EventType.RECEIPT,
            qty_or_delta=5,
            batch_id="OLD",
            use_by="2026-12-25",
        ),
        AsOfEvent(
            event_id="r_new",
            event_seq=2,
            occurred_at=datetime(2026, 12, 24, 8, 10, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 8, 15, tzinfo=UTC),
            event_type=EventType.RECEIPT,
            qty_or_delta=5,
            batch_id="NEW",
            use_by="2026-12-28",
        ),
        AsOfEvent(
            event_id="cnt_store_def",
            event_seq=3,
            occurred_at=datetime(2026, 12, 24, 10, 0, tzinfo=UTC),
            available_at=datetime(2026, 12, 24, 10, 5, tzinfo=UTC),
            event_type=EventType.PHYSICAL_COUNT,
            qty_or_delta=4,
            batch_id=None,
        ),
    ]
    rep_def = replay_bitemporal_events(deficit_events, as_of=as_of, initial_on_hand=0)
    assert rep_def["on_hand"] == 4
    assert sum(int(b["qty"]) for b in rep_def["batches"].values()) == 4
    assert rep_def["batches"]["OLD"]["qty"] == 0
    assert rep_def["batches"]["NEW"]["qty"] == 4
    assert "BATCH_AGE_RECONCILED_FROM_STORE_COUNT" in rep_def["reason_codes"]

    surplus_events = [*deficit_events[:2], AsOfEvent(
        event_id="cnt_store_sur",
        event_seq=3,
        occurred_at=datetime(2026, 12, 24, 10, 0, tzinfo=UTC),
        available_at=datetime(2026, 12, 24, 10, 5, tzinfo=UTC),
        event_type=EventType.PHYSICAL_COUNT,
        qty_or_delta=13,
        batch_id=None,
    )]
    rep_sur = replay_bitemporal_events(surplus_events, as_of=as_of, initial_on_hand=0)
    assert rep_sur["on_hand"] == 13
    assert sum(int(b["qty"]) for b in rep_sur["batches"].values()) == 13
    assert "BATCH_AGE_RECONCILED_FROM_STORE_COUNT" in rep_sur["reason_codes"]

    # P1 #8: Square DAMAGED/EXPIRED/SHRINK/LOST subtract; ERPNext qty_delta=None is PHYSICAL_COUNT.
    sq_payload = {
        "sku_id": "SKU-SQ-NEG",
        "store_id": "S1",
        "initial_on_hand": 10,
        "declared_x_max": 20,
        "x_max_source": "p1_8_sq",
        "events": [
            {
                "event_id": f"e-{state}",
                "event_seq": idx,
                "event_type": "ADJUSTMENT",
                "occurred_at": f"2026-12-24T0{idx + 1}:00:00Z",
                "available_at": f"2026-12-24T0{idx + 1}:05:00Z",
                "adjustment": {
                    "quantity": 1,
                    "from_state": "IN_STOCK",
                    "to_state": state,
                },
            }
            for idx, state in enumerate(("DAMAGED", "EXPIRED", "SHRINK", "LOST"))
        ],
    }
    sq_snap = from_square_events(sq_payload, as_of="2026-12-24T12:00:00Z")
    assert sq_snap.on_hand == 6

    erp_payload = {
        "sku_id": "SKU-ERP-NULLDELTA",
        "store_id": "S1",
        "declared_x_max": 20,
        "x_max_source": "p1_8_erp",
        "batches": [
            {
                "batch_id": "L1",
                "posting_date": "2026-12-22",
                "available_at": "2026-12-22T08:00:00Z",
                "expiry_date": "2026-12-28",
                "voucher_type": "Stock Entry",
                "actual_qty": 10,
            },
            {
                "batch_id": "L1",
                "posting_date": "2026-12-23",
                "available_at": "2026-12-23T08:00:00Z",
                "expiry_date": "2026-12-28",
                "voucher_type": "Stock Reconciliation",
                "actual_qty": 7,
                "qty_delta": None,
            },
        ],
    }
    erp_snap = from_erpnext_batch_export(erp_payload, as_of="2026-12-24T12:00:00Z")
    assert erp_snap.on_hand == 7

    # P1 #9: On explicit promo_active ambiguity (FLAG_HIGH_EVSI, proposed=mmr=22), equalized
    # minimax regret has regret_spread=0.0 yet reports cost_delta_spread_vs_incumbent=30.0!
    assert rec_promo.review_disposition == ReviewDisposition.FLAG_HIGH_EVSI
    assert rec_promo.proposed_qty == 22
    assert rec_promo.delta_vs_incumbent_by_world["no_promo"] == pytest.approx(-12.0)
    assert rec_promo.delta_vs_incumbent_by_world["promo_on"] == pytest.approx(18.0)
    assert rec_promo.factor_regret_share[0].cost_delta_spread_vs_incumbent == pytest.approx(30.0)

    snap_ts = AsOfSnapshot(
        sku_id="SKU-TS",
        store_id="S1",
        as_of="2026-12-24T06:00:00Z",
        on_hand=0,
        incumbent_qty=12,
        case_pack=6,
        max_qty=36,
        shelf_life_days=1,
        cost_overage=1.0,
        cost_underage=4.0,
        censoring_cap=12,
        cap_staleness_days=7,
        declared_x_max=36,
        x_max_source="p1_9_ts",
    )
    ws_ts = ModelWorldSet(
        worlds=(
            ModelWorld("low", "id", ((6, 0.5), (12, 0.5)), prob=0.5),
            ModelWorld("high", "id", ((6, 0.5), (36, 0.5)), prob=0.5),
        ),
        declared_x_max=36,
        x_max_source="p1_9_ts",
    )
    rec_ts = decide_order(snap_ts, ws_ts, cap_staleness_limit=5, horizon_cycles=7)
    if rec_ts.test_stocking_recommended:
        assert rec_ts.test_stocking_qty == 18

    snap_xs = AsOfSnapshot(
        sku_id="SKU-XMAX-SENS",
        store_id="S1",
        as_of="2026-12-24T06:00:00Z",
        on_hand=0,
        incumbent_qty=6,
        case_pack=1,
        max_qty=40,
        shelf_life_days=1,
        cost_overage=1.0,
        cost_underage=4.0,
        declared_x_max=32,
        x_max_source="p1_9_xmax",
    )
    ws_xs = ModelWorldSet(
        worlds=(
            ModelWorld("low", "id", ((4, 0.5), (10, 0.5)), prob=0.5),
            ModelWorld("high", "id", ((4, 0.5), (32, 0.5)), prob=0.5),
        ),
        declared_x_max=32,
        x_max_source="p1_9_xmax",
    )
    rec_xs = decide_order(snap_xs, ws_xs, x_max_multipliers=(0.2, 1.5))
    if "X_MAX_SENSITIVE" in rec_xs.reason_codes and rec_xs.safe_action_set:
        assert rec_xs.proposed_qty in rec_xs.safe_action_set

    raw_batch = json.loads(
        (_FIXTURES_DIR / "fixture8_batch_aisles.json").read_text(encoding="utf-8")
    )
    items = [load_snapshot_json(item, allow_data_blocked=True) for item in raw_batch["items"]]
    batch = decide_batch(items, daily_budget_minutes=0.5, t_rev_seconds=30.0)
    assert batch["safety_escalate_count"] == batch["summary"]["safety_escalate"] == 1
