"""Check a served copy of the site against git, from outside the page (truth session 8, F-72).

``python -m scripts.web.verify_served URL`` (run in a clone of this repository)

A page can check the files it loads, but not itself: a host that rewrites the page can rewrite its
checks too. This command does what the page cannot. It downloads the served ``manifest.json``,
requires its commit to exist in this clone, rebuilds the manifest that commit implies
(:func:`scripts.web.assemble.build_manifest`) and requires the served one to equal it in every field
that commit determines. Then it downloads every file the site serves (the page's own HTML and
JavaScript, every repository file, every third-party file) and requires each to be byte for byte
what git (or the vendor lock) says it is. Any difference is printed and the exit status is 1.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from typing import Any, Final
from urllib.parse import urljoin

from scripts.web import assemble
from scripts.web.vendor import read_lock

USER_AGENT: Final[str] = "synapse-verify/1"
#: Manifest fields a commit determines (``vendor``, ``static`` and ``plant`` are checked otherwise).
DETERMINED: Final[tuple[str, ...]] = (
    "format",
    "commit",
    "commit_object",
    "trees",
    "files",
    "groups",
    "anchors",
)


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310 (an https site)
        return bytes(response.read())


def verify(base: str) -> list[str]:
    """Every difference between the site served at ``base`` and git; empty when it is exact."""
    base = base if base.endswith("/") else base + "/"
    problems: list[str] = []
    served: dict[str, Any] = json.loads(fetch(urljoin(base, "manifest.json")))
    commit = str(served.get("commit", ""))
    try:
        assemble._git("cat-file", "-e", f"{commit}^{{commit}}")
    except assemble.AssembleError:
        return [
            f"the served commit {commit} is not in this clone: fetch it, or the site is not ours"
        ]
    groups = assemble.page_groups(commit)
    loaded = sorted({p for paths in groups.values() for p in paths})
    expected = assemble.build_manifest(commit, commit, assemble.read_blobs(commit, loaded), groups)
    for field in DETERMINED:
        if served.get(field) != expected.get(field):
            problems.append(f"manifest field {field!r} is not what commit {commit} implies")
    if served.get("plant") is not None:
        problems.append(f"the served site is a test build with the plant {served['plant']!r}")
    for path, entry in sorted(expected["files"].items()):
        data = fetch(urljoin(base, f"repo/{path}"))
        if assemble.blob_id(data) != entry["blob"]:
            problems.append(f"repo/{path} is not the file at {commit}")
    static_paths = [
        p
        for p in assemble.ls_files(commit, "web")
        if not any(p.startswith(n) for n in assemble.NOT_SERVED)
    ]
    sources = {p.removeprefix("web/"): p for p in static_paths}
    sources["tokens.css"] = "design-system/color/dist/tokens.css"
    blobs = assemble.read_blobs(commit, sources.values())
    for served_path, source in sorted(sources.items()):
        data = fetch(urljoin(base, served_path))
        if data != blobs[source]:
            problems.append(f"{served_path} is not {source} at {commit}")
    for source in read_lock()["sources"]:
        for served_path, spec in sorted(source["files"].items()):
            data = fetch(urljoin(base, served_path))
            if hashlib.sha256(data).hexdigest() != spec["sha256"]:
                problems.append(f"{served_path} is not the pinned {source['name']} file")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.web.verify_served")
    parser.add_argument("url", help="the site's root, e.g. https://example.pages.dev/")
    args = parser.parse_args(argv)
    problems = verify(args.url)
    summary = {"url": args.url, "exact": not problems, "problems": problems}
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
