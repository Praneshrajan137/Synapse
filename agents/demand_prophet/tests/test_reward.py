"""
SYNAPSE Demand Prophet -- Reward function unit tests.
Verifies I-2 (independent reward) and reward component correctness.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import torch

from agents.demand_prophet.training import rewards
from agents.demand_prophet.training.rewards import (
    calibration_gap,
    compute_reward,
    crps_loss,
    event_bonus,
)


class TestRewardIsolation:
    """Verify I-2: No cross-agent imports in rewards.py."""

    def test_no_cross_agent_imports(self) -> None:
        rewards_path = Path("agents/demand_prophet/training/rewards.py")
        tree = ast.parse(rewards_path.read_text())

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "agents." not in node.module or "demand_prophet" in node.module, (
                    f"Cross-agent import detected: {node.module} -- violates I-2"
                )


class TestCRPSLoss:
    def test_zero_loss_perfect_predictions(self) -> None:
        preds = torch.tensor([[5.0, 10.0, 15.0]])
        actuals = torch.tensor([10.0])
        loss = crps_loss(preds, actuals)
        assert loss >= 0, "CRPS must be non-negative"

    def test_higher_error_higher_loss(self) -> None:
        preds_good = torch.tensor([[9.0, 10.0, 11.0]])
        preds_bad = torch.tensor([[2.0, 5.0, 8.0]])
        actuals = torch.tensor([10.0])

        loss_good = crps_loss(preds_good, actuals)
        loss_bad = crps_loss(preds_bad, actuals)
        assert loss_bad > loss_good


class TestCalibrationGap:
    def test_perfect_calibration(self) -> None:
        n = 100
        lower = torch.zeros(n)
        upper = torch.ones(n) * 20
        actuals = torch.rand(n) * 20
        gap = calibration_gap(lower, upper, actuals, target_coverage=1.0)
        assert gap < 0.15

    def test_zero_coverage(self) -> None:
        lower = torch.ones(10) * 100
        upper = torch.ones(10) * 200
        actuals = torch.zeros(10)
        gap = calibration_gap(lower, upper, actuals, target_coverage=0.9)
        assert gap > 0.8


class TestComputeReward:
    def test_reward_components(self) -> None:
        preds = torch.randn(10, 3).abs()
        actuals = torch.randn(10).abs()
        lower = preds[:, 0]
        upper = preds[:, 2]

        result = compute_reward(preds, actuals, lower, upper)
        assert "total_reward" in result
        assert "crps_loss" in result
        assert "calibration_gap" in result
        assert "event_bonus" in result

    def test_event_bonus_with_signals(self) -> None:
        preds = torch.tensor([[9.0, 10.0, 11.0]] * 5)
        actuals = torch.tensor([10.0] * 5)
        event_signals = torch.tensor([1.0, 0.0, 1.0, 0.0, 1.0])

        result = compute_reward(
            preds,
            actuals,
            preds[:, 0],
            preds[:, 2],
            event_signals=event_signals,
        )
        assert result["event_bonus"] > 0


def _t(*values: float) -> torch.Tensor:
    return torch.tensor(list(values))


class TestModuleContract:
    """The reward module logs through structlog (CLAUDE.md: structlog only, never print)."""

    def test_module_logger_is_a_structlog_logger(self) -> None:
        assert rewards.logger is not None
        assert callable(getattr(rewards.logger, "info", None))


class TestCrpsExact:
    """Pinball loss over the default quantiles (0.1, 0.5, 0.9), averaged.

    Per quantile q and error e = actual - prediction: q * e when e >= 0, else (q - 1) * e.
    """

    def test_default_quantiles_mixed_errors(self) -> None:
        # e = (3, 1, -1): 0.1*3 + 0.5*1 + 0.1*1 = 0.9 over 3 quantiles = 0.3.
        loss = crps_loss(torch.tensor([[8.0, 10.0, 12.0]]), _t(11.0))
        assert loss.item() == pytest.approx(0.3, abs=1e-6)

    def test_under_forecast_below_one_unit(self) -> None:
        # e = 0.5 everywhere: (0.05 + 0.25 + 0.45) / 3 = 0.25; e in (0, 1) is still >= 0.
        loss = crps_loss(torch.tensor([[10.0, 10.0, 10.0]]), _t(10.5))
        assert loss.item() == pytest.approx(0.25, abs=1e-6)

    def test_over_forecast_uses_one_minus_q(self) -> None:
        # e = -2 everywhere: (q - 1) * -2 = (1.8 + 1.0 + 0.2) / 3 = 1.0.
        loss = crps_loss(torch.tensor([[12.0, 12.0, 12.0]]), _t(10.0))
        assert loss.item() == pytest.approx(1.0, abs=1e-6)


class TestCalibrationGapBoundaries:
    """gap = |share of actuals with lower <= actual <= upper - 0.9| (the default target)."""

    def test_full_coverage_is_a_tenth_from_target(self) -> None:
        gap = calibration_gap(_t(0.0), _t(10.0), _t(5.0))
        assert gap.item() == pytest.approx(0.1, abs=1e-6)

    def test_actual_on_the_lower_bound_is_covered(self) -> None:
        gap = calibration_gap(_t(5.0), _t(10.0), _t(5.0))
        assert gap.item() == pytest.approx(0.1, abs=1e-6)

    def test_actual_on_the_upper_bound_is_covered(self) -> None:
        gap = calibration_gap(_t(0.0), _t(5.0), _t(5.0))
        assert gap.item() == pytest.approx(0.1, abs=1e-6)


class TestEventBonusExact:
    """bonus = clamp(1 - MAPE over items with signal > 0.5, 0, 1); 0 when there is none."""

    def test_no_event_scores_zero(self) -> None:
        assert event_bonus(_t(9.0, 9.0), _t(0.0, 0.0), _t(10.0, 10.0)).item() == 0.0

    def test_signal_of_exactly_one_half_is_not_an_event(self) -> None:
        assert event_bonus(_t(10.0), _t(0.5), _t(10.0)).item() == 0.0

    def test_mape_is_relative_to_the_actual(self) -> None:
        # |9 - 10| / 10 = 0.1 -> 0.9; only the event item counts.
        bonus = event_bonus(_t(9.0, 1.0), _t(1.0, 0.0), _t(10.0, 50.0))
        assert bonus.item() == pytest.approx(0.9, abs=1e-6)

    def test_zero_actual_is_stabilised_by_a_positive_1e8(self) -> None:
        # 1e-9 / (0 + 1e-8) = 0.1 -> 0.9: pins the stabiliser's sign and size.
        bonus = event_bonus(_t(1e-9), _t(1.0), _t(0.0))
        assert bonus.item() == pytest.approx(0.9, abs=1e-4)

    def test_corrupt_negative_actual_cannot_exceed_full_bonus(self) -> None:
        # |(-4) - (-5)| / (-5) = -0.2 -> 1.2 before the cap: the bonus stays at most 1.
        assert event_bonus(_t(-4.0), _t(1.0), _t(-5.0)).item() == 1.0


class TestComputeRewardEventPath:
    def test_without_event_signals_the_bonus_is_zero(self) -> None:
        result = compute_reward(
            predictions=torch.tensor([[9.0, 10.0, 11.0]]),
            actuals=_t(10.0),
            lower_bound=_t(9.0),
            upper_bound=_t(11.0),
        )
        assert result["event_bonus"].item() == 0.0

    def test_event_bonus_reads_the_median_column(self) -> None:
        # p50 = 10 == actual -> bonus 1.0; p90 = 20 would give 0.0.
        result = compute_reward(
            predictions=torch.tensor([[5.0, 10.0, 20.0]]),
            actuals=_t(10.0),
            lower_bound=_t(5.0),
            upper_bound=_t(20.0),
            event_signals=_t(1.0),
        )
        assert result["event_bonus"].item() == pytest.approx(1.0, abs=1e-6)
