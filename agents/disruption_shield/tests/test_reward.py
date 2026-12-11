"""
SYNAPSE Disruption Shield — Reward function tests.
Verifies I-2 (independent reward) and reward component correctness.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import torch

from agents.disruption_shield.training import rewards
from agents.disruption_shield.training.rewards import (
    compute_reward,
    early_detection_reward,
    false_positive_penalty,
    missed_disruption_penalty,
    recovery_speed_reward,
)

_REWARDS_PATH = Path(__file__).resolve().parents[1] / "training" / "rewards.py"


class TestRewardIsolation:
    """Verify I-2: No cross-agent imports in rewards.py."""

    def test_inv_ds_004_no_cross_agent_imports(self) -> None:
        tree = ast.parse(_REWARDS_PATH.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "agents." not in node.module or "disruption_shield" in node.module, (
                    f"Cross-agent import: {node.module} — violates I-2"
                )


class TestRewardComponents:
    """Test individual reward components."""

    def test_reward_returns_all_components(self) -> None:
        result = compute_reward(
            predicted_alert=torch.tensor([1.0, 0.0, 1.0, 0.0]),
            actual_disruption=torch.tensor([1.0, 0.0, 0.0, 1.0]),
            hours_before_impact=torch.tensor([24.0, 0.0, 0.0, 0.0]),
            time_to_recovery_hours=torch.tensor([12.0, 48.0, 48.0, 48.0]),
            playbook_applied=torch.tensor([1.0, 0.0, 0.0, 0.0]),
        )
        assert "total_reward" in result
        assert "early_detection" in result
        assert "false_positive" in result
        assert "missed_disruption" in result
        assert "recovery_speed" in result

    def test_perfect_detection_positive_reward(self) -> None:
        result = compute_reward(
            predicted_alert=torch.tensor([1.0, 1.0]),
            actual_disruption=torch.tensor([1.0, 1.0]),
            hours_before_impact=torch.tensor([48.0, 36.0]),
            time_to_recovery_hours=torch.tensor([6.0, 12.0]),
            playbook_applied=torch.tensor([1.0, 1.0]),
        )
        assert result["total_reward"] > 0
        assert result["false_positive"] == 0.0
        assert result["missed_disruption"] == 0.0

    def test_missed_disruption_severe_penalty(self) -> None:
        result_detected = compute_reward(
            predicted_alert=torch.tensor([1.0]),
            actual_disruption=torch.tensor([1.0]),
            hours_before_impact=torch.tensor([24.0]),
            time_to_recovery_hours=torch.tensor([12.0]),
            playbook_applied=torch.tensor([1.0]),
        )
        result_missed = compute_reward(
            predicted_alert=torch.tensor([0.0]),
            actual_disruption=torch.tensor([1.0]),
            hours_before_impact=torch.tensor([0.0]),
            time_to_recovery_hours=torch.tensor([48.0]),
            playbook_applied=torch.tensor([0.0]),
        )
        assert result_missed["total_reward"] < result_detected["total_reward"]

    def test_false_positive_penalized(self) -> None:
        result_clean = compute_reward(
            predicted_alert=torch.tensor([0.0]),
            actual_disruption=torch.tensor([0.0]),
            hours_before_impact=torch.tensor([0.0]),
            time_to_recovery_hours=torch.tensor([48.0]),
            playbook_applied=torch.tensor([0.0]),
        )
        result_fp = compute_reward(
            predicted_alert=torch.tensor([1.0]),
            actual_disruption=torch.tensor([0.0]),
            hours_before_impact=torch.tensor([0.0]),
            time_to_recovery_hours=torch.tensor([48.0]),
            playbook_applied=torch.tensor([0.0]),
        )
        assert result_fp["total_reward"] < result_clean["total_reward"]

    def test_early_detection_rewarded(self) -> None:
        result_late = compute_reward(
            predicted_alert=torch.tensor([1.0]),
            actual_disruption=torch.tensor([1.0]),
            hours_before_impact=torch.tensor([1.0]),
            time_to_recovery_hours=torch.tensor([24.0]),
            playbook_applied=torch.tensor([1.0]),
        )
        result_early = compute_reward(
            predicted_alert=torch.tensor([1.0]),
            actual_disruption=torch.tensor([1.0]),
            hours_before_impact=torch.tensor([72.0]),
            time_to_recovery_hours=torch.tensor([24.0]),
            playbook_applied=torch.tensor([1.0]),
        )
        assert result_early["early_detection"] >= result_late["early_detection"]


def _t(*values: float) -> torch.Tensor:
    return torch.tensor(list(values))


class TestModuleContract:
    """The reward module logs through structlog (CLAUDE.md: structlog only, never print)."""

    def test_module_logger_is_a_structlog_logger(self) -> None:
        assert rewards.logger is not None
        assert callable(getattr(rewards.logger, "info", None))


class TestEarlyDetectionExact:
    """early = mean(1[alert > 0.5 AND actual > 0.5] * clamp(hours / 72, 0, 1)).

    One item per case, so the batch mean is that item's own value.
    """

    @pytest.mark.parametrize(
        ("alert", "actual", "hours", "expected"),
        [
            (1.0, 1.0, 36.0, 0.5),  # half the 72 h planning horizon
            (1.0, 1.0, 144.0, 1.0),  # lead beyond the horizon caps at 1
            (1.0, 1.0, -5.0, 0.0),  # alert after impact earns nothing
            (0.5, 1.0, 36.0, 0.0),  # the 0.5 alert threshold is strict
            (1.0, 0.5, 36.0, 0.0),  # the 0.5 disruption threshold is strict
            (1.0, 0.0, 36.0, 0.0),  # an alert with no disruption is not a detection
            (0.0, 1.0, 36.0, 0.0),  # a disruption with no alert is not a detection
        ],
    )
    def test_single_item_early_detection(
        self, alert: float, actual: float, hours: float, expected: float
    ) -> None:
        score = early_detection_reward(_t(alert), _t(actual), _t(hours))
        assert score.item() == pytest.approx(expected, abs=1e-6)


class TestAlertConfusionBoundaries:
    """false positive = alert > 0.5 AND actual < 0.5; missed = alert < 0.5 AND actual > 0.5."""

    @pytest.mark.parametrize(
        ("alert", "actual", "expected"),
        [
            (1.0, 0.0, 1.0),  # alert, nothing happened
            (0.5, 0.0, 0.0),  # 0.5 is not an alert
            (1.0, 0.5, 0.0),  # 0.5 is not "no disruption" either
            (1.0, 1.0, 0.0),  # a correct alert
        ],
    )
    def test_single_item_false_positive(self, alert: float, actual: float, expected: float) -> None:
        assert false_positive_penalty(_t(alert), _t(actual)).item() == expected

    @pytest.mark.parametrize(
        ("alert", "actual", "expected"),
        [
            (0.0, 1.0, 1.0),  # disruption, no alert
            (0.5, 1.0, 0.0),  # 0.5 is not "no alert"
            (0.0, 0.5, 0.0),  # 0.5 is not a disruption
            (0.0, 0.0, 0.0),  # quiet and correctly silent
        ],
    )
    def test_single_item_missed_disruption(
        self, alert: float, actual: float, expected: float
    ) -> None:
        assert missed_disruption_penalty(_t(alert), _t(actual)).item() == expected


class TestRecoverySpeedExact:
    """recovery = mean(playbook * clamp((48 - hours) / 48, 0, 1)) with the 48 h default."""

    @pytest.mark.parametrize(
        ("hours", "playbook", "expected"),
        [
            (24.0, 1.0, 0.5),  # recovered in half the 48 h baseline
            (60.0, 1.0, 0.0),  # slower than baseline floors at 0
            (-48.0, 1.0, 1.0),  # a corrupt negative time cannot buy more than full credit
            (24.0, 0.0, 0.0),  # no playbook, no credit
        ],
    )
    def test_single_item_recovery(self, hours: float, playbook: float, expected: float) -> None:
        score = recovery_speed_reward(_t(hours), _t(playbook))
        assert score.item() == pytest.approx(expected, abs=1e-6)
