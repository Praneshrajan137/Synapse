"""Parity tests verifying synapse_replenishment matches synapse_kernel.release bit-for-bit."""

from __future__ import annotations

import numpy as np
import pytest

from synapse_kernel.release.cells import CELLS
from synapse_kernel.release.engine import initial_stock as release_initial_stock
from synapse_kernel.release.engine import run as release_run
from synapse_kernel.release.incumbent import Incumbent, IncumbentTables
from synapse_kernel.release.objective import PRIMARY, replicate_costs
from synapse_kernel.release.scenario import build_scenario, demand_means
from synapse_replenishment.env import (
    V2Config,
    V2Observation,
    build_tape_from_release_scenario,
    initial_stock_from_means,
    run_tape,
)
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.metrics import evaluate_outcome
from synapse_replenishment.policies import WasteAwareStaticPolicy, protection_hours_table
from tests.kernel.release.fixtures import small_world

_OUTCOME_FIELDS: tuple[str, ...] = (
    "demanded",
    "sold",
    "lost",
    "wasted",
    "holding2",
    "received",
    "end_on_hand",
    "end_on_order",
    "received_all",
    "wasted_all",
    "sold_all",
    "initial",
)


class _IncumbentV2Adapter:
    """Thin adapter running the frozen release Incumbent through the V2Policy interface."""

    def __init__(self, inner: Incumbent) -> None:
        self._inner = inner

    def start(self, n_items: int) -> None:
        del n_items
        self._inner.start(1)

    def decide(self, obs: V2Observation) -> np.ndarray:
        from synapse_kernel.release.observation import StoreObservation

        wrapped = StoreObservation(
            hour_of_day=obs.hour_of_day,
            day_of_week=obs.day_of_week,
            deciding=obs.deciding,
            sales=obs.sales[None, :, :],
            receipts=obs.receipts[None, :, :],
            on_hand=obs.on_hand[None, :, :],
            hours_to_expiry=obs.hours_to_expiry[None, :, :],
            open_qty=obs.open_qty[None, :, :],
            open_age_hours=obs.open_age_hours[None, :, :],
            landed_lead_hours=obs.landed_lead_hours[None, :, :],
        )
        return np.asarray(self._inner.decide(wrapped)[0], dtype=np.int64)


def _make_tables(world_items: int, week_means: np.ndarray, *, waste_aware: bool) -> IncumbentTables:
    rng = np.random.default_rng(12345)
    factors = np.round(rng.uniform(0.75, 1.5, size=(world_items, 6)) * 32.0) / 32.0
    return IncumbentTables(
        name=f"test-{'I2' if waste_aware else 'I1'}",
        waste_aware=waste_aware,
        factors=factors,
        mean_table=week_means.astype(np.float64),
    )


def _to_supplier_specs(world_suppliers: tuple[object, ...]) -> tuple[SupplierSpec, ...]:
    specs: list[SupplierSpec] = []
    for sup in world_suppliers:
        specs.append(
            SupplierSpec(
                name=str(sup.name),  # type: ignore[attr-defined]
                delivery_hours=tuple(int(h) for h in sup.delivery_hours),  # type: ignore[attr-defined]
                lead_time_hours=int(sup.lead_time_hours),  # type: ignore[attr-defined]
            )
        )
    return tuple(specs)


def _item_supplier_indices(world: object) -> np.ndarray:
    sup_idx = {s.name: i for i, s in enumerate(world.suppliers)}  # type: ignore[attr-defined]
    return np.array([sup_idx[item.supplier] for item in world.items], dtype=np.int64)  # type: ignore[attr-defined]


def test_initial_stock_matches_release_engine() -> None:
    world = small_world(items=12)
    week_means = demand_means(world)
    suppliers = _to_supplier_specs(world.suppliers)
    item_supplier = _item_supplier_indices(world)

    expected = release_initial_stock(world)
    actual = initial_stock_from_means(suppliers, item_supplier, week_means)
    np.testing.assert_array_equal(actual, expected)


