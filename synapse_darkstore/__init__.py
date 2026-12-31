"""Constrained multi-echelon dark-store simulation engine (pure Python + NumPy)."""

from __future__ import annotations

from synapse_darkstore.engine import (
    ConservationError,
    DarkStoreObs,
    PolicyAction,
    RunResult,
    load_checkpoint,
    run_preset_comparison,
    save_checkpoint,
    simulate,
)
from synapse_darkstore.eval_suite import run_ablation_suite
from synapse_darkstore.markdowns import MARKDOWN_TIERS, FoodSafetyError, choose_markdown_tier
from synapse_darkstore.policies import (
    IndependentStaticPolicy,
    IndependentTunedORPolicy,
    ProportionalMWAllocPolicy,
    SynapseDarkStorePolicy,
)
from synapse_darkstore.shrinkage_evsi import AuditCandidate, rank_evsi_audits
from synapse_darkstore.world import PRESETS, DarkStoreConfig, DarkStoreWorld, make_darkstore_world

__all__ = [
    "MARKDOWN_TIERS", "PRESETS", "AuditCandidate", "ConservationError", "DarkStoreConfig",
    "DarkStoreObs", "DarkStoreWorld", "FoodSafetyError", "IndependentStaticPolicy",
    "IndependentTunedORPolicy", "PolicyAction", "ProportionalMWAllocPolicy", "RunResult",
    "SynapseDarkStorePolicy", "choose_markdown_tier", "load_checkpoint", "make_darkstore_world",
    "rank_evsi_audits", "run_ablation_suite", "run_preset_comparison", "save_checkpoint",
    "simulate",
]
