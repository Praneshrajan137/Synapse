"""Targeted unit tests for synapse_darkstore (fast: <5s, small worlds, no --cov)."""

from __future__ import annotations

import dataclasses
import json
from typing import TYPE_CHECKING

import numpy as np
import pytest

from synapse_darkstore import (
    MARKDOWN_TIERS,
    PRESETS,
    ConservationError,
    DarkStoreConfig,
    DarkStoreObs,
    FoodSafetyError,
    IndependentStaticPolicy,
    IndependentTunedORPolicy,
    PolicyAction,
    ProportionalMWAllocPolicy,
    SynapseDarkStorePolicy,
    choose_markdown_tier,
    load_checkpoint,
    make_darkstore_world,
    rank_evsi_audits,
    run_ablation_suite,
    run_preset_comparison,
    save_checkpoint,
    simulate,
)
from synapse_darkstore.engine import _check_conserved, _init_state
from synapse_darkstore.markdowns import allowed_markdown_tiers, check_food_safety
from synapse_darkstore.shrinkage_evsi import apply_audit_corrections, compute_audit_walk_cost

if TYPE_CHECKING:
    from pathlib import Path


def test_presets_and_world_digest_immutable() -> None:
    assert len(PRESETS) == 6
    for preset in PRESETS:
        w1 = make_darkstore_world(preset=preset)
        w2 = make_darkstore_world(preset=preset)
        assert w1.world_digest == w2.world_digest
        assert w1.license_tier == "synthetic"
        assert not w1.true_demand.flags.writeable
        assert not w1.unit_price.flags.writeable
    with pytest.raises(ValueError, match="Unknown preset"):
        make_darkstore_world(preset="not_a_preset")


def test_persistent_phantom_never_self_heals_until_audited() -> None:
    cfg = DarkStoreConfig(
        n_stores=2, n_skus=4, horizon_days=14, drain_days=3,
        phantom_rate=1.0, audit_budget_skus=0, walk_cost_per_sku=10.0, seed=101,
    )
    world = make_darkstore_world(cfg, preset="persistent_phantom")
    seen_books: list[np.ndarray] = []

    class _SpyPolicy:
        name = "Spy"

        def decide(self, obs: DarkStoreObs, c: DarkStoreConfig) -> PolicyAction:
            seen_books.append(obs.book_on_hand.copy())
            return PolicyAction(alloc_qty=np.zeros_like(obs.book_on_hand))

    res = simulate(world, _SpyPolicy())
    assert res.conserved and res.phantom_recovered == 0
    # After phantom wipes physical stock (days 2..4), phantom cells stay > 0 indefinitely.
    assert np.any(seen_books[5] > 0)
    assert np.array_equal(seen_books[5], seen_books[-1])

    # With EVSI audit enabled, phantom stock is discovered and written straight into book.
    audit_world = make_darkstore_world(dataclasses.replace(cfg, audit_budget_skus=4))
    res_aud = simulate(audit_world, SynapseDarkStorePolicy())
    assert res_aud.conserved and res_aud.phantom_recovered > 0


def test_evsi_skips_intentional_zero_and_expired_to_zero_and_batches_aisles() -> None:
    book = np.array([[10, 10, 10, 10]], dtype=np.int64)
    sales = np.zeros((1, 4, 6), dtype=np.int64)
    flags = np.zeros((1, 4, 6), dtype=np.bool_)
    iz = np.array([[True, False, False, False]], dtype=np.bool_)
    ez = np.array([[False, True, False, False]], dtype=np.bool_)
    rates = np.array([[8.0, 8.0, 6.0, 6.0]], dtype=np.float64)
    cands = rank_evsi_audits(
        book_on_hand=book, sales_history=sales, stockout_flags=flags,
        aisles=("dairy", "dairy", "produce", "produce"),
        unit_price=np.array([5.0, 5.0, 5.0, 5.0]), unit_cost=np.array([2.0, 2.0, 2.0, 2.0]),
        intentional_zero_mask=iz, expired_to_zero_mask=ez, expected_rates=rates,
        audit_budget_skus=4, walk_cost_per_sku=15.0,
    )
    assert {(c.store, c.sku) for c in cands} == {(0, 2), (0, 3)}
    aisles = ("dairy", "dairy", "produce", "produce")
    assert compute_audit_walk_cost([(0, 2), (0, 3)], aisles, 15.0) == 22.5
    phys = np.array([[10, 10, 0, 10]], dtype=np.int64)
    upd, found, rec = apply_audit_corrections(book, phys, [(0, 2)])
    assert upd[0, 2] == 0 and found == 1 and rec == 10


