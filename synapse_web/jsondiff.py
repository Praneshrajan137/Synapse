"""Where two JSON values first differ (truth session 8).

The contest page compares each revealed day with its native reference, and the proof page compares
the results it recomputes with the committed ones. Both name the first difference the same way: a
``/``-separated path, with the value on each side. Each value is compared with its type, so ``1``
and ``1.0`` differ, as they do in the JSON that carries them.
"""

from __future__ import annotations

from typing import Any

__all__ = ["first_difference"]


def first_difference(mine: Any, theirs: Any, path: str = "") -> str | None:
    """Where two JSON values first differ (a ``/``-separated path, with both values); ``None`` when
    they are equal. Keys are visited in sorted order, list items in order."""
    if isinstance(mine, dict) and isinstance(theirs, dict):
        for key in sorted(set(mine) | set(theirs)):
            if key not in mine or key not in theirs:
                return f"{path}/{key}: present on one side only"
            found = first_difference(mine[key], theirs[key], f"{path}/{key}")
            if found is not None:
                return found
        return None
    if isinstance(mine, list) and isinstance(theirs, list):
        if len(mine) != len(theirs):
            return f"{path}: {len(mine)} items here, {len(theirs)} in the reference"
        for index, (a, b) in enumerate(zip(mine, theirs, strict=True)):
            found = first_difference(a, b, f"{path}/{index}")
            if found is not None:
                return found
        return None
    if type(mine) is not type(theirs) or mine != theirs:
        return f"{path}: {mine!r} here, {theirs!r} in the reference"
    return None
