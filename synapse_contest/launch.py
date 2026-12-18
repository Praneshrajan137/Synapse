"""Start the contest's command isolated (truth session 8, S8-D-06).

    python -I synapse_contest/launch.py --round FILE --commit HEX --upto K --out FILE

**Why.** The command reads a drand round's JSON, a file downloaded from a relay, and every script
here that reads a downloaded file runs with ``-I``. Python then puts neither the working directory
nor this file's folder on ``sys.path``, and it ignores every ``PYTHON*`` variable, so no file
beside the download and no variable of the shell can supply code to the run.

**What it does.** It refuses to start without ``-I``, puts the root of the repository it sits in
first on ``sys.path``, and runs :func:`synapse_contest.run.main` with its own arguments. A
module run as ``python -m synapse_contest.run`` refuses and names this command.

**What it does not do.** It is a smaller form of ``scripts/confirm/launch.py``, which also serves
only files that a freeze lists. The contest's code is frozen only by its commit, published at
least 72 hours before launch (CONTEST-PROTOCOL.md section 2), and the seed holds that commit's hash
(section 3), so a run of other code gives another seed and other digests.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence

ROOT: Final[Path] = Path(__file__).resolve().parents[1]


def main(argv: Sequence[str]) -> int:
    """Run the contest's command from this repository, isolated.

    Raises:
        SystemExit: The interpreter was not started with ``-I``.
    """
    if not sys.flags.isolated:
        raise SystemExit(
            "refused: start the contest isolated: python -I synapse_contest/launch.py "
            "--round FILE --commit HEX --upto K --out FILE"
        )
    sys.path.insert(0, str(ROOT))
    from synapse_contest import run

    return run.main(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