def test_markdown_gates_weak_elasticity_and_food_safety() -> None:
    assert MARKDOWN_TIERS == (0.0, 0.20, 0.40, 0.60)
    assert allowed_markdown_tiers(0) == ()
    assert allowed_markdown_tiers(1) == MARKDOWN_TIERS
    assert allowed_markdown_tiers(2) == (0.0, 0.20, 0.40)
    assert allowed_markdown_tiers(3) == (0.0,)
    # Weak elasticity (0.5) must refuse discounting so it does not cannibalize margin.
    weak = choose_markdown_tier(
        remaining_days=1, expiring_qty=6, fresh_qty=10, expected_demand=6.0,
        unit_price=5.0, elasticity=0.5, non_fifo_share=0.3,
    )
    assert weak == 0.0
    strong = choose_markdown_tier(
        remaining_days=1, expiring_qty=15, fresh_qty=5, expected_demand=5.0,
        unit_price=5.0, elasticity=2.4, non_fifo_share=0.0,
    )
    assert strong > 0.0
    with pytest.raises(FoodSafetyError):
        check_food_safety(0, 1)


def test_obs_hides_physical_stock_and_future_demand() -> None:
    cfg = DarkStoreConfig(n_stores=2, n_skus=4, horizon_days=6, drain_days=2, seed=7)
    world = make_darkstore_world(cfg)

    class _Inspector:
        name = "Inspector"

        def decide(self, obs: DarkStoreObs, c: DarkStoreConfig) -> PolicyAction:
            assert not hasattr(obs, "physical_on_hand")
            assert not hasattr(obs, "true_demand")
            assert obs.sales_history.shape[2] == obs.day
            assert obs.promo_known.shape[2] <= obs.day + 2
            assert not obs.book_on_hand.flags.writeable
            return PolicyAction(alloc_qty=np.zeros_like(obs.book_on_hand))

    assert simulate(world, _Inspector()).conserved


def test_conservation_error_raised_on_unit_discrepancy() -> None:
    cfg = DarkStoreConfig(n_stores=2, n_skus=3, horizon_days=4, drain_days=1, seed=11)
    world = make_darkstore_world(cfg)
    st = _init_state(world, "bad")
    mw = np.array(st["mw_age"], dtype=np.int64)
    sa = np.array(st["store_age"], dtype=np.int64)
    pl = np.array(st["pipeline"], dtype=np.int64)
    sa[0, 0, 0] += 1  # single-unit discrepancy must raise ConservationError
    with pytest.raises(ConservationError):
        _check_conserved(world, st, mw, sa, pl)


def test_checkpoint_resume_bit_identical_and_mismatch_rejected(tmp_path: Path) -> None:
    cfg = DarkStoreConfig(
        n_stores=3, n_skus=6, horizon_days=12, drain_days=3,
        phantom_rate=0.1, audit_budget_skus=2, seed=55,
    )
    world = make_darkstore_world(cfg)
    pol = SynapseDarkStorePolicy()
    full = simulate(world, pol, checkpoint_at=6)
    assert full.checkpoint_state is not None
    cp_path = save_checkpoint(full.checkpoint_state, tmp_path / "cp.json")
    loaded = load_checkpoint(cp_path)
    resumed = simulate(world, pol, resume_from=loaded)
    assert resumed.run_digest == full.run_digest
    assert resumed.net_profit == full.net_profit
    assert resumed.store_profits == full.store_profits
    # Second resume from the same checkpoint is idempotent.
    assert simulate(world, pol, resume_from=loaded).run_digest == full.run_digest
    other = make_darkstore_world(dataclasses.replace(cfg, seed=99))
    with pytest.raises(ValueError, match="world_digest"):
        simulate(other, pol, resume_from=loaded)


def test_caps_zero_violations_cold_start_and_baselines() -> None:
    cfg = DarkStoreConfig(
        n_stores=3, n_skus=6, horizon_days=10, drain_days=3,
        chiller_cap_m3=0.35, truck_cap_m3=0.60, mw_supply_ratio=0.65,
        cold_start_store_idx=0, seed=42,
    )
    world = make_darkstore_world(cfg, preset="chiller_cap")
    for pol in (
        IndependentStaticPolicy(),
        IndependentTunedORPolicy(),
        ProportionalMWAllocPolicy(),
        SynapseDarkStorePolicy(),
    ):
        res = simulate(world, pol)
        assert res.conserved and np.isfinite(res.net_profit)
        if isinstance(
            pol, SynapseDarkStorePolicy | IndependentTunedORPolicy | ProportionalMWAllocPolicy
        ):
            assert res.constraint_violations == 0


