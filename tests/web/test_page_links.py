"""Every link in the committed pages to a page of the site names its folder, never its
`index.html`: the outside check reads each page at its folder's address, where visitors load it
(truth session 8, F-134). Read from git's blobs, which the site is built from (E-TP-38)."""

from __future__ import annotations

import re
from posixpath import normpath

import pytest

from scripts.web import assemble

#: Every attribute that names an address: a double-quoted value, the only form the pages use.
ATTRIBUTE = re.compile(r"""\b(?:href|src|action)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", re.I)


def pages(rev: str = "HEAD") -> dict[str, str]:
    """Each committed page, by its path under web/, as git stores it."""
    names = assemble.ls_files(rev, "web")
    paths = [n for n in names if n.endswith(".html") and not n.startswith("web/tests/")]
    blobs = assemble.read_blobs(rev, paths)
    return {p.removeprefix("web/"): blobs[p].decode("utf-8") for p in paths}


def link_problems(site: dict[str, str]) -> list[str]:
    """Every link that names a page by its file, or that this reading cannot read."""
    folders = {path.removesuffix("index.html") for path in site if path.endswith("index.html")}
    problems = []
    for path, text in sorted(site.items()):
        here = path.rpartition("/")[0]
        for match in ATTRIBUTE.finditer(text):
            double, single, bare = match.groups()
            if double is None:
                problems.append(f"{path}: an address not in double quotes: {match.group(0)!r}")
                continue
            if re.match(r"[a-z][a-z0-9+.-]*:|//", double, re.I):
                continue  # another origin's address, which the content security policy governs
            target = normpath(f"{here}/{double.split('#')[0].split('?')[0]}".lstrip("/"))
            if target.endswith("index.html") and target.removesuffix("index.html") in folders:
                problems.append(f"{path}: links a page by its file, {double!r}")
            elif target.endswith(".html"):
                problems.append(f"{path}: links {double!r}, which no folder serves")
    return problems


def test_every_page_link_names_a_folder() -> None:
    site = pages()
    assert {"index.html", "parity/index.html", "play/index.html", "proof/index.html"} <= set(site)
    assert link_problems(site) == []


@pytest.mark.parametrize(
    ("page", "problem"),
    [
        (
            '<a href="../parity/index.html">x</a>',
            "links a page by its file, '../parity/index.html'",
        ),
        ('<a href="../index.html">x</a>', "links a page by its file, '../index.html'"),
        ("<a href='./parity/'>x</a>", "an address not in double quotes"),
        ('<a href="./note.html">x</a>', "links './note.html', which no folder serves"),
    ],
)
def test_a_link_to_a_page_s_file_is_refused(page: str, problem: str) -> None:
    site = pages()
    site["play/index.html"] = site["play/index.html"].replace("</body>", page + "</body>")
    found = link_problems(site)
    assert len(found) == 1 and problem in found[0], found
