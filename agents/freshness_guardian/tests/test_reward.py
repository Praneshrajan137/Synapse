"""
SYNAPSE Freshness Guardian — Reward function tests.
Verifies I-2 (independent reward) and reward component correctness.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
import torch

from agents.freshness_guardian.training import reward_config, rewards
from agents.freshness_guardian.training.rewards import (
    compute_reward,
    freshness_accuracy_reward,
    fssai_violation_penalty,
    markdown_timing_reward,
    unnecessary_markdown_penalty,
)

_REWARDS_PATH = Path(__file__).resolve().parents[1] / "training" / "rewards.py"


class TestRewardIsolation:
    """Verify I-2: No cross-agent imports in rewards.py."""

    def test_inv_fg_006_no_cross_agent_imports(self) -> None:
        tree = ast.parse(_REWARDS_PATH.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert "agents." not in node.module or "freshness_guardian" in node.module, (
                    f"Cross-agent import: {node.module} — violates I-2"
                )


class TestRewardComponents:
    """Test individual reward components."""

    def test_reward_returns_all_components(self) -> None:
        result = compute_reward(
            predicted_quality=torch.tensor([0.8, 0.6, 0.4]),
            actual_quality=torch.tensor([0.85, 0.55, 0.35]),
            markdown_applied=torch.tensor([0.0, 1.0, 1.0]),
            days_to_expiry=torch.tensor([10.0, 3.0, 0.5]),
            was_sold=torch.tensor([1.0, 1.0, 0.0]),
            temperature_deviation_hours=torch.tensor([0.0, 2.0, 6.0]),
            fssai_logged=torch.tensor([1.0, 1.0, 0.0]),
        )
        assert "total_reward" in result
        assert "freshness_accuracy" in result
        assert "markdown_timing" in result
        assert "fssai_violation" in result
        assert "unnecessary_markdown" in result

    def test_fssai_violation_penalized(self) -> None:
        result_compliant = compute_reward(
            predicted_quality=torch.tensor([0.8]),
            actual_quality=torch.tensor([0.8]),
            markdown_applied=torch.tensor([0.0]),
            days_to_expiry=torch.tensor([10.0]),
            was_sold=torch.tensor([1.0]),
            temperature_deviation_hours=torch.tensor([1.0]),
            fssai_logged=torch.tensor([1.0]),
        )
        result_violation = compute_reward(
            predicted_quality=torch.tensor([0.8]),
            actual_quality=torch.tensor([0.8]),
            markdown_applied=torch.tensor([0.0]),
            days_to_expiry=torch.tensor([10.0]),
            was_sold=torch.tensor([1.0]),
            temperature_deviation_hours=torch.tensor([10.0]),
            fssai_logged=torch.tensor([0.0]),
        )
        assert result_violation["total_reward"] < result_compliant["total_reward"]


def _t(*values: float) -> torch.Tensor:
    return torch.tensor(list(values))


class TestModuleContract:
    """The reward module logs through structlog (CLAUDE.md: structlog only, never print)."""

    def test_module_logger_is_a_structlog_logger(self) -> None:
        assert rewards.logger is not None
        assert callable(getattr(rewards.logger, "info", None))


class TestFreshnessAccuracyExact:
    """freshness_accuracy = clamp(1 - mean(|pred - actual| / (actual + 1e-8)), min=0)."""

    def test_perfect_prediction_scores_exactly_one(self) -> None:
        score = freshness_accuracy_reward(_t(0.5, 0.8), _t(0.5, 0.8))
        assert score.item() == pytest.approx(1.0, abs=1e-6)

    def test_relative_error_is_divided_by_actual_quality(self) -> None:
        # |0.4 - 0.5| / 0.5 = 0.2 -> 0.8: the error is relative to the ACTUAL quality.
        score = freshness_accuracy_reward(_t(0.4), _t(0.5))
        assert score.item() == pytest.approx(0.8, abs=1e-5)

    def test_error_larger_than_actual_clamps_at_zero(self) -> None:
        # |0.5 - 0.0| / 1e-8 is enormous: accuracy floors at 0, never goes negative or above 1.
        score = freshness_accuracy_reward(_t(0.5), _t(0.0))
        assert score.item() == 0.0

    def test_zero_quality_is_stabilised_by_a_positive_1e8(self) -> None:
        # 1e-9 / (0 + 1e-8) = 0.1 -> 0.9. Pins the stabiliser's sign and size.
        score = freshness_accuracy_reward(_t(1e-9), _t(0.0))
        assert score.item() == pytest.approx(0.9, abs=1e-4)


class TestMarkdownTimingBoundaries:
    """timely = applied > 0.5 AND sold > 0.5 AND days > 0; too_late = days <= 0 AND sold < 0.5.

    One item per case, so the batch mean is that item's own value:
    1.0 timely, -0.5 too late, 0.0 neither.
    """

    @pytest.mark.parametrize(
        ("applied", "sold", "days", "expected"),
        [
            (1.0, 1.0, 3.0, 1.0),  # timely
            (1.0, 1.0, 1.0, 1.0),  # one day left is still before expiry
            (0.5, 1.0, 3.0, 0.0),  # the 0.5 flag threshold is strict for "applied"
            (1.0, 0.5, 3.0, 0.0),  # ... and for "sold"
            (1.0, 0.0, 5.0, 0.0),  # applied but unsold, still in date: neither
            (0.0, 0.0, 5.0, 0.0),  # nothing happened, still in date: neither
            (1.0, 1.0, 0.0, 0.0),  # sold on the expiry day: not timely, not too late
            (0.0, 0.0, 0.0, -0.5),  # expired unsold: too late, half weight
            (0.0, 0.0, 1.0, 0.0),  # unsold with a day left is not yet too late
            (0.0, 0.5, 0.0, 0.0),  # the 0.5 "sold" threshold is strict for too-late too
            (0.0, 1.0, 0.0, 0.0),  # expired but sold: not too late
        ],
    )
    def test_single_item_timing(
        self, applied: float, sold: float, days: float, expected: float
    ) -> None:
        score = markdown_timing_reward(_t(applied), _t(days), _t(sold))
        assert score.item() == pytest.approx(expected, abs=1e-6)


class TestFssaiViolationBoundaries:
    """INV-FG-003: deviation > 4 h AND not logged (< 0.5) is a violation."""

    @pytest.mark.parametrize(
        ("deviation_hours", "logged", "expected"),
        [
            (4.5, 0.0, 1.0),  # over the 4 h default, unlogged: violation
            (4.0, 0.0, 0.0),  # exactly 4 h is not over the threshold
            (10.0, 1.0, 0.0),  # over 4 h but logged: compliant
            (0.0, 0.0, 0.0),  # unlogged but no deviation: compliant
            (10.0, 0.5, 0.0),  # the 0.5 "logged" threshold is strict
        ],
    )
    def test_inv_fg_003_single_item_violation(
        self, deviation_hours: float, logged: float, expected: float
    ) -> None:
        penalty = fssai_violation_penalty(_t(deviation_hours), _t(logged))
        assert penalty.item() == expected


class TestUnnecessaryMarkdownBoundaries:
    """unnecessary = applied > 0.5 AND days > 7 AND quality > 0.75 (the default threshold)."""

    @pytest.mark.parametrize(
        ("applied", "days", "quality", "expected"),
        [
            (1.0, 10.0, 0.9, 1.0),  # fresh, far from expiry, marked down: unnecessary
            (1.0, 8.0, 0.9, 1.0),  # eight days is more than seven
            (0.5, 10.0, 0.9, 0.0),  # the 0.5 "applied" threshold is strict
            (1.0, 7.0, 0.9, 0.0),  # exactly seven days is not more than seven
            (1.0, 10.0, 0.75, 0.0),  # exactly the 0.75 quality threshold is not above it
            (1.0, 3.0, 0.5, 0.0),  # near expiry and degraded: a justified markdown
            (0.0, 3.0, 0.9, 0.0),  # no markdown at all
        ],
    )
    def test_single_item_unnecessary(
        self, applied: float, days: float, quality: float, expected: float
    ) -> None:
        penalty = unnecessary_markdown_penalty(_t(applied), _t(days), _t(quality))
        assert penalty.item() == expected


class TestTotalComposition:
    """total = w_acc*accuracy + w_timing*timing - w_fssai*fssai - w_unnecessary*unnecessary."""

    def test_total_subtracts_both_penalties_with_spec_weights(self) -> None:
        result = compute_reward(
            predicted_quality=_t(0.9, 0.9),
            actual_quality=_t(0.9, 0.8),
            markdown_applied=_t(1.0, 1.0),
            days_to_expiry=_t(10.0, 3.0),
            was_sold=_t(1.0, 0.0),
            temperature_deviation_hours=_t(6.0, 0.0),
            fssai_logged=_t(0.0, 1.0),
        )
        w = reward_config.WEIGHTS
        assert result["unnecessary_markdown"].item() > 0.0
        assert result["fssai_violation"].item() > 0.0
        expected = (
            w["accuracy_weight"] * result["freshness_accuracy"]
            + w["timing_weight"] * result["markdown_timing"]
            - w["fssai_weight"] * result["fssai_violation"]
            - w["unnecessary_weight"] * result["unnecessary_markdown"]
        )
        assert result["total_reward"].item() == pytest.approx(expected.item(), abs=1e-6)

    def test_unnecessary_markdown_lowers_the_total(self) -> None:
        common = {
            "predicted_quality": _t(0.9),
            "actual_quality": _t(0.9),
            "days_to_expiry": _t(10.0),
            "was_sold": _t(0.0),
            "temperature_deviation_hours": _t(0.0),
            "fssai_logged": _t(1.0),
        }
        kept = compute_reward(markdown_applied=_t(0.0), **common)
        marked_down = compute_reward(markdown_applied=_t(1.0), **common)
        assert marked_down["unnecessary_markdown"].item() == 1.0
        assert marked_down["total_reward"].item() < kept["total_reward"].item()
