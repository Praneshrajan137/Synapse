"""What runs before the engine's check (truth session 8, F-98).

A module's static imports are loaded before any of its own code runs, so a page's static imports
come before its engine has checked anything. No page may therefore statically import a
third-party or repository module: the contest and proof pages import those by ``import()``, once
the engine's worker has fetched each with the SRI hash the lock pins, which every engine enforces
on a fetch. A static import of a changed module was refused in all three engines by the page's
import map, which stopped the page's whole script with no refusal by name (measured 2026-12-19;
CodeRabbit on #167). And WebKit does not enforce the map on ``import()`` (F-76), so without the
worker's check first, a changed module would run there.

A worker has no import map, so the modules the worker itself imports run unchecked in every
engine. They are the engine's own code, as the worker is: each is pinned in the lock and checked
from outside by ``scripts.web.verify_served``. The worker's opening comment names each of them,
and this test holds that list to the imports.
"""

from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "web"
WORKER = "engine/worker.mjs"
#: The third-party modules the worker imports itself, so runs unchecked (served paths).
WORKER_UNCHECKED = frozenset(
    {
        "vendor/noble-hashes/legacy.js",
        "vendor/noble-hashes/sha2.js",
        "vendor/pyodide/pyodide.mjs",
    }
)
#: ``import ... from '...'``, ``import '...'`` and ``export ... from '...'``, starting a line.
STATIC = re.compile(
    r"^[ \t]*(?:import|export)\b(?:[^;'\"]*?\bfrom\b)?\s*['\"]([^'\"]+)['\"]",
    re.MULTILINE,
)
#: ``import('...')`` with a literal path.
DYNAMIC = re.compile(r"\bimport\(\s*['\"]([^'\"]+)['\"]\s*\)")
#: A page's module scripts.
SCRIPT = re.compile(r"<script\b[^>]*\btype=\"module\"[^>]*\bsrc=\"([^\"]+)\"")
#: Where a served path that is not the site's own comes from.
FOREIGN = ("vendor/", "repo/")


def site_reader(served: str) -> str:
    """The text of one of the site's own files, by its served path."""
    return (SITE / served).read_text(encoding="utf-8")


def resolve(importer: str, specifier: str) -> str:
    """The served path a relative specifier names, from the served path of its importer."""
    if not specifier.startswith((".", "/")):
        msg = f"{importer} imports {specifier!r}, a bare name that no import map resolves here"
        raise ValueError(msg)
    base = "" if specifier.startswith("/") else posixpath.dirname(importer)
    target = posixpath.normpath(posixpath.join(base, specifier.lstrip("/")))
    if target == ".." or target.startswith("../"):
        msg = f"{importer} imports {specifier!r}, which leaves the site"
        raise ValueError(msg)
    return target


def static_closure(
    entry: str, read: Callable[[str], str] = site_reader
) -> tuple[set[str], set[str]]:
    """The site's own modules an entry loads by static import, and the foreign ones it reaches."""
    own: set[str] = set()
    foreign: set[str] = set()
    todo = [entry]
    while todo:
        served = todo.pop()
        if served in own:
            continue
        own.add(served)
        for specifier in STATIC.findall(read(served)):
            target = resolve(served, specifier)
            if target.startswith(FOREIGN):
                foreign.add(target)
            else:
                todo.append(target)
    return own, foreign


def dynamic_imports(modules: Iterable[str], read: Callable[[str], str] = site_reader) -> set[str]:
    """The served paths that the given modules import by ``import()`` with a literal path."""
    return {resolve(served, spec) for served in modules for spec in DYNAMIC.findall(read(served))}


def page_entries() -> list[str]:
    """Every module script of every page, as served paths."""
    entries = []
    for html in sorted(SITE.glob("*/index.html")):
        page = html.parent.name
        for src in SCRIPT.findall(html.read_text(encoding="utf-8")):
            entries.append(resolve(f"{page}/index.html", src))
    for src in SCRIPT.findall((SITE / "index.html").read_text(encoding="utf-8")):
        entries.append(resolve("index.html", src))
    return entries


