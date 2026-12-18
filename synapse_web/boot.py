"""The checks the browser runs before it computes anything, and again after (truth session 8).

Before: freeze W's run-time check (:mod:`synapse_web.frozen`, which runs ``integrity``'s own check
on any Python, F-73), and the world and the incumbent's tables in memory against the frozen files.
After: the same run-time check again, so a computation that changed the frozen kernel in memory is
refused, as the confirmatory runner refuses one (``scripts/confirm/run.py``, ``_replicate``).

The page has already checked every file it loaded against the build's manifest, by git blob id
and SHA-256 (``web/engine/provenance.mjs``); this is the in-memory half.
"""

from __future__ import annotations

import platform
from typing import Any

__all__ = ["prepare", "recheck"]


def prepare() -> dict[str, Any]:
    """Run the checks before computing; return what the page shows about the environment.

    Raises:
        synapse_kernel.release.integrity.FrozenKernelError: The kernel is not freeze W's.
    """
    # integrity comes before any challenger code (and nothing here imports one first): it takes its
    # snapshot of the frozen bindings when it is first imported. numpy is not challenger code.
    import numpy as np

    from synapse_kernel.release import integrity
    from synapse_kernel.release.incumbent import load_incumbent_tables
    from synapse_kernel.release.world import load_release_world
    from synapse_web import frozen

    files = frozen.assert_frozen()
    integrity.assert_world_frozen(load_release_world())
    integrity.assert_tables_frozen(load_incumbent_tables())
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "numpy": np.__version__,
        "platform": platform.platform(),
        "frozen_files_checked": files,
        "runtime_check": "synapse_web.frozen (integrity's own check; sets compared by value, F-73)",
    }


def recheck() -> int:
    """The run-time check again, after computing; return the files checked.

    Raises:
        synapse_kernel.release.integrity.FrozenKernelError: Something changed the kernel in memory.
    """
    from synapse_web import frozen

    return frozen.assert_frozen()
