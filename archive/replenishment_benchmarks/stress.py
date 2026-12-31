"""Operational robustness and validity stress suite for Replenishment v2.

Builds 8 deterministic, pre-registered stress scenarios (parameterized strictly before
scoring with zero demand peeking) and runs every policy arm on the exact same scenario
demand tape:

1. ``baseline``: unmodified ``eval_tape`` (FIFO, nominal lead times, ``data_quality_ok`` as given).
2. ``short_life``: every item's ``shelf_life_hours`` halved, floored at 12 hours (cell L analog).
3. ``supply_delay``: one deterministically chosen supplier has lead time doubled for a 3-day
   cutoff window via ``arrival_override`` (cell S2 analog).
4. ``supply_outage``: one deterministically chosen supplier delivers nothing during a 2-day
   window; orders placed in the window land after outage end + lead time and orders scheduled
   to arrive inside the window land at outage end (cell S3 analog).
5. ``non_fifo_50pct``: identical tape with ``non_fifo_share=0.50`` (50% of demand picks the
   freshest batch — Kabra, Jain & Karamshetty, M&SOM 2026).
6. ``phantom_stock_20pct``: wraps each policy in :class:`PhantomStockObserver` (leaving
   ground-truth ``env.py`` untouched) to inflate observed ``on_hand`` batches by +20%
   (exact ``ceil(1.2 * batch)``) on 10% of deterministically chosen SKUs (Rekik et al. 2026).
7. ``case_pack_6``: sets ``case_pack=6`` on every item with ``enforce_case_pack=True``.
8. ``missing_stock_flag``: sets ``data_quality_ok=False`` on 10% of deterministically chosen
   SKUs for a 3-day window inside measured eval to verify safe logged fallback.
"""

from __future__ import annotations

import dataclasses
import logging
import math
from collections.abc import Mapping
from fractions import Fraction
from typing import TYPE_CHECKING, Any, Final

import numpy as np
import numpy.typing as npt

from synapse_kernel.release.objective import PRIMARY, Weights
from synapse_replenishment.env import V2Config, V2Observation, V2Outcome, V2Policy, run_tape
from synapse_replenishment.metrics import evaluate_outcome

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from synapse_replenishment.tape import ScenarioTape

__all__ = [
    "STRESS_SCENARIOS",
    "PhantomStockObserver",
    "StressResult",
    "StressScenario",
    "build_stress_scenarios",
    "render_stress_markdown",
    "run_stress_suite",
    "stress_results_to_dict",
]

logger = logging.getLogger(__name__)

I64 = npt.NDArray[np.int64]
F64 = npt.NDArray[np.float64]

HOURS_PER_DAY: Final[int] = 24
MIN_SHORT_LIFE_HOURS: Final[int] = 12
DELAY_WINDOW_HOURS: Final[int] = 3 * HOURS_PER_DAY
OUTAGE_WINDOW_HOURS: Final[int] = 2 * HOURS_PER_DAY
MISSING_DQ_WINDOW_HOURS: Final[int] = 3 * HOURS_PER_DAY
DEFAULT_AFFECTED_SHARE: Final[float] = 0.10
DEFAULT_PHANTOM_FACTOR: Final[float] = 1.2
DEFAULT_NON_FIFO_SHARE: Final[float] = 0.50
DEFAULT_STRESS_CASE_PACK: Final[int] = 6

STRESS_SCENARIOS: Final[tuple[str, ...]] = (
    "baseline",
    "short_life",
    "supply_delay",
    "supply_outage",
    "non_fifo_50pct",
    "phantom_stock_20pct",
    "case_pack_6",
    "missing_stock_flag",
)


