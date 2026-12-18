"""Repack a zip with an archive comment: the ``vendor`` plant's wheel (truth session 8, F-77).

``python -I scripts/web/repack.py IN OUT`` writes ``IN``'s files to ``OUT`` as a valid zip with
other bytes, so a check that refuses it must be one that compares bytes, such as an SRI hash. It
reads a downloaded archive, so it runs isolated (``-I``) and imports nothing but the standard
library.
"""

from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

COMMENT = b"planted by truth session 8: the same files, other bytes"


def repack_with_comment(data: bytes) -> bytes:
    """A zip's files repacked with an archive comment: still a valid zip, with other bytes."""
    buffer = io.BytesIO(data)
    with zipfile.ZipFile(buffer, "a") as archive:
        archive.comment = COMMENT
    return buffer.getvalue()


def main(argv: list[str]) -> int:
    source, target = (Path(arg) for arg in argv)
    target.write_bytes(repack_with_comment(source.read_bytes()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
