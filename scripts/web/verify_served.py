"""Check a served copy of the site against git, from outside the page (truth session 8, F-72).

``python -m scripts.web.verify_served URL`` (run in a clone of this repository)

A page can check the files it loads, but not itself: a host that rewrites the page can rewrite its
checks too. This command does what the page cannot. It downloads the served ``manifest.json``,
requires its commit to exist in this clone, rebuilds the manifest that commit implies
(:func:`scripts.web.assemble.build_manifest`) and requires the served one to equal it in every field
that commit determines, its ``vendor`` mapping to be the one the commit's own lock implies (the
worker fetches by that mapping), its ``static`` mapping to be the commit's files, and no other
field to be present. Then it downloads every file the site serves (the page's own HTML and
JavaScript, every repository file, every third-party file) and requires each to be byte for byte
what git (or the commit's vendor lock) says it is. It reads each at the address a visitor loads
it: a page at its folder (``parity/``, as every link in the pages names it; Cloudflare Pages
redirects ``parity/index.html`` there), any other file at its path. It follows no redirect: a
redirect, or any other error status, is named with its address (F-134). A host can still answer
another spelling of an address (the page's file, a query, another case) with other bytes: no
check reads every spelling, so the pages link only to the addresses read here
(``tests/web/test_page_links.py``). ``_headers`` is not fetched (Cloudflare Pages reads it as
configuration and does not serve it): instead every page and the worker script must be answered
with exactly the headers that file gives them, the content security policy among them. Any
difference is printed and the exit status is 1.

What a commit's site holds is decided by that commit's own rules (its page groups, its manifest,
what it serves), and those rules change between commits, while a deployed site lags or leads the
clone that checks it. So the command judges a site with the verifier of the commit the site names,
never with this clone's own (F-120). :func:`check` reads the served manifest once, exports that
commit's ``scripts/web`` from git, and runs its :func:`verify` on the manifest it read, in a fresh
isolated interpreter with git run in this clone. The commit chooses which code runs, so it must be
named in full, be a commit (not a tag that names one), and be in the history checked out here
(HEAD's), which whoever runs the check already runs: GitHub serves a fork's commit to anyone who
fetches it by name. A commit with no verifier, or with one that reads the manifest itself, is
refused by name. The command prints the commit it judged: an old commit's site is exact for that
old commit, so compare it with the commit you expect (main, on GitHub or Software Heritage).

It proves what the host served to this command when it ran, and nothing about what the host
serves anyone else. A host can tell this command apart, by its User-Agent (``synapse-verify/1``),
its address or its timing, and show it the genuine site while it shows visitors another (a
split view, in Certificate Transparency's term). Only a copy served from your own clone is
beyond the host's reach (truth session 8's close, census C8-c).

``--expect-refusal TEXT`` is for the planted test sites: the command then succeeds only when
the commit's own verifier judged the site and reported a difference that starts with TEXT. An
exit status cannot show a plant refused: the test-build label every plant carries gives 1, and
so does a verifier that never finished (truth session 8, F-130; reported by CodeRabbit on
#170).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final
from urllib.parse import urljoin

from scripts.web import assemble, serve
from scripts.web.vendor import parse_lock

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

USER_AGENT: Final[str] = "synapse-verify/1"
#: The problem every planted test build carries. It names the build, not what its plant
#: changed, so it never shows a plant refused (truth session 8, F-130).
PLANT_LABEL: Final[str] = "the served site is a test build with the plant "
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


#: A full git object name, the only form a served manifest's commit may take: git reads it as
#: nothing else, neither an option nor a name that each clone resolves its own way.
_OBJECT_NAME: Final[re.Pattern[str]] = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


class Difference(str):
    """A difference the commit's own verifier reported, once it had judged the site. A refusal
    this clone makes itself, when that verifier did not judge the site (no commit to run, none
    in this history, a verifier that cannot be handed the manifest this check read, or one that
    could not start, never finished or gave no list), is a plain string: only a Difference can
    show a plant refused (truth session 8, F-130, F-133)."""

    __slots__ = ()


#: Runs one commit's own :func:`verify`, from its exported ``scripts/web``, with git in the clone,
#: on the manifest :func:`check` read. Arguments: the export's root, the clone's root, the site's
#: root, the file holding that manifest, and a lock for tests (or ""). It prints whether that
#: verifier judged the site beside what it found: a verifier that cannot be handed the manifest
#: is never run, and this wrapper's refusal of it is not a difference (F-133).
_AT_COMMIT: Final[str] = """
import inspect, json, sys
from pathlib import Path
from urllib.parse import urljoin

rules, clone, base, manifest, lock = sys.argv[1:6]
sys.path.insert(0, rules)
from scripts.web import assemble, verify_served

assemble.ROOT = Path(clone)
if "get" not in inspect.signature(verify_served.verify).parameters:
    judged = False
    problems = [
        "this commit's verifier reads the served manifest itself, so it cannot be handed the one"
        " this check read: check a site built from a later commit"
    ]
