"""Compare two results documents of the confirmatory runner in every computed field.

``python -m scripts.check_run.compare <a.json> <b.json>`` exits 0 only when every computed field is
equal: the analysis, every replicate's row, the per-item breakdown, each cell's SYNAPSE orders
digest, the shock cells' differences in differences, the replicates per cell, the arms, the
challenger code digest, each arm's launch digests, the attempt, round, signature and world. What may
differ is where and when a run happened, and on which commit and sums:
- ``commit`` and ``freeze_c_sums_sha256``;
- ``merge_environment`` and ``wall_seconds``;
- each part's sha256, environment and times, though not its cells or replicate count.

That is the comparison truth session 6 made between its dry runs (S6-M-45). Session 7 makes it
between the dry run through the confirmatory workflow (A4) and the frozen records.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

#: The fields that may differ between two runs of the same computation.
CIRCUMSTANCE = ("commit", "freeze_c_sums_sha256", "merge_environment", "wall_seconds", "parts")


def _parts_shape(document: dict[str, Any]) -> list[tuple[str, int]]:
    return sorted(
        (",".join(part.get("cells") or []), int(part.get("replicates") or 0))
        for part in document.get("parts") or []
    )


def compare(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Every computed field in which ``a`` and ``b`` differ; empty when the computation agrees."""
    differences = []
    for key in sorted(set(a) | set(b)):
        if key in CIRCUMSTANCE:
            continue
        if a.get(key) != b.get(key):
            differences.append(key)
    if _parts_shape(a) != _parts_shape(b):
        differences.append("parts (cells or replicates per part)")
    return differences


def main(first: str, second: str) -> int:
    a = json.loads(Path(first).read_text(encoding="utf-8"))
    b = json.loads(Path(second).read_text(encoding="utf-8"))
    differences = compare(a, b)
    fields = sorted(k for k in set(a) | set(b) if k not in CIRCUMSTANCE)
    if differences:
        print("computed fields that differ:", ", ".join(differences))
        return 1
    print(f"equal in every computed field ({', '.join(fields)}; parts' cells and replicates)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
