"""Start :mod:`scripts.confirm.run` so that it imports nothing from the repository but frozen code.

    python -I scripts/confirm/launch.py <the runner's arguments>

**Why.** A process started at the repository's root imports from the root. Truth session 6's
reviews of freeze C found four routes by which unfrozen code reached the run without changing a
frozen byte:

- a root-level `scripts.py`;
- a checked-hash `.pyc`;
- a root-level `org/` folder, which `copy` and `pickle` try to import (`org.python.core`);
- a root-level `.dist-info`, whose entry point pydantic loads during the beacon self-test.

No list of refused names bounds that set. So this launcher removes the opening instead.

**What it does.**

- **The root is never searched.** Run with `-I`, Python puts neither the working directory nor
  this file's folder on `sys.path`, and it ignores every `PYTHON*` variable. :func:`isolate`
  refuses to start otherwise.
- **Only frozen modules, compiled from checked source.** A finder placed first on `sys.meta_path`
  serves the run's three packages (`scripts`, `synapse_kernel`, `synapse_beacon`) and every
  module under them. It serves only files that freeze C, freeze W or deviation 1 lists. Each file
  is read once, its digest is checked against those sums, and it is compiled from those very
  bytes. No bytecode cache is read or written for it, so no `__pycache__` in the checkout can stand
  in for a source. A name under the three packages that no freeze lists cannot be imported at all.
- **No plugins.** `PYDANTIC_DISABLE_PLUGINS` is set, so pydantic loads no entry point, not even
  from the environment.

**Spawned processes start the same way.** multiprocessing's `spawn` re-runs this file by path, as
`__mp_main__`, and passes `-I` on, so every worker and challenger process isolates itself before it
imports anything of the run's.

**What it does not cover.**

- **The Python environment itself:** the interpreter, site-packages and `.pth` files, a virtual
  environment inside the checkout included.
- **Which script started the process.** The runner refuses an attempt whose process does not import
  as this launcher arranges (:func:`scripts.confirm.run.launched_frozen`): isolated, with the root
  off the import path and the runner served by the frozen loader. That refuses a run started at the
  root, or by an edited launcher. It cannot refuse another entry script that arranges the same and
  then runs its own code, because nothing inside a process can tell which script started it
  (freeze C's fourth review). So the entry point is fixed where it is decided: freeze C states the
  exact command, and each job's command is checked in the run's public log.
- **A workflow that changes the checkout** after freeze C's checker has run.
"""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from collections.abc import Sequence
    from types import CodeType, ModuleType

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
SEALED: Final[Path] = ROOT / "docs" / "truth" / "sealed"
#: The run's own top-level packages: the only names served from the repository.
PACKAGES: Final[tuple[str, ...]] = ("scripts", "synapse_kernel", "synapse_beacon")
#: The sums whose files the run may import: freeze C's, freeze W's and deviation 1's.
SUMS: Final[tuple[str, ...]] = ("SHA256SUMS-C", "SHA256SUMS-W", "SHA256SUMS-D1")
#: With this set, pydantic (which py_ecc's ``eth_utils`` loads) loads no plugin.
NO_PLUGINS: Final[tuple[str, str]] = ("PYDANTIC_DISABLE_PLUGINS", "__all__")


def frozen_digests(sealed: Path = SEALED) -> dict[str, str]:
    """Every file the three sums list, by its path from the root, with its sha256 (CRLF read as
    LF, as the sums record it)."""
    digests: dict[str, str] = {}
    for name in SUMS:
        for line in (sealed / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                digest, rel = line.split(maxsplit=1)
                digests[rel.lstrip("*").strip()] = digest
    return digests


def imports_digest(digests: dict[str, str]) -> str:
    """The sha256 of every module the launcher may serve: each ``.py`` file under the three
    packages in the sums, as its path, a space and its digest, one per line, in path order. It is
    a digest of the sums' modules, not a log of what was imported. Two runs with equal values could
    import, from the repository, only the same modules' bytes. It says nothing of the entry script,
    which runs from disk, or of the environment."""
    lines = sorted(
        f"{rel} {digest}"
        for rel, digest in digests.items()
        if rel.endswith(".py") and rel.partition("/")[0] in PACKAGES
    )
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


class FrozenSourceLoader(importlib.machinery.SourceFileLoader):
    """A frozen source, read once, checked against its digest and compiled from those bytes. No
    bytecode cache is read or written."""

    def __init__(self, fullname: str, path: str, digest: str) -> None:
        super().__init__(fullname, path)
        self.digest = digest

    def get_code(self, fullname: str) -> CodeType:
        path = self.get_filename(fullname)
        data = self.get_data(path)
        if hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != self.digest:
            raise ImportError(f"{path} is not the file a freeze lists", name=fullname, path=path)
        return compile(data, path, "exec", dont_inherit=True)


class FrozenFinder(importlib.abc.MetaPathFinder):
    """Serves the run's three packages, and every module under them, from frozen files only. It
    places each module by its name, never by a search path, so no other file can come first."""

    def __init__(self, root: Path, digests: dict[str, str]) -> None:
        self.root = root
        self.digests = digests

    def imports_digest(self) -> str:
        """:func:`imports_digest` of the files this finder serves."""
        return imports_digest(self.digests)

    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None,
        target: ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        if fullname.partition(".")[0] not in PACKAGES:
            return None
        rel = fullname.replace(".", "/")
        for candidate, package in ((f"{rel}/__init__.py", True), (f"{rel}.py", False)):
            if candidate in self.digests:
                location = self.root / candidate
                return importlib.util.spec_from_file_location(
                    fullname,
                    location,
                    loader=FrozenSourceLoader(fullname, str(location), self.digests[candidate]),
                    submodule_search_locations=[str(location.parent)] if package else None,
                )
        if fullname == "scripts":  # a namespace package: no __init__, exactly one folder
            spec = importlib.machinery.ModuleSpec(fullname, None, is_package=True)
            spec.submodule_search_locations = [str(self.root / "scripts")]
            return spec
        raise ModuleNotFoundError(f"{fullname} is not a module a freeze lists", name=fullname)


def isolate() -> FrozenFinder:
    """Make this process import as an attempt must, and return its finder. Spawned processes run
    it again when they re-run this file, and a second call changes nothing."""
    if not sys.flags.isolated:
        raise SystemExit("start the run isolated: python -I scripts/confirm/launch.py ...")
    if any(entry in ("", ".") or Path(entry).resolve() == ROOT for entry in sys.path):
        raise SystemExit("the repository's root is on the import path")
    os.environ[NO_PLUGINS[0]] = NO_PLUGINS[1]
    for finder in sys.meta_path:
        if isinstance(finder, FrozenFinder):
            return finder
    finder = FrozenFinder(ROOT, frozen_digests())
    sys.meta_path.insert(0, finder)
    return finder


if __name__ in ("__main__", "__mp_main__"):
    isolate()

if __name__ == "__main__":
    from scripts.confirm import run

    run.main()