else:
    judged = True
    read = Path(manifest).read_bytes()
    address = urljoin(base, "manifest.json")

    def get(url):
        return (read, {}) if url == address else verify_served.get(url)

    problems = verify_served.verify(base, get, json.loads(lock) if lock else None)
print(json.dumps({"judged": judged, "problems": problems}, sort_keys=True, separators=(",", ":")))
"""

#: The served file holding the headers rules; a host reads it and does not serve it.
HEADERS_FILE: Final[str] = "_headers"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Follows no redirect, so urllib raises the 3xx answer as an HTTPError: the check reads only
    what each address itself serves, and names any redirect (truth session 8, F-134)."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_OPENER: Final[urllib.request.OpenerDirector] = urllib.request.build_opener(_NoRedirect)


def get(url: str) -> tuple[bytes, dict[str, str]]:
    """A URL's bytes and its response headers, each name in lower case. A redirect is never
    followed: it raises, as any other error status does (F-134)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with _OPENER.open(request, timeout=60) as response:
        names = {name.lower() for name in response.headers}
        headers = {name: ", ".join(response.headers.get_all(name) or []) for name in names}
        return bytes(response.read()), headers


def unanswered(address: str, error: urllib.error.HTTPError) -> str:
    """What an address answered instead of its file: the status, and a redirect's target."""
    location = error.headers.get("Location") if error.headers is not None else None
    return f"{address} answered HTTP {error.code}" + (
        f", a redirect to {location}" if location else ""
    )


def visited(served_path: str) -> str:
    """The address a visitor loads a served file at: a page at its folder, as every link in the
    pages names it and as Cloudflare Pages serves it (`/d/index.html` redirects to `/d/`), and
    any other file at its path (F-134)."""
    if served_path == "index.html" or served_path.endswith("/index.html"):
        return served_path.removesuffix("index.html")
    return served_path


def _governed(served_path: str) -> bool:
    """Whether a response's headers decide what may run: a page, or the worker's script."""
    return served_path.endswith(".html") or served_path == "engine/worker.mjs"


def verify(
    base: str,
    get: Callable[[str], tuple[bytes, dict[str, str]]] = get,
    lock: Mapping[str, Any] | None = None,
) -> list[str]:
    """Every difference between the site served at ``base`` and git; empty when it is exact.

    ``get`` and ``lock`` are for tests; the lock is otherwise the served commit's own.
    """

    base = base if base.endswith("/") else base + "/"
    problems: list[str] = []

    def answer(address: str) -> tuple[bytes, dict[str, str]] | None:
        """What ``address`` serves; ``None``, with the problem named, when it serves no file."""
        try:
            return get(urljoin(base, address))
        except urllib.error.HTTPError as error:
            problems.append(unanswered(address, error))
            error.close()
            return None

    manifest = answer("manifest.json")
    if manifest is None:
        return problems
    served: dict[str, Any] = json.loads(manifest[0])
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
        problems.append(f"{PLANT_LABEL}{served['plant']!r}")
    unknown = sorted(set(served) - {*DETERMINED, "vendor", "static", "plant"})
    if unknown:
        problems.append(f"the served manifest holds fields no build writes: {unknown}")
    if lock is None:
        lock = parse_lock(assemble.read_blobs(commit, [assemble.LOCK_PATH])[assemble.LOCK_PATH])
    if served.get("vendor") != assemble.lock_vendor_mapping(lock):
        problems.append(f"manifest field 'vendor' is not what the lock at {commit} pins")
    for path, entry in sorted(expected["files"].items()):
        answered = answer(f"repo/{path}")
        if answered is not None and assemble.blob_id(answered[0]) != entry["blob"]:
            problems.append(f"repo/{path} is not the file at {commit}")
    static_paths = [
        p
        for p in assemble.ls_files(commit, "web")
        if not any(p.startswith(n) for n in assemble.NOT_SERVED)
    ]
    sources = {p.removeprefix("web/"): p for p in static_paths}
    sources["tokens.css"] = "design-system/color/dist/tokens.css"
    blobs = assemble.read_blobs(commit, sources.values())
    static = {
        served_path: {
            "blob": assemble.blob_id(blobs[source]),
            "sha256": hashlib.sha256(blobs[source]).hexdigest(),
            "source": source,
        }
        for served_path, source in sources.items()
    }
    if served.get("static") != static:
        problems.append(f"manifest field 'static' is not the files at {commit}")
    rules = serve.parse_headers(blobs[f"web/{HEADERS_FILE}"].decode("utf-8"))
    for served_path, source in sorted(sources.items()):
        if served_path == HEADERS_FILE:
            continue
        address = visited(served_path)
        shown = address or "./"
        answered = answer(address)
        if answered is None:
            continue
        data, headers = answered
        if data != blobs[source]:
            problems.append(f"{shown} is not {source} at {commit}")
        if _governed(served_path):
            for name, value in serve.headers_for(rules, "/" + address):
                if headers.get(name.lower()) != value:
                    problems.append(f"{shown} is not served with the {name} _headers gives")
    for source in lock["sources"]:
        for served_path, spec in sorted(source["files"].items()):
            answered = answer(served_path)
            if answered is not None and hashlib.sha256(answered[0]).hexdigest() != spec["sha256"]:
                problems.append(f"{served_path} is not the pinned {source['name']} file")
    return problems


