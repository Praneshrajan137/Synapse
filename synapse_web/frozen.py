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
bindings, states, sums file and file digests, with two differences:

- a ``frozenset`` is compared by value;
- a class's ``__slotnames__`` added after import is accepted when it is a list of exactly the
  names ``copyreg`` computes for that class, each a plain ``str``, and refused otherwise. Python
  writes that cache itself: ``copyreg._slotnames`` stores it on a class the first time one of its
  objects is copied or pickled, an empty list when the class has no slots (measured on CPython
  3.11.15). Play's advice copies the incumbent, so a check run after it in the same interpreter
  refused a clean kernel (truth session 8, F-88). In the browser each page has a worker of its
  own, and Play's runs the check only at boot, before anything is copied, so none refused there.

Every message is ``integrity``'s. On CPython 3.11, where no frozen binding is a set, its verdict
equals ``integrity.assert_frozen``'s whenever no object of a frozen class has been copied or
pickled (``tests/web/test_frozen.py``).

Import ``synapse_kernel.release.integrity`` before any challenger code, as its own docstring asks:
the snapshot is taken when it is first imported.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from synapse_kernel.release import integrity

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

__all__ = ["SLOT_NAMES_CACHE", "assert_frozen", "cached_by_copyreg", "same", "slot_names"]

#: The one name Python adds to a class after it is defined: ``copyreg._slotnames`` caches a class's
#: slot names there when one of its objects is first copied or pickled (F-88).
SLOT_NAMES_CACHE: Final = "__slotnames__"


def same(kept: object, now: object) -> bool:
    """``integrity._same``, except that two frozensets are the same when they are equal."""
    if isinstance(kept, frozenset) and isinstance(now, frozenset):
        return kept == now
    if isinstance(kept, tuple) and isinstance(now, tuple):
        return len(kept) == len(now) and all(same(a, b) for a, b in zip(kept, now, strict=True))
    return integrity._same(kept, now)


def slot_names(cls: type) -> list[str]:
    """The names ``copyreg._slotnames`` computes for ``cls``, without reading or writing its cache.

    Its walk of the method resolution order, step for step: every ``__slots__`` entry except
    ``__dict__`` and ``__weakref__``, with a private name mangled as Python mangles it.
    """
    names: list[str] = []
    if not hasattr(cls, "__slots__"):
        return names
    for owner in cls.__mro__:
        if "__slots__" not in owner.__dict__:
            continue
        slots = owner.__dict__["__slots__"]
        for name in (slots,) if isinstance(slots, str) else slots:
            if name in ("__dict__", "__weakref__"):
                continue
            if name.startswith("__") and not name.endswith("__"):
                stripped = owner.__name__.lstrip("_")
                names.append(f"_{stripped}{name}" if stripped else name)
            else:
                names.append(name)
    return names


def cached_by_copyreg(key: str, now: Mapping[str, object]) -> bool:
    """Whether the binding ``key``, added after import, is ``copyreg``'s cache at its own value.

    It must name a class's ``__slotnames__``, and hold a list of plain ``str`` equal to
    :func:`slot_names` of that class. Any other value is refused: a tuple of the same names, or a
    ``str`` subclass that compares equal to a name while holding other text.
    """
    owner, _, name = key.rpartition(".")
    cls, value = now.get(owner), now[key]
    return (
        name == SLOT_NAMES_CACHE
        and isinstance(cls, type)
        and type(value) is list
        and all(type(item) is str for item in value)
        and value == slot_names(cls)
    )


def assert_frozen(sums: Path = integrity.SUMS, root: Path = integrity.ROOT) -> int:
    """Refuse unless every frozen file and binding is freeze W's; return the files checked.

    The body of ``integrity.assert_frozen``, with :func:`same` in place of ``integrity._same``, and
    with ``copyreg``'s slot-name cache accepted at its own value (:func:`cached_by_copyreg`).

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
    new = set(now) - set(integrity._ORIGINAL)
    added = sorted(key for key in new if not cached_by_copyreg(key, now))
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
