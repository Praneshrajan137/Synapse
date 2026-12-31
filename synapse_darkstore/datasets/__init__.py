"""Multi-dataset public benchmark adapters with license-tier tagging and honest skips."""

from __future__ import annotations

from synapse_darkstore.datasets.favorita import (
    FAVORITA_PERISHABLE_WEIGHT,
    SKIPPED_NO_CREDENTIALS,
    DatasetSkippedError,
    MultiStorePanel,
    load_favorita,
    make_synthetic_favorita,
)
from synapse_darkstore.datasets.m5 import (
    eval_global_signal_gbdt,
    load_m5,
    make_synthetic_m5,
)

__all__ = [
    "FAVORITA_PERISHABLE_WEIGHT",
    "SKIPPED_NO_CREDENTIALS",
    "DatasetSkippedError",
    "MultiStorePanel",
    "eval_global_signal_gbdt",
    "load_favorita",
    "load_m5",
    "make_synthetic_favorita",
    "make_synthetic_m5",
]
