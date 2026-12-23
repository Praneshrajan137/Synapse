"""Tests for V2Observation contract, immutability, case-pack projection, and fallback."""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping

import numpy as np
import pytest

from synapse_replenishment.env import V2Config, V2Observation, run_tape
from synapse_replenishment.manifest import SupplierSpec
from synapse_replenishment.policies import WasteAwareStaticPolicy, project_to_case_pack
from synapse_replenishment.tape import ScenarioTape

_FORBIDDEN_OBS_FIELDS: frozenset[str] = frozenset(
    {"day_index", "horizon", "absolute_hour", "decision_seq", "future_demand"}
)


def _simple_tape(
    *,
    hours: int = 72,
    n_items: int = 2,
    case_pack: int = 6,
    data_quality_ok: np.ndarray | None = None,
) -> ScenarioTape:
    suppliers = (SupplierSpec("morning", (6,), 8),)
    demand = np.full((hours, n_items), 2, dtype=np.int64)
    dq = (
        np.ones((hours, n_items), dtype=bool)
        if data_quality_ok is None
        else data_quality_ok.astype(bool)
    )
    n_days = (hours + 23) // 24
    return ScenarioTape(
        name="obs_test",
        demand=demand,
        shelf_life_hours=np.full(n_items, 48, dtype=np.int64),
        suppliers=suppliers,
        item_supplier=np.zeros(n_items, dtype=np.int64),
        case_pack=np.full(n_items, case_pack, dtype=np.int64),
        item_names=tuple(f"sku{i}" for i in range(n_items)),
        store_ids=np.zeros(n_items, dtype=np.int64),
        prices=np.ones(n_items, dtype=np.float64),
        arrival_override=None,
        data_quality_ok=dq,
        day_of_week_start=0,
        known_dow=np.arange(n_days, dtype=np.int64) % 7,
        known_holiday=None,
        known_discount=None,
        known_activity=None,
        censoring_mode="no_recovery",
        covariate_mode="history_only",
    )


class _SpyBadPackPolicy:
    """Deliberately emits an order not divisible by case_pack to test enforcement."""

    def start(self, n_items: int) -> None:
        self._n_items = n_items

    def decide(self, obs: V2Observation) -> np.ndarray:
        out = np.zeros(self._n_items, dtype=np.int64)
        out[obs.deciding] = 5  # not divisible by 6
        return out


class _RecordingPolicy:
    """Captures observations to assert forbidden-field absence and array immutability."""

    def __init__(self) -> None:
        self.seen: list[V2Observation] = []

    def start(self, n_items: int) -> None:
        self._n_items = n_items
        self.seen = []

    def decide(self, obs: V2Observation) -> np.ndarray:
        self.seen.append(obs)
        return np.zeros(self._n_items, dtype=np.int64)


def test_v2_observation_has_no_forbidden_fields_and_arrays_readonly() -> None:
    field_names = {f.name for f in dataclasses.fields(V2Observation)}
    assert field_names.isdisjoint(_FORBIDDEN_OBS_FIELDS)

    tape = _simple_tape(hours=48, n_items=2, case_pack=6)
    spy = _RecordingPolicy()
    run_tape(
        tape,
        spy,
        measured_start_hour=0,
        initial_on_hand=np.array([4, 4], dtype=np.int64),
        config=V2Config(enforce_case_pack=True),
    )
    assert len(spy.seen) > 0
    obs = spy.seen[0]
    for f in dataclasses.fields(obs):
        val = getattr(obs, f.name)
        if isinstance(val, np.ndarray):
            assert val.flags.writeable is False, f"{f.name} must be read-only"
            with pytest.raises(ValueError):
                val.flat[0] = val.flat[0]
        elif isinstance(val, Mapping):
            for k, arr in val.items():
                if isinstance(arr, np.ndarray):
                    assert arr.flags.writeable is False, f"covariate {k} must be read-only"


def test_enforce_case_pack_rejects_non_multiple_orders() -> None:
    tape = _simple_tape(hours=48, n_items=2, case_pack=6)
    init = np.array([2, 2], dtype=np.int64)

    with pytest.raises(ValueError, match="case_pack|multiple|divisib"):
        run_tape(
            tape,
            _SpyBadPackPolicy(),
            measured_start_hour=0,
            initial_on_hand=init,
            config=V2Config(enforce_case_pack=True),
        )

    # Without enforcement, the same policy is allowed.
    out = run_tape(
        tape,
        _SpyBadPackPolicy(),
        measured_start_hour=0,
        initial_on_hand=init,
        config=V2Config(enforce_case_pack=False),
    )
    assert out.conserved is True


@pytest.mark.parametrize("mode", ["nearest", "ceil", "floor"])
@pytest.mark.parametrize("pack", [1, 4, 6, 12])
def test_project_to_case_pack_outputs_non_negative_multiples(mode: str, pack: int) -> None:
    raw = np.array([-10, -1, 0, 1, 2, 3, 4, 5, 6, 9, 15, 23], dtype=np.int64)
    packs = np.full_like(raw, pack)
    projected = project_to_case_pack(raw, packs, mode=mode)
    assert projected.dtype == np.int64
    assert np.all(projected >= 0)
    assert np.all(projected % pack == 0)

    if mode == "nearest" and pack == 6:
        # Ties (3, 9, 15) round up.
        assert projected[raw == 3][0] == 6
        assert projected[raw == 9][0] == 12
        assert projected[raw == 15][0] == 18


def test_data_quality_false_triggers_logged_fallback() -> None:
    dq = np.ones((72, 2), dtype=bool)
    dq[22, 0] = False  # cut-off hour for item 0 on day 0
    tape = _simple_tape(hours=72, n_items=2, case_pack=6, data_quality_ok=dq)
    mean_table = np.full((168, 2), 2.0, dtype=np.float64)
    policy = WasteAwareStaticPolicy(
        suppliers=tape.suppliers,
        item_supplier=tape.item_supplier,
        mean_table_168=mean_table,
        factors=np.ones((2, 6), dtype=np.float64),
    )
    out = run_tape(
        tape,
        policy,
        measured_start_hour=0,
        initial_on_hand=np.zeros(2, dtype=np.int64),
        config=V2Config(enforce_case_pack=True, record_decisions=True),
    )
    assert out.conserved is True
    bad_recs = [d for d in out.decisions if d.hour == 22 and d.item_index == 0]
    good_recs = [d for d in out.decisions if d.hour == 22 and d.item_index == 1]
    assert len(bad_recs) == 1
    assert bad_recs[0].used_fallback is True
    assert bad_recs[0].projected_order == 0
    assert len(good_recs) == 1
    assert good_recs[0].used_fallback is False