def check(base: str, lock: Mapping[str, Any] | None = None) -> tuple[str, list[str]]:
    """The commit the site served at ``base`` names, and every difference between the site and
    that commit, found by that commit's own :func:`verify` (F-120).

    ``lock`` is for tests, as in :func:`verify`.
    """
    base = base if base.endswith("/") else base + "/"
    try:
        read = get(urljoin(base, "manifest.json"))[0]
    except urllib.error.HTTPError as error:
        error.close()
        return "", [unanswered("manifest.json", error)]
    try:
        served = json.loads(read)
    except ValueError:
        return "", ["the served manifest.json is not JSON"]
    named = served.get("commit") if isinstance(served, dict) else None
    if not isinstance(named, str) or not _OBJECT_NAME.fullmatch(named):
        return "", [f"the served manifest names no commit (a full object name): {named!r:.80}"]
    commit = named
    try:
        # The object's own type: "^{commit}", the ancestry and a path in its tree all peel an
        # annotated tag to its commit, so only this refuses a tag's name (CodeRabbit on #170).
        kind = assemble._git("cat-file", "-t", commit).decode("ascii", errors="replace").strip()
    except assemble.AssembleError:
        return commit, [
            f"the served commit {commit} is not in this clone: pull main, or the site is not ours"
        ]
    if kind != "commit":
        return commit, [f"the served manifest names a {kind}, not a commit: {commit}"]
    try:
        assemble._git("merge-base", "--is-ancestor", commit, "HEAD")
    except assemble.AssembleError:
        return commit, [
            f"the served commit {commit} is not in the history checked out here (HEAD's): its"
            " verifier is code, and runs only from history you already run. Check out a branch"
            " that holds it, such as main, or the site is not ours"
        ]
    try:
        assemble._git("cat-file", "-e", f"{commit}:scripts/web/verify_served.py")
    except assemble.AssembleError:
        return commit, [
            f"the served commit {commit} has no scripts/web/verify_served.py to check it with"
        ]
    with tempfile.TemporaryDirectory(prefix="synapse-verify-") as rules:
        assemble.export_own_code(commit, Path(rules))
        manifest = Path(rules) / "served-manifest.json"
        manifest.write_bytes(read)
        done = subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                _AT_COMMIT,
                rules,
                str(assemble.ROOT),
                base,
                str(manifest),
                "" if lock is None else json.dumps(lock, sort_keys=True, separators=(",", ":")),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1]
        return commit, [f"commit {commit}'s own verifier did not finish: {last}"]
    result = json.loads(done.stdout.strip().splitlines()[-1])
    if (
        not isinstance(result, dict)
        or set(result) != {"judged", "problems"}
        or not isinstance(result["judged"], bool)
        or not isinstance(result["problems"], list)
        or not all(isinstance(p, str) for p in result["problems"])
    ):
        return commit, [f"commit {commit}'s own verifier gave no list of differences"]
    if not result["judged"]:
        return commit, [str(problem) for problem in result["problems"]]
    return commit, [Difference(problem) for problem in result["problems"]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.web.verify_served")
    parser.add_argument("url", help="the site's root, e.g. https://example.pages.dev/")
    parser.add_argument(
        "--expect-refusal",
        metavar="TEXT",
        help="for a planted test site: succeed only on a difference that starts with TEXT,"
        " reported by the commit's own verifier once it judged the site (F-130)",
    )
    args = parser.parse_args(argv)
    expected: str | None = args.expect_refusal
    if expected is not None and (
        PLANT_LABEL.startswith(expected) or expected.startswith(PLANT_LABEL)
    ):
        parser.error(
            "--expect-refusal takes the difference a plant makes, not the test-build label"
            " every plant carries, nor an empty text"
        )
    commit, problems = check(args.url)
    summary: dict[str, Any] = {
        "commit": commit,
        "exact": not problems,
        "problems": problems,
        "url": args.url,
    }
    if expected is None:
        print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
        return 0 if not problems else 1
    # A plant is shown refused only by the difference it plants, as the commit's own verifier
    # reported it: never by an exit status, which the label every plant carries gives, and so
    # does a verifier that never finished (F-130).
    found = any(
        isinstance(problem, Difference) and problem.startswith(expected) for problem in problems
    )
    summary["expected_refusal"] = {"found": found, "text": expected}
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