def _select_affected_items(n_items: int, share: float = DEFAULT_AFFECTED_SHARE) -> tuple[int, ...]:
    """Deterministically select a spread of SKUs using only index count (zero peeking)."""
    if n_items <= 0:
        raise ValueError(f"n_items must be >= 1, got {n_items}")
    if not (0.0 < share <= 1.0):
        raise ValueError(f"share must lie in (0, 1], got {share!r}")
    count = max(1, math.ceil(share * n_items))
    return tuple(int((k * n_items) // count) for k in range(count))


def _select_primary_supplier(tape: ScenarioTape) -> int:
    """Deterministically choose the supplier carrying the most items (tie: lowest index)."""
    n_sup = len(tape.suppliers)
    counts = [int((tape.item_supplier == j).sum()) for j in range(n_sup)]
    return max(range(n_sup), key=lambda j: (counts[j], -j))


def _choose_eval_window(
    measured_start_hour: int,
    horizon: int,
    window_hours: int,
) -> tuple[int, int]:
    """Place a contiguous window strictly inside ``[measured_start_hour, horizon)``."""
    measured_hours = horizon - measured_start_hour
    if measured_hours <= 0:
        raise ValueError(f"measured_start_hour={measured_start_hour} must be < horizon={horizon}")
    offset = HOURS_PER_DAY if measured_hours >= window_hours + HOURS_PER_DAY else 0
    win_start = measured_start_hour + offset
    win_end = min(horizon, win_start + window_hours)
    return win_start, win_end


def _first_delivery_at_or_after(delivery_hours: tuple[int, ...], earliest: int) -> int:
    day = earliest // HOURS_PER_DAY
    for d in range(day, day + 3):
        for hod in delivery_hours:
            candidate = d * HOURS_PER_DAY + hod
            if candidate >= earliest:
                return candidate
    raise ValueError(
        f"supplier delivery schedule {delivery_hours} has no delivery after {earliest}"
    )


def _build_delay_overrides(
    tape: ScenarioTape,
    supplier_idx: int,
    win_start: int,
    win_end: int,
    *,
    multiplier: int = 2,
) -> dict[tuple[int, int], int]:
    """Double lead time for cutoffs of ``supplier_idx`` in ``[win_start, win_end)`` (S2 analog)."""
    spec = tape.suppliers[supplier_idx]
    cutoffs = set(spec.cutoff_hours)
    overrides: dict[tuple[int, int], int] = (
        dict(tape.arrival_override) if tape.arrival_override is not None else {}
    )
    for hour in range(win_start, win_end):
        if hour % HOURS_PER_DAY not in cutoffs:
            continue
        nominal = hour + spec.lead_time_hours
        prev_due = overrides.get((supplier_idx, hour), nominal)
        delayed = _first_delivery_at_or_after(
            spec.delivery_hours,
            hour + multiplier * spec.lead_time_hours,
        )
        # Ensure we never speed up a pre-existing override.
        if delayed > prev_due or (delayed != nominal and (supplier_idx, hour) not in overrides):
            overrides[(supplier_idx, hour)] = max(prev_due, delayed)
    return overrides


def _build_outage_overrides(
    tape: ScenarioTape,
    supplier_idx: int,
    win_start: int,
    win_end: int,
) -> dict[tuple[int, int], int]:
    """Block all deliveries for ``supplier_idx`` during ``[win_start, win_end)`` (S3 analog)."""
    horizon = int(tape.demand.shape[0])
    spec = tape.suppliers[supplier_idx]
    cutoffs = set(spec.cutoff_hours)
    overrides: dict[tuple[int, int], int] = (
        dict(tape.arrival_override) if tape.arrival_override is not None else {}
    )
    for hour in range(horizon):
        if hour % HOURS_PER_DAY not in cutoffs:
            continue
        nominal = hour + spec.lead_time_hours
        prev_due = overrides.get((supplier_idx, hour), nominal)
        if win_start <= hour < win_end:
            new_due = max(prev_due, win_end + spec.lead_time_hours)
            if new_due != nominal:
                overrides[(supplier_idx, hour)] = new_due
        elif win_start <= prev_due < win_end:
            new_due = win_end
            if new_due != nominal:
                overrides[(supplier_idx, hour)] = new_due
    return overrides


def _ceil_scaled_int(values: I64, factor: Fraction) -> I64:
    """Exact integer ``ceil(values * factor)`` for non-negative integers, zero for zeros."""
    num = factor.numerator
    den = factor.denominator
    positive = values > 0
    scaled = (values * num + (den - 1)) // den
    out: I64 = np.where(positive, scaled, 0).astype(np.int64)
    return out


class PhantomStockObserver:
    """Policy wrapper that inflates *observed* ``on_hand`` without touching ground-truth ``env``.

    Models phantom inventory / inventory record inaccuracy (Rekik et al. 2026): the simulator
    continues to deplete real physical stock, while the wrapped policy believes selected SKUs
    hold ``ceil(inflation_factor * batch)`` units in every non-empty batch slot.
    """

    def __init__(
        self,
        inner: V2Policy,
        phantom_item_indices: Sequence[int],
        *,
        inflation_factor: float = DEFAULT_PHANTOM_FACTOR,
    ) -> None:
        if not (math.isfinite(inflation_factor) and inflation_factor >= 1.0):
            raise ValueError(
                f"inflation_factor must be finite and >= 1.0, got {inflation_factor!r}"
            )
        self._inner = inner
        self._phantom_items = tuple(sorted({int(i) for i in phantom_item_indices}))
        self._inflation_factor = float(inflation_factor)
        self._factor_frac = Fraction(str(inflation_factor))
        self.last_decision_meta: Mapping[str, Any] | None = None

    @property
    def phantom_item_indices(self) -> tuple[int, ...]:
        """Item indices whose observed batch quantities are inflated."""
        return self._phantom_items

    @property
    def inflation_factor(self) -> float:
        """Multiplicative phantom-stock inflation factor."""
        return self._inflation_factor

    def start(self, n_items: int) -> None:
        for idx in self._phantom_items:
            if not 0 <= idx < n_items:
                raise ValueError(f"phantom item index {idx} out of range for n_items={n_items}")
        self._inner.start(n_items)
        self.last_decision_meta = None

    def decide(self, obs: V2Observation) -> I64:
        inflated = np.array(obs.on_hand, dtype=np.int64, copy=True)
        for idx in self._phantom_items:
            inflated[idx] = _ceil_scaled_int(inflated[idx], self._factor_frac)
        corrupted_obs = dataclasses.replace(obs, on_hand=inflated)
        orders: I64 = self._inner.decide(corrupted_obs)
        meta = getattr(self._inner, "last_decision_meta", None)
        self.last_decision_meta = meta if isinstance(meta, Mapping) else None
        return orders


@dataclasses.dataclass(frozen=True)
class StressScenario:
    """One pre-registered stress scenario definition built strictly before scoring."""

    name: str
    description: str
    tape: ScenarioTape
    config: V2Config
    phantom_item_indices: tuple[int, ...] = ()
    phantom_inflation_factor: float = 1.0
    affected_supplier_index: int | None = None
    affected_window_hours: tuple[int, int] | None = None
    affected_item_indices: tuple[int, ...] = ()


@dataclasses.dataclass(frozen=True)
class StressResult:
    """Evaluation summary for one ``(scenario, arm)`` pair."""

    scenario: str
    arm: str
    total_cost_per_day: float
    delta_vs_a_pct: float | None
    delta_vs_baseline_cost: float | None
    delta_vs_baseline_pct: float | None
    fill_rate: float
    osa_rate: float
    waste_share: float
    fallback_count: int
    constraint_violations: int
    conserved: bool
    demand_digest: str
    is_phantom_stock: bool
    metadata: dict[str, Any] = dataclasses.field(default_factory=dict)


def build_stress_scenarios(
    eval_tape: ScenarioTape,
    *,
    measured_start_hour: int,
    base_config: V2Config | None = None,
    phantom_share: float = DEFAULT_AFFECTED_SHARE,
    phantom_inflation_factor: float = DEFAULT_PHANTOM_FACTOR,
    missing_dq_share: float = DEFAULT_AFFECTED_SHARE,
    non_fifo_share: float = DEFAULT_NON_FIFO_SHARE,
    stress_case_pack: int = DEFAULT_STRESS_CASE_PACK,
) -> list[StressScenario]:
    """Build the 8 deterministic operational stress scenarios from ``eval_tape``.

    All parameters (affected supplier, affected SKUs, window offsets, inflation factor,
    and shelf-life halving) depend only on tape structure and caller configuration — never
    on realized demand or policy performance.
    """
    horizon, n_items = eval_tape.demand.shape
    if not (0 <= measured_start_hour < horizon):
        raise ValueError(
            f"measured_start_hour={measured_start_hour} must satisfy 0 <= h < {horizon}"
        )
    if stress_case_pack < 1:
        raise ValueError(f"stress_case_pack must be >= 1, got {stress_case_pack}")

    cfg_base = (
        base_config
        if base_config is not None
        else V2Config(enforce_case_pack=True, record_decisions=True)
    )
    primary_sup = _select_primary_supplier(eval_tape)
    sup_name = eval_tape.suppliers[primary_sup].name
    delay_win = _choose_eval_window(measured_start_hour, horizon, DELAY_WINDOW_HOURS)
    outage_win = _choose_eval_window(measured_start_hour, horizon, OUTAGE_WINDOW_HOURS)
    dq_win = _choose_eval_window(measured_start_hour, horizon, MISSING_DQ_WINDOW_HOURS)

    phantom_items = _select_affected_items(n_items, phantom_share)
    dq_items = _select_affected_items(n_items, missing_dq_share)

    # 2. short_life (cell L analog): halve shelf life, floored at 12h.
    short_life = np.maximum(eval_tape.shelf_life_hours // 2, MIN_SHORT_LIFE_HOURS).astype(np.int64)
    tape_short_life = dataclasses.replace(eval_tape, shelf_life_hours=short_life)

    # 3. supply_delay (cell S2 analog): double lead time over a 3-day cutoff window.
    delay_overrides = _build_delay_overrides(
        eval_tape, primary_sup, delay_win[0], delay_win[1], multiplier=2
    )
    tape_delay = dataclasses.replace(eval_tape, arrival_override=delay_overrides or None)

    # 4. supply_outage (cell S3 analog): zero deliveries during a 2-day window.
    outage_overrides = _build_outage_overrides(eval_tape, primary_sup, outage_win[0], outage_win[1])
    tape_outage = dataclasses.replace(eval_tape, arrival_override=outage_overrides or None)

    # 5. non_fifo_50pct: 50% of demand takes freshest batch (LIFO).
    cfg_non_fifo = V2Config(
        enforce_case_pack=cfg_base.enforce_case_pack,
        parity_mode=False,
        non_fifo_share=non_fifo_share,
        record_decisions=cfg_base.record_decisions,
    )

    # 7. case_pack_6: enforce uniform case_pack=6.
    tape_cp6 = dataclasses.replace(
        eval_tape,
        case_pack=np.full(n_items, stress_case_pack, dtype=np.int64),
    )
    cfg_cp6 = V2Config(
        enforce_case_pack=True,
        parity_mode=cfg_base.parity_mode,
        non_fifo_share=cfg_base.non_fifo_share,
        record_decisions=cfg_base.record_decisions,
    )

    # 8. missing_stock_flag: mark data_quality_ok=False on 10% SKUs for 3 days.
    dq_arr = eval_tape.data_quality_ok.copy()
    dq_arr[dq_win[0] : dq_win[1], list(dq_items)] = False
    tape_missing_dq = dataclasses.replace(eval_tape, data_quality_ok=dq_arr)

    return [
        StressScenario(
            name="baseline",
            description="Unmodified eval tape (FIFO, nominal lead times, baseline case pack).",
            tape=eval_tape,
            config=cfg_base,
        ),
        StressScenario(
            name="short_life",
            description=f"All SKU shelf_life_hours halved, floored at {MIN_SHORT_LIFE_HOURS}h.",
            tape=tape_short_life,
            config=cfg_base,
        ),
        StressScenario(
            name="supply_delay",
            description=(
                f"Supplier {sup_name} (idx={primary_sup}) lead time doubled for cutoffs "
                f"in hours [{delay_win[0]}, {delay_win[1]})."
            ),
            tape=tape_delay,
            config=cfg_base,
            affected_supplier_index=primary_sup,
            affected_window_hours=delay_win,
        ),
        StressScenario(
            name="supply_outage",
            description=(
                f"Supplier {sup_name} (idx={primary_sup}) delivers nothing in hours "
                f"[{outage_win[0]}, {outage_win[1]}); orders delayed past outage end + lead time."
            ),
            tape=tape_outage,
            config=cfg_base,
            affected_supplier_index=primary_sup,
            affected_window_hours=outage_win,
        ),
        StressScenario(
            name="non_fifo_50pct",
            description=(
                f"Identical tape with non_fifo_share={non_fifo_share:.2f} "
                "(Kabra, Jain & Karamshetty M&SOM 2026 customer picking)."
            ),
            tape=eval_tape,
            config=cfg_non_fifo,
        ),
        StressScenario(
            name="phantom_stock_20pct",
            description=(
                f"Observed on_hand inflated by +{(phantom_inflation_factor - 1.0) * 100.0:.0f}% "
                f"(exact ceil) on {len(phantom_items)}/{n_items} SKUs via PhantomStockObserver "
                "(Rekik et al. 2026)."
            ),
            tape=eval_tape,
            config=cfg_base,
            phantom_item_indices=phantom_items,
            phantom_inflation_factor=phantom_inflation_factor,
            affected_item_indices=phantom_items,
        ),
        StressScenario(
            name="case_pack_6",
            description=f"Enforces uniform case_pack={stress_case_pack} across all SKUs.",
            tape=tape_cp6,
            config=cfg_cp6,
        ),
        StressScenario(
            name="missing_stock_flag",
            description=(
                f"data_quality_ok=False on {len(dq_items)}/{n_items} SKUs for hours "
                f"[{dq_win[0]}, {dq_win[1]}) (verifies safe zero-order fallback)."
            ),
            tape=tape_missing_dq,
            config=cfg_base,
            affected_window_hours=dq_win,
            affected_item_indices=dq_items,
        ),
    ]


def _scenario_metadata(scenario: StressScenario) -> dict[str, Any]:
    meta: dict[str, Any] = {"description": scenario.description}
    if scenario.affected_supplier_index is not None:
        sup_idx = scenario.affected_supplier_index
        meta["affected_supplier_index"] = sup_idx
        meta["affected_supplier_name"] = scenario.tape.suppliers[sup_idx].name
    if scenario.affected_window_hours is not None:
        meta["affected_window_hours"] = list(scenario.affected_window_hours)
    if scenario.affected_item_indices:
        meta["affected_item_count"] = len(scenario.affected_item_indices)
        meta["affected_item_indices"] = list(scenario.affected_item_indices)
    if scenario.phantom_item_indices:
        meta["phantom_inflation_factor"] = scenario.phantom_inflation_factor
        meta["bottleneck_note"] = (
            "Inventory record inaccuracy corrupts observed stock for every policy equally; "
            "no forecasting or RL model can fix missing physical truth."
        )
    return meta


def _relative_pct(value: float, reference: float) -> float | None:
    if not (math.isfinite(value) and math.isfinite(reference)) or reference <= 0.0:
        return None
    return (value - reference) / reference * 100.0


def run_stress_suite(
    eval_tape: ScenarioTape,
    initial_on_hand: I64,
    policy_factories: Mapping[str, Callable[[], V2Policy]],
    *,
    measured_start_hour: int,
    weights: Weights = PRIMARY,
    expected_daily_rate: F64 | None = None,
    base_config: V2Config | None = None,
    scenarios: Sequence[StressScenario] | None = None,
    reference_arm: str = "A",
) -> list[StressResult]:
    """Run all stress scenarios across all policy factories and return ``StressResult`` rows.

    Each factory is invoked freshly per ``(scenario, arm)`` so no internal policy state leaks
    across scenarios. Demand digests are verified identical across arms in every scenario.
    """
    if not policy_factories:
        raise ValueError("policy_factories must be non-empty")
    horizon = int(eval_tape.demand.shape[0])
    measured_hours = horizon - measured_start_hour
    if measured_hours <= 0:
        raise ValueError(f"measured_start_hour={measured_start_hour} must be < horizon={horizon}")
    measured_days = measured_hours / HOURS_PER_DAY

    scenario_list = (
        list(scenarios)
        if scenarios is not None
        else build_stress_scenarios(
            eval_tape,
            measured_start_hour=measured_start_hour,
            base_config=base_config,
        )
    )

    arm_names = list(policy_factories.keys())
    raw_rows: list[tuple[StressScenario, str, V2Outcome, float, float, float, float, int, int]] = []
    baseline_costs: dict[str, float] = {}
    ref_costs_by_scenario: dict[str, float] = {}

    for scenario in scenario_list:
        digest = scenario.tape.demand_digest()
        for arm in arm_names:
            policy = policy_factories[arm]()
            if scenario.phantom_item_indices:
                policy = PhantomStockObserver(
                    policy,
                    scenario.phantom_item_indices,
                    inflation_factor=scenario.phantom_inflation_factor,
                )
            outcome = run_tape(
                scenario.tape,
                policy,
                measured_start_hour=measured_start_hour,
                initial_on_hand=initial_on_hand,
                config=scenario.config,
            )
            metrics = evaluate_outcome(
                scenario.tape,
                outcome,
                arm=arm,
                measured_days=measured_days,
                weights=weights,
                expected_daily_rate=expected_daily_rate,
            )
            if scenario.name == "baseline":
                baseline_costs[arm] = metrics.total_cost_per_day
            if arm == reference_arm:
                ref_costs_by_scenario[scenario.name] = metrics.total_cost_per_day
            if scenario.tape.demand_digest() != digest:
                raise RuntimeError(f"demand_digest mutated during {scenario.name}/{arm}")
            raw_rows.append(
                (
                    scenario,
                    arm,
                    outcome,
                    metrics.total_cost_per_day,
                    metrics.fill_rate,
                    metrics.osa_rate,
                    metrics.waste_share,
                    metrics.fallback_count,
                    metrics.constraint_violations,
                )
            )
            logger.info(
                "Stress scenario=%s arm=%s cost=%.3f fill=%.3f waste=%.2f%% "
                "fallbacks=%d violations=%d conserved=%s",
                scenario.name,
                arm,
                metrics.total_cost_per_day,
                metrics.fill_rate,
                100.0 * metrics.waste_share,
                metrics.fallback_count,
                metrics.constraint_violations,
                outcome.conserved,
            )

    results: list[StressResult] = []
    for (
        scenario,
        arm,
        outcome,
        cost,
        fill,
        osa,
        waste_sh,
        fallbacks,
        violations,
    ) in raw_rows:
        ref_cost = ref_costs_by_scenario.get(scenario.name)
        delta_a_pct = (
            0.0
            if arm == reference_arm and ref_cost is not None
            else (_relative_pct(cost, ref_cost) if ref_cost is not None else None)
        )
        base_cost = baseline_costs.get(arm)
        if base_cost is not None:
            delta_base_cost: float | None = 0.0 if scenario.name == "baseline" else cost - base_cost
            delta_base_pct: float | None = (
                0.0 if scenario.name == "baseline" else _relative_pct(cost, base_cost)
            )
        else:
            delta_base_cost = None
            delta_base_pct = None
        results.append(
            StressResult(
                scenario=scenario.name,
                arm=arm,
                total_cost_per_day=cost,
                delta_vs_a_pct=delta_a_pct,
                delta_vs_baseline_cost=delta_base_cost,
                delta_vs_baseline_pct=delta_base_pct,
                fill_rate=fill,
                osa_rate=osa,
                waste_share=waste_sh,
                fallback_count=fallbacks,
                constraint_violations=violations,
                conserved=outcome.conserved,
                demand_digest=scenario.tape.demand_digest(),
                is_phantom_stock=bool(scenario.phantom_item_indices),
                metadata=_scenario_metadata(scenario),
            )
        )
    return results


def stress_results_to_dict(results: Sequence[StressResult]) -> dict[str, Any]:
    """Convert ``StressResult`` rows into a canonical JSON-ready dict."""
    phantom_impact = [
        {
            "arm": r.arm,
            "baseline_cost_per_day": (
                None
                if r.delta_vs_baseline_cost is None
                else r.total_cost_per_day - r.delta_vs_baseline_cost
            ),
            "phantom_cost_per_day": r.total_cost_per_day,
            "delta_vs_baseline_cost": r.delta_vs_baseline_cost,
            "delta_vs_baseline_pct": r.delta_vs_baseline_pct,
            "fill_rate": r.fill_rate,
            "waste_share": r.waste_share,
        }
        for r in results
        if r.is_phantom_stock
    ]
    rows = [dataclasses.asdict(r) for r in results]
    return {
        "scenarios": list(dict.fromkeys(r.scenario for r in results)),
        "arms": list(dict.fromkeys(r.arm for r in results)),
        "results": rows,
        "phantom_stock_impact_vs_baseline": phantom_impact,
    }


def _fmt_pct(value: float | None, *, signed: bool = True) -> str:
    if value is None or not math.isfinite(value):
        return "n/a"
    return f"{value:+.2f}%" if signed else f"{value:.2f}%"


def render_stress_markdown(
    results: Sequence[StressResult],
    *,
    title: str = "Operational Robustness & Validity Stress Suite",
) -> str:
    """Render stress suite results and phantom-stock bottleneck callout as Markdown."""
    lines: list[str] = [
        f"## {title}",
        "",
        "| Scenario | Arm | Cost/day | Delta vs A | Delta vs Base | Fill | OSA | "
        "Waste% | Fallbacks | Violations | Conserved | Digest (12) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | --- |",
    ]
    for r in results:
        delta_a = "ref" if r.delta_vs_a_pct == 0.0 and r.arm == "A" else _fmt_pct(r.delta_vs_a_pct)
        delta_b = (
            "ref"
            if r.scenario == "baseline" and r.delta_vs_baseline_pct == 0.0
            else _fmt_pct(r.delta_vs_baseline_pct)
        )
        lines.append(
            f"| {r.scenario} | {r.arm} | {r.total_cost_per_day:.3f} | {delta_a} | {delta_b} | "
            f"{r.fill_rate:.3f} | {r.osa_rate:.3f} | {100.0 * r.waste_share:.2f}% | "
            f"{r.fallback_count} | {r.constraint_violations} | "
            f"{'yes' if r.conserved else 'NO'} | `{r.demand_digest[:12]}` |"
        )

    phantom_rows = [r for r in results if r.is_phantom_stock]
    if phantom_rows:
        lines.extend(
            [
                "",
                "### Physical Bottleneck: Phantom Stock (+20% Observed Inventory on 10% SKUs)",
                "",
                "Phantom stock corrupts *every* policy equally because ground-truth shelf "
                "counts are unobserved (Rekik et al. 2026):",
                "",
                "| Arm | Phantom Cost/day | Delta vs Baseline (cost) | Delta vs Baseline (%) | "
                "Fill | Waste% |",
                "| --- | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for r in phantom_rows:
            cost_d = (
                "n/a" if r.delta_vs_baseline_cost is None else f"{r.delta_vs_baseline_cost:+.3f}"
            )
            lines.append(
                f"| {r.arm} | {r.total_cost_per_day:.3f} | {cost_d} | "
                f"{_fmt_pct(r.delta_vs_baseline_pct)} | {r.fill_rate:.3f} | "
                f"{100.0 * r.waste_share:.2f}% |"
            )

    lines.append("")
    return "\n".join(lines)