def opening_comment(text: str) -> str:
    """The comment lines at the top of a module."""
    lines = []
    for line in text.splitlines():
        if not line.startswith("//"):
            break
        lines.append(line)
    return "\n".join(lines)


def test_every_page_is_seen() -> None:
    """The pages the next test walks are the site's pages: a new page cannot skip it."""
    pages = {entry.split("/")[0] for entry in page_entries()}
    assert pages >= {"parity", "budget", "play", "contest"}, pages


def test_no_page_statically_imports_a_third_party_or_repository_module() -> None:
    for entry in page_entries():
        _own, foreign = static_closure(entry)
        assert not foreign, (
            f"{entry} loads {sorted(foreign)} by static import, which runs before the engine's "
            "check: import it after boot instead (F-98)"
        )


def test_the_worker_names_every_module_it_runs_unchecked() -> None:
    own, foreign = static_closure(WORKER)
    dynamic = {path for path in dynamic_imports(own) if path.startswith(FOREIGN)}
    assert foreign | dynamic == WORKER_UNCHECKED
    comment = opening_comment(site_reader(WORKER))
    for path in sorted(WORKER_UNCHECKED):
        assert path in comment, f"the worker's opening comment does not name {path}"


def test_a_page_importing_a_third_party_module_statically_is_caught() -> None:
    """The negative control: the contest page as it was before its repair."""
    planted = {
        "contest/contest.mjs": (
            "import { startEngine } from '../engine/client.mjs';\n"
            "import { sha256 } from '../vendor/noble-hashes/sha2.js';\n"
            "const later = await import('../vendor/noble-hashes/hmac.js');\n"
        ),
        "engine/client.mjs": "export function startEngine() {}\n",
    }
    own, foreign = static_closure("contest/contest.mjs", planted.__getitem__)
    assert own == {"contest/contest.mjs", "engine/client.mjs"}
    assert foreign == {"vendor/noble-hashes/sha2.js"}


def test_a_multi_line_import_and_a_re_export_are_read() -> None:
    planted = {
        "page/a.mjs": (
            "import {\n  x,\n  y,\n} from './b.mjs';\nexport { z } from '../vendor/z.js';\n"
        ),
        "page/b.mjs": 'export * from "../repo/scripts/beacon/confirm_core.mjs";\n',
    }
    own, foreign = static_closure("page/a.mjs", planted.__getitem__)
    assert own == {"page/a.mjs", "page/b.mjs"}
    assert foreign == {"vendor/z.js", "repo/scripts/beacon/confirm_core.mjs"}


def test_a_worker_import_left_unnamed_is_caught() -> None:
    planted = {
        WORKER: (
            "// The engine. It imports vendor/pyodide/pyodide.mjs unchecked.\n"
            "import { verify } from './provenance.mjs';\n"
            "const { loadPyodide } = await import('../vendor/pyodide/pyodide.mjs');\n"
        ),
        "engine/provenance.mjs": "import { sha256 } from '../vendor/noble-hashes/sha2.js';\n",
    }
    own, foreign = static_closure(WORKER, planted.__getitem__)
    dynamic = {p for p in dynamic_imports(own, planted.__getitem__) if p.startswith(FOREIGN)}
    assert foreign | dynamic == {"vendor/noble-hashes/sha2.js", "vendor/pyodide/pyodide.mjs"}
    assert "vendor/noble-hashes/sha2.js" not in opening_comment(planted[WORKER])


def test_a_path_that_leaves_the_site_is_refused() -> None:
    with pytest.raises(ValueError, match="leaves the site"):
        resolve("a.mjs", "../vendor/z.js")
    with pytest.raises(ValueError, match="bare name"):
        resolve("page/a.mjs", "@noble/hashes/sha2.js")
