"""The results comparison (session 7, A4): a run's circumstances may differ, not its numbers."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scripts.check_run.compare import compare


def _document() -> dict[str, Any]:
    return {
        "analysis": {"C1": True, "cells": {"N": {"delta": {"mean": 2.27}}}},
        "rows": {"N": [{"j": 0, "seed": 1, "synapse": {"cost": 206.5}}]},
        "per_item": {"items": ["a"], "cells": {"N": {"synapse": [1.0]}}},
        "orders_digest_by_cell": {"N": "ab"},
        "shock_did": {"S1": {"mean": -4.36}},
        "replicates": {"N": 200},
        "arms": ["lane", "synapse"],
        "code": {"combined": "cd"},
        "launches": {"synapse": {"spec": "ef", "argv": "01"}},
        "attempt": "dry-run",
        "round": None,
        "signature": None,
        "world": "W",
        "commit": "1" * 40,
        "freeze_c_sums_sha256": "2" * 64,
        "merge_environment": {"platform": "Linux"},
        "wall_seconds": 122.4,
        "parts": [{"sha256": "3" * 64, "cells": ["N"], "replicates": 20, "environment": {}}],
    }


def test_equal_computation_on_other_circumstances_is_equal() -> None:
    other = _document()
    other["commit"] = "9" * 40
    other["freeze_c_sums_sha256"] = "8" * 64
    other["merge_environment"] = {"platform": "Windows"}
    other["wall_seconds"] = 13.0
    other["parts"][0]["sha256"] = "7" * 64
    other["parts"][0]["environment"] = {"utc": "later"}
    assert compare(_document(), other) == []


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("analysis", "cells", "N", "delta", "mean"), 2.2700000000000005),
        (("rows", "N", 0, "seed"), 2),
        (("per_item", "cells", "N", "synapse", 0), 1.5),
        (("orders_digest_by_cell", "N"), "ac"),
        (("shock_did", "S1", "mean"), -4.35),
        (("replicates", "N"), 199),
        (("code", "combined"), "ce"),
        (("launches", "synapse", "argv"), "02"),
        (("signature",), "ab" * 48),
    ],
)
def test_each_computed_field_is_compared_to_the_bit(path: tuple[Any, ...], value: Any) -> None:
    other = copy.deepcopy(_document())
    target: Any = other
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    assert compare(_document(), other) == [path[0]]


def test_a_part_with_other_cells_or_replicates_differs() -> None:
    other = _document()
    other["parts"][0]["replicates"] = 19
    assert compare(_document(), other) == ["parts (cells or replicates per part)"]