def test_simplified_policy_defaults_and_gates(monkeypatch: pytest.MonkeyPatch) -> None:
    from synapse_darkstore import policies as pol_mod

    pol = SynapseDarkStorePolicy()
    assert pol.use_lateral_rebalance is False
    calls = 0
    orig = pol_mod._greedy_mw_alloc

    def _spy(*args: object, **kwargs: object) -> np.ndarray:
        nonlocal calls
        calls += 1
        return orig(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(pol_mod, "_greedy_mw_alloc", _spy)
    w_free = make_darkstore_world(DarkStoreConfig(
        n_stores=2, n_skus=4, horizon_days=6, drain_days=2, seed=13,
    ))
    assert simulate(w_free, pol).conserved and calls == 0
    w_cap = make_darkstore_world(DarkStoreConfig(
        n_stores=2, n_skus=4, horizon_days=6, drain_days=2, chiller_cap_m3=0.08, seed=13,
    ))
    assert simulate(w_cap, pol).conserved and calls > 0
    # Markdown gate: suppressed when rider cap loaded (>=85%) or MW supply tight (<1.25x),
    # active on unconstrained excess stock with high elasticity.
    def _obs(mw_q: int) -> DarkStoreObs:
        return DarkStoreObs(
            day=2, horizon_days=8, drain_days=2,
            book_on_hand=np.array([[20]], dtype=np.int64),
            mw_book=np.array([mw_q], dtype=np.int64),
            sales_history=np.full((1, 1, 2), 4, dtype=np.int64),
            promo_known=np.zeros((1, 1, 4), dtype=np.bool_),
            holiday_known=np.zeros((1, 1, 4), dtype=np.bool_),
            stockout_flags=np.zeros((1, 1, 2), dtype=np.bool_),
            aisles=("produce",), shelf_life_days=np.array([2], dtype=np.int64),
            unit_price=np.array([5.0]), unit_cost=np.array([2.0]), unit_m3=np.array([0.005]),
            is_chilled=np.array([False]), is_anchor=np.array([False]),
            case_pack=np.array([1], dtype=np.int64), sub_partner_idx=np.array([-1], dtype=np.int64),
            intentional_zero_mask=np.zeros((1, 1), dtype=np.bool_),
            expired_to_zero_mask=np.zeros((1, 1), dtype=np.bool_),
            book_expiring_qty=np.array([[[15, 0]]], dtype=np.int64),
        )
    free_cfg = DarkStoreConfig(
        n_stores=1, n_skus=1, horizon_days=8, drain_days=2, markdown_elasticity=2.4,
    )
    act_open = pol.decide(_obs(50), free_cfg)
    assert act_open.markdown_tiers is not None and float(act_open.markdown_tiers[0, 0]) > 0.0
    act_mw = pol.decide(_obs(4), free_cfg)
    assert act_mw.markdown_tiers is not None and float(act_mw.markdown_tiers[0, 0]) == 0.0
    rider_cfg = dataclasses.replace(free_cfg, rider_cap_units=4.0)
    act_rider = pol.decide(_obs(50), rider_cfg)
    assert act_rider.markdown_tiers is not None and float(act_rider.markdown_tiers[0, 0]) == 0.0


def test_preset_comparison_and_eval_suite_noise_floor_fail_closed() -> None:
    comp = run_preset_comparison("calm", seed=20261231, horizon_days=10)
    encoded = json.dumps(comp)
    assert json.loads(encoded)["is_cardboard"] is True
    assert comp["conserved"] is True
    for key in (
        "rival_row1", "synapse", "delta", "worst_store", "warnings",
        "where_it_fails", "run_digest", "cardboard_flags",
    ):
        assert key in comp

    # Single-rep must fail closed on Holm.
    s1 = run_ablation_suite(preset="calm", n_reps=1, seed=20261231, horizon_days=8)
    assert s1["noise_floor_delta"] == 0.0
    assert s1["hypotheses"]["synapse_vs_rival"]["holm_rejected_025"] is False

    # Two-rep suite checks BCa CI, summary keys, and exact zero noise floor.
    s2 = run_ablation_suite(preset="calm", n_reps=2, seed=20261231, horizon_days=8)
    assert s2["conserved"] is True
    assert s2["noise_floor_delta"] == 0.0
    assert len(s2["hypotheses"]["synapse_vs_rival"]["bca_ci95"]) == 2
    assert set(s2["synapse"]) == {"mean", "median", "worst_replicate", "worst_store"}
