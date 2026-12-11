"""SYNAPSE Routing Navigator -- Reward function tests (I-2 isolation)."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import torch

from agents.routing_navigator.training import reward_config
from agents.routing_navigator.training.rewards import (
    compute_freshness,
    compute_fuel_saved,
    compute_reward,
    compute_time_saved,
    gini_coefficient,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    _Savings = Callable[[torch.Tensor, torch.Tensor], torch.Tensor]


class TestRewardIsolation:
    def test_no_cross_agent_imports(self) -> None:
        rewards_path = Path("agents/routing_navigator/training/rewards.py")
        tree = ast.parse(rewards_path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "agents." not in node.module or "routing_navigator" in node.module, (
                    f"Cross-agent import: {node.module} -- violates I-2"
                )


class TestGiniCoefficient:
    def test_perfect_equality(self) -> None:
        earnings = torch.tensor([100.0, 100.0, 100.0, 100.0])
        gini = gini_coefficient(earnings)
        assert abs(gini.item()) < 0.01

    def test_max_inequality(self) -> None:
        earnings = torch.tensor([0.0, 0.0, 0.0, 100.0])
        gini = gini_coefficient(earnings)
        assert gini.item() > 0.5


class TestComputeReward:
    def test_components(self) -> None:
        result = compute_reward(
            route_times=torch.tensor([20.0, 25.0]),
            baseline_times=torch.tensor([30.0, 35.0]),
            route_fuel=torch.tensor([1.0, 1.5]),
            baseline_fuel=torch.tensor([2.0, 2.5]),
            rider_earnings=torch.tensor([100.0, 100.0]),
            freshness_violations=0,
            total_routes=2,
        )
        assert "total_reward" in result
        assert "gini_coefficient" in result
        assert result["fairness_score"].item() > 0.9


def _t(*values: float) -> torch.Tensor:
    return torch.tensor(list(values))


class TestGiniExact:
    """Gini = 2*sum(i * x_(i)) / (n * sum(x)) - (n + 1) / n over the ascending sort."""

    def test_single_rider_is_perfectly_fair(self) -> None:
        assert gini_coefficient(_t(250.0)).item() == 0.0

    def test_two_riders_exact_value(self) -> None:
        # sorted [1, 3]: 2 * (1*1 + 2*3) / (2 * 4) - 3/2 = 1.75 - 1.5 = 0.25.
        # Two riders are not short-circuited to "fair": only n <= 1 is.
        assert gini_coefficient(_t(3.0, 1.0)).item() == pytest.approx(0.25, abs=1e-6)

    def test_no_earnings_at_all_is_fair_not_undefined(self) -> None:
        # sum == 0 would divide by zero; the guard returns exactly 0.
        assert gini_coefficient(_t(0.0, 0.0, 0.0)).item() == 0.0

    def test_earnings_summing_to_one_are_not_short_circuited(self) -> None:
        # sorted [0.25, 0.75]: 2 * (0.25 + 1.5) / (2 * 1) - 1.5 = 0.25.
        assert gini_coefficient(_t(0.75, 0.25)).item() == pytest.approx(0.25, abs=1e-6)


@pytest.mark.parametrize("saved", [compute_time_saved, compute_fuel_saved])
class TestSavingsExact:
    """savings = clamp(mean((baseline - route) / (baseline + 1e-8)), 0, 1).

    Time and fuel share one formula, so each case runs against both.
    """

    def test_relative_saving_against_the_baseline(self, saved: _Savings) -> None:
        # (10 - 8) / 10 = 0.2: the saving is relative to the BASELINE.
        assert saved(_t(8.0), _t(10.0)).item() == pytest.approx(0.2, abs=1e-6)

    def test_saving_is_the_mean_over_routes(self, saved: _Savings) -> None:
        # (0.5 + 0.25) / 2 = 0.375.
        assert saved(_t(5.0, 30.0), _t(10.0, 40.0)).item() == pytest.approx(0.375, abs=1e-6)

    def test_slower_than_baseline_floors_at_zero(self, saved: _Savings) -> None:
        assert saved(_t(12.0), _t(10.0)).item() == 0.0

    def test_corrupt_negative_route_cannot_exceed_one(self, saved: _Savings) -> None:
        # (10 - (-5)) / 10 = 1.5: a corrupt reading must not buy more than a 100% saving.
        assert saved(_t(-5.0), _t(10.0)).item() == 1.0

    def test_zero_baseline_never_claims_a_saving(self, saved: _Savings) -> None:
        # (0 - 5) / (0 + 1e-8) is hugely negative -> 0; the stabiliser must be ADDED.
        assert saved(_t(5.0), _t(0.0)).item() == 0.0

    def test_stabiliser_is_1e8(self, saved: _Savings) -> None:
        # (1e-8 - 0) / (1e-8 + 1e-8) = 0.5 pins the stabiliser's size.
        assert saved(_t(0.0), _t(1e-8)).item() == pytest.approx(0.5, abs=1e-4)


class TestFreshnessExact:
    """freshness = 1 - violations / total_routes; no routes = 1.0."""

    def test_share_of_routes_without_violation(self) -> None:
        assert compute_freshness(2, 10).item() == pytest.approx(0.8, abs=1e-6)

    def test_one_violating_route_of_one_scores_zero(self) -> None:
        assert compute_freshness(1, 1).item() == 0.0

    def test_no_routes_scores_exactly_one(self) -> None:
        assert compute_freshness(0, 0).item() == 1.0


class TestTotalComposition:
    """total = w_time*time + w_fuel*fuel + w_freshness*freshness + w_fairness*(1 - gini)."""

    def test_fairness_is_one_minus_gini_and_total_uses_spec_weights(self) -> None:
        result = compute_reward(
            route_times=_t(8.0),
            baseline_times=_t(10.0),
            route_fuel=_t(1.5),
            baseline_fuel=_t(2.0),
            rider_earnings=_t(1.0, 3.0),
            freshness_violations=1,
            total_routes=4,
        )
        assert result["gini_coefficient"].item() == pytest.approx(0.25, abs=1e-6)
        assert result["fairness_score"].item() == pytest.approx(0.75, abs=1e-6)
        w = reward_config.WEIGHTS
        expected = w["w_time"] * 0.2 + w["w_fuel"] * 0.25 + w["w_freshness"] * 0.75
        expected += w["w_fairness"] * 0.75
        assert result["total_reward"].item() == pytest.approx(expected, abs=1e-5)
