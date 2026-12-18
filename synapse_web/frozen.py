"""Freeze W's run-time check, for every Python (truth session 8, finding F-73).

``synapse_kernel.release.integrity.assert_frozen`` compares each binding of the frozen release
modules with the state it had when ``integrity`` was imported. It snapshots a set as a
``frozenset``, but its ``_same`` compares only identical objects, tuples, arrays and immutable
scalars, so two equal frozensets compare as different. Python 3.12 gave every ``typing.Protocol``
class a set-valued ``__protocol_attrs__`` (``typing._ProtocolMeta.__init__``), and
``synapse_kernel.release.engine.ReleasePolicy`` is a Protocol. So the frozen check refuses a clean
kernel on every CPython from 3.12, right after import, with nothing run (measured on CPython
3.12.10 and 3.14.0, and in Pyodide's 3.14.2; it passes on 3.11.15). Truth session 6 recorded a
different cause (F-49, a lazy fill); session 8 refuted it.

``integrity.py`` is frozen, and the confirmatory run used CPython 3.11, where the check works. So
this module repairs nothing in it. It runs the same check beside it: ``integrity``'s own snapshot,
bindings, states, sums file and file digests, with one difference only, that a ``frozenset`` is
compared by value. Every message is ``integrity``'s. On CPython 3.11, where no frozen binding is a
set, its verdict equals ``integrity.assert_frozen``'s (``tests/web/test_frozen.py``).

Import ``synapse_kernel.release.integrity`` before any challenger code, as its own docstring asks:
the snapshot is taken when it is first imported.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from synapse_kernel.release import integrity

if TYPE_CHECKING:
    from pathlib import Path

__all__ = ["assert_frozen", "same"]


def same(kept: object, now: object) -> bool:
    """``integrity._same``, except that two frozensets are the same when they are equal."""
    if isinstance(kept, frozenset) and isinstance(now, frozenset):
        return kept == now
    if isinstance(kept, tuple) and isinstance(now, tuple):
        return len(kept) == len(now) and all(same(a, b) for a, b in zip(kept, now, strict=True))
    return integrity._same(kept, now)


def assert_frozen(sums: Path = integrity.SUMS, root: Path = integrity.ROOT) -> int:
    """Refuse unless every frozen file and binding is freeze W's; return the files checked.

    The body of ``integrity.assert_frozen`` with :func:`same` in place of ``integrity._same``.

    Raises:
        synapse_kernel.release.integrity.FrozenKernelError: A listed file is missing or differs, or
            a binding was replaced, removed, changed in place or added after ``integrity`` was
            imported.
    """
    now = integrity.frozen_bindings()
    for key, original in integrity._ORIGINAL.items():
        if key not in now:
            raise integrity.FrozenKernelError(f"{key} was removed in memory after import")
        if now[key] is not original:
            raise integrity.FrozenKernelError(f"{key} was replaced in memory after import")
        kept = integrity._STATES.get(key)
        if kept is not None and not same(kept, integrity._state(now[key])):
            raise integrity.FrozenKernelError(f"{key} was changed in place in memory after import")
    added = sorted(set(now) - set(integrity._ORIGINAL))
    if added:
        raise integrity.FrozenKernelError(f"{added[0]} was added in memory after import")
    listed = integrity.read_sums(sums)
    for name, digest in sorted(listed.items()):
        path = root / name
        if not path.is_file():
            raise integrity.FrozenKernelError(f"frozen file {name} is missing")
        actual = integrity.canonical_sha256(path)
        if actual != digest:
            message = f"frozen file {name}: sha256 {actual} is not freeze W's {digest}"
            raise integrity.FrozenKernelError(message)
    return len(listed)
