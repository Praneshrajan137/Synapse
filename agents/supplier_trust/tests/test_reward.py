"""SYNAPSE Supplier Trust -- Reward function tests (I-2 isolation)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import torch

from agents.supplier_trust.training.rewards import (
    compute_calibration_score,
    compute_prediction_accuracy,
    compute_supplier_trust_reward,
    compute_trust_bias,
)


class TestRewardIsolation:
    """I-2: Agent-scoped reward -- no cross-agent imports allowed."""

    def test_no_cross_agent_imports(self) -> None:
        rewards_path = Path("agents/supplier_trust/training/rewards.py")
        tree = ast.parse(rewards_path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "agents." not in node.module or "supplier_trust" in node.module, (
                    f"Cross-agent import: {node.module} -- violates I-2"
                )

    def test_no_synapse_common_model_imports(self) -> None:
        """Reward functions must not import domain models -- pure tensor math only."""
        rewards_path = Path("agents/supplier_trust/training/rewards.py")
        tree = ast.parse(rewards_path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "synapse_common" not in node.module, (
                    f"Reward imports synapse_common: {node.module} -- keep reward pure"
                )


class TestSupplierTrustReward:
    """Test the composite reward formula: R = accuracy - 2.0*bias + 0.5*calibration."""

    def test_positive_total_reward(self) -> None:
        result = compute_supplier_trust_reward(
            prediction_accuracy=torch.tensor(0.9),
            trust_bias=torch.tensor(0.05),
            calibration=torch.tensor(0.85),
        )
        assert "total_reward" in result
        assert result["total_reward"].item() > 0

    def test_high_bias_penalises(self) -> None:
        low_bias = compute_supplier_trust_reward(
            prediction_accuracy=torch.tensor(0.9),
            trust_bias=torch.tensor(0.01),
            calibration=torch.tensor(0.8),
        )
        high_bias = compute_supplier_trust_reward(
            prediction_accuracy=torch.tensor(0.9),
            trust_bias=torch.tensor(0.5),
            calibration=torch.tensor(0.8),
        )
        assert low_bias["total_reward"].item() > high_bias["total_reward"].item()

    def test_reward_components_present(self) -> None:
        result = compute_supplier_trust_reward(
            prediction_accuracy=torch.tensor(0.8),
            trust_bias=torch.tensor(0.1),
            calibration=torch.tensor(0.7),
        )
        assert "prediction_accuracy" in result
        assert "trust_bias" in result
        assert "calibration" in result


class TestPredictionAccuracy:
    def test_perfect_prediction(self) -> None:
        acc = compute_prediction_accuracy(
            predicted_days=torch.tensor([3.0, 5.0]),
            observed_days=torch.tensor([3.0, 5.0]),
        )
        assert acc.item() == pytest.approx(1.0, abs=1e-6)

    def test_bounded_zero_one(self) -> None:
        acc = compute_prediction_accuracy(
            predicted_days=torch.tensor([1.0, 100.0]),
            observed_days=torch.tensor([100.0, 1.0]),
        )
        assert 0.0 <= acc.item() <= 1.0


class TestTrustBias:
    def test_zero_bias(self) -> None:
        bias = compute_trust_bias(
            trust_scores=torch.tensor([0.8, 0.9]),
            actual_reliability=torch.tensor([0.8, 0.9]),
        )
        assert bias.item() == pytest.approx(0.0, abs=1e-6)


class TestCalibrationScore:
    def test_perfect_calibration(self) -> None:
        observed = torch.tensor([2.0, 3.0, 4.0, 5.0, 6.0])
        p10 = torch.tensor([1.0, 1.0, 1.0, 1.0, 1.0])
        p90 = torch.tensor([10.0, 10.0, 10.0, 10.0, 10.0])
        score = compute_calibration_score(observed, p10, p90)
        assert score.item() > 0.5


def _t(*values: float) -> torch.Tensor:
    return torch.tensor(list(values))


class TestRewardFormulaExact:
    """R = accuracy - 2.0 * bias + 0.5 * calibration."""

    def test_calibration_is_scaled_by_one_half(self) -> None:
        # 0.9 - 2.0 * 0.1 + 0.5 * 0.8 = 1.1. Calibration must not be 1.0 here: at 1.0,
        # 0.5 * c and 0.5 / c agree.
        result = compute_supplier_trust_reward(
            prediction_accuracy=torch.tensor(0.9),
            trust_bias=torch.tensor(0.1),
            calibration=torch.tensor(0.8),
        )
        assert result["total_reward"].item() == pytest.approx(1.1, abs=1e-6)


class TestPredictionAccuracyExact:
    """accuracy = clamp(1 - mean(2|p - o| / (|p| + |o| + 1e-8)), 0, 1): one minus sMAPE."""

    def test_smape_exact_value(self) -> None:
        # 2 * |12 - 8| / (12 + 8) = 0.4 -> 0.6.
        assert compute_prediction_accuracy(_t(12.0), _t(8.0)).item() == pytest.approx(0.6, abs=1e-6)

    def test_smape_is_the_mean_over_suppliers(self) -> None:
        # (0.4 + 0.0) / 2 = 0.2 -> 0.8.
        accuracy = compute_prediction_accuracy(_t(12.0, 5.0), _t(8.0, 5.0))
        assert accuracy.item() == pytest.approx(0.8, abs=1e-6)

    def test_stabiliser_is_a_positive_1e8(self) -> None:
        # 2 * 2e-8 / (3e-8 + 1e-8 + 1e-8) = 0.8 -> 0.2: pins the stabiliser's sign and size.
        accuracy = compute_prediction_accuracy(_t(3e-8), _t(1e-8))
        assert accuracy.item() == pytest.approx(0.2, abs=1e-4)


class TestCalibrationBoundaries:
    """coverage counts observations with p10 <= observed <= p90; score = 1 - |coverage - 0.8|."""

    def test_observation_on_the_p10_bound_is_covered(self) -> None:
        score = compute_calibration_score(_t(2.0), p10=_t(2.0), p90=_t(9.0))
        assert score.item() == pytest.approx(0.8, abs=1e-6)  # coverage 1.0

    def test_observation_on_the_p90_bound_is_covered(self) -> None:
        score = compute_calibration_score(_t(9.0), p10=_t(2.0), p90=_t(9.0))
        assert score.item() == pytest.approx(0.8, abs=1e-6)  # coverage 1.0

    def test_eighty_percent_coverage_scores_one(self) -> None:
        observed = _t(1.0, 3.0, 5.0, 7.0, 20.0)
        score = compute_calibration_score(observed, p10=_t(*[1.0] * 5), p90=_t(*[7.0] * 5))
        assert score.item() == pytest.approx(1.0, abs=1e-6)