def test_protection_hours_table_matches_release_incumbent() -> None:
    from synapse_kernel.release.incumbent import protection_hours

    world = small_world(items=12)
    suppliers = _to_supplier_specs(world.suppliers)
    item_supplier = _item_supplier_indices(world)

    expected = protection_hours(world)
    actual = protection_hours_table(suppliers, item_supplier)
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("cell", CELLS)
@pytest.mark.parametrize("waste_aware", [False, True])
def test_run_tape_bit_for_bit_parity_all_cells(cell: str, waste_aware: bool) -> None:
    world = small_world(items=12)
    scenario = build_scenario(world, cell, seed=42)
    week_means = demand_means(world)
    tables = _make_tables(len(world.items), week_means, waste_aware=waste_aware)

    ref_incumbent = Incumbent(world, tables)
    ref_outcome = release_run(world, [scenario], ref_incumbent)
    ref_cost = replicate_costs(world, ref_outcome, PRIMARY)[0]

    tape = build_tape_from_release_scenario(world, scenario)
    suppliers = _to_supplier_specs(world.suppliers)
    item_supplier = _item_supplier_indices(world)
    init = initial_stock_from_means(suppliers, item_supplier, week_means)

    v2_policy = WasteAwareStaticPolicy(
        suppliers=suppliers,
        item_supplier=item_supplier,
        mean_table_168=week_means,
        factors=tables.factors,
        waste_aware=waste_aware,
    )
    cfg = V2Config(enforce_case_pack=False, parity_mode=True, non_fifo_share=0.0)
    v2_outcome = run_tape(
        tape,
        v2_policy,
        measured_start_hour=world.measured_start_hour,
        initial_on_hand=init,
        config=cfg,
    )

    assert v2_outcome.conserved is True
    for field in _OUTCOME_FIELDS:
        expected_arr = getattr(ref_outcome, field)[0]
        actual_arr = getattr(v2_outcome, field)
        np.testing.assert_array_equal(actual_arr, expected_arr, err_msg=f"mismatch in {field}")

    # Conservation identities over the full run and measured window.
    assert np.array_equal(
        v2_outcome.initial + v2_outcome.received_all,
        v2_outcome.sold_all + v2_outcome.wasted_all + v2_outcome.end_on_hand,
    )
    assert np.array_equal(v2_outcome.sold + v2_outcome.lost, v2_outcome.demanded)

    # Objective J parity.
    store_metrics = evaluate_outcome(
        tape,
        v2_outcome,
        arm=tables.name,
        measured_days=7,
        weights=PRIMARY,
    )
    assert store_metrics.total_cost_per_day == ref_cost
    assert store_metrics.constraint_violations == 0


@pytest.mark.parametrize("cell", ["N", "L", "S1", "S2", "S3"])
@pytest.mark.parametrize("waste_aware", [False, True])
def test_incumbent_exact_order_match_against_waste_aware_static(
    cell: str,
    waste_aware: bool,
) -> None:
    world = small_world(items=12)
    scenario = build_scenario(world, cell, seed=7)
    week_means = demand_means(world)
    tables = _make_tables(len(world.items), week_means, waste_aware=waste_aware)
    tape = build_tape_from_release_scenario(world, scenario)
    suppliers = _to_supplier_specs(world.suppliers)
    item_supplier = _item_supplier_indices(world)
    init = initial_stock_from_means(suppliers, item_supplier, week_means)
    cfg = V2Config(enforce_case_pack=False, parity_mode=True, record_decisions=True)

    ref_adapter = _IncumbentV2Adapter(Incumbent(world, tables))
    v2_policy = WasteAwareStaticPolicy(
        suppliers=suppliers,
        item_supplier=item_supplier,
        mean_table_168=week_means,
        factors=tables.factors,
        waste_aware=waste_aware,
    )

    out_ref = run_tape(
        tape,
        ref_adapter,
        measured_start_hour=world.measured_start_hour,
        initial_on_hand=init,
        config=cfg,
    )
    out_v2 = run_tape(
        tape,
        v2_policy,
        measured_start_hour=world.measured_start_hour,
        initial_on_hand=init,
        config=cfg,
    )

    assert len(out_ref.decisions) == len(out_v2.decisions)
    assert len(out_v2.decisions) > 0
    for rec_ref, rec_v2 in zip(out_ref.decisions, out_v2.decisions, strict=True):
        assert rec_ref.hour == rec_v2.hour
        assert rec_ref.item_index == rec_v2.item_index
        assert rec_ref.projected_order == rec_v2.projected_order
        assert rec_v2.used_fallback is False
