"""The test server serves nothing outside a site, and the outside check compares the whole served
manifest (truth session 8; #163's review). Each guard is shown refusing its planted violation.
"""

from __future__ import annotations

import http.client
import http.server
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
from typing import TYPE_CHECKING, Any
from urllib.parse import urljoin

import pytest

from scripts.web import assemble, serve, verify_served

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path


@pytest.fixture
def sites(tmp_path: Path) -> Iterator[tuple[Path, int, serve.Counter]]:
    """A sites folder holding one site, files outside it, and the test server over it."""
    root = tmp_path / "sites"
    (root / "clean").mkdir(parents=True)
    (root / "clean" / "ok.txt").write_bytes(b"inside")
    (root / "beside.txt").write_bytes(b"beside the site")
    (tmp_path / "secret.txt").write_bytes(b"outside every site")
    counter = serve.Counter()
    handler = serve.make_site_handler(root, counter, True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield root, int(server.server_address[1]), counter
    finally:
        server.shutdown()
        server.server_close()


#: No third-party files: the test sites are built without them.
NO_VENDOR: dict[str, Any] = {"sources": []}


@pytest.fixture
def served_site(tmp_path: Path) -> Iterator[tuple[str, serve.Counter]]:
    """This commit's site, built from git and served over HTTP by the test server, as a host
    would, with the server's count of every request it answered."""
    root = tmp_path / "sites"
    assemble.assemble(root / "clean")
    counter = serve.Counter()
    handler = serve.make_site_handler(root, counter, True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/clean/", counter
    finally:
        server.shutdown()
        server.server_close()


def _status(port: int, path: str, method: str = "GET") -> tuple[int, bytes]:
    """The path is sent exactly as written: ``http.client`` does not normalise ``..``."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_the_server_refuses_every_path_out_of_a_site(
    sites: tuple[Path, int, serve.Counter],
) -> None:
    _root, port, _counter = sites
    assert _status(port, "/clean/ok.txt") == (200, b"inside")
    for path in (
        "/clean/../beside.txt",
        "/clean/%2e%2e/beside.txt",
        "/clean/..%2f..%2fsecret.txt",
        "/../secret.txt",
        "/%2e%2e/secret.txt",
        "/beside.txt",
        "/",
    ):
        assert _status(port, path)[0] == 404, path


def test_the_server_s_mapping_reads_each_spelling_as_it_serves_it(
    sites: tuple[Path, int, serve.Counter],
) -> None:
    """``served_file`` is the one mapping from a request to a file: the handler serves by it, and
    the browser specs ask it which file each fetch reached (truth session 8, F-104). Each copy of
    it in a guard missed a spelling, so each spelling here is served and mapped alike."""
    root, port, _counter = sites
    for path in ("/clean/ok.txt", "/clean//ok.txt", "/clean/%6fk.txt", "/clean/%2fok.txt"):
        found = serve.served_file(root, path)
        assert found is not None, path
        assert found[2] == "/ok.txt", path
        assert _status(port, path) == (200, b"inside"), path
    for path in ("/clean/../beside.txt", "/../secret.txt", "/clean/missing.txt", "/clean/"):
        assert serve.served_file(root, path) is None, path


def test_the_control_port_says_which_file_each_request_reached(tmp_path: Path) -> None:
    """``POST /served`` answers, for each request path, its file's path in its site, or null."""
    root = tmp_path / "sites"
    (root / "clean").mkdir(parents=True)
    (root / "clean" / "ok.txt").write_bytes(b"inside")
    counter = serve.Counter()
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), serve.make_control_handler(counter, root)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
        asked = ["/clean/ok.txt", "/clean/%2fok.txt?x=1", "/clean/missing.txt", "/clean/../x"]
        connection.request("POST", "/served", body=json.dumps(asked))
        assert json.loads(connection.getresponse().read()) == ["ok.txt", "ok.txt", None, None]
        counter.add("seen")
        connection.request("POST", "/count")
        assert json.loads(connection.getresponse().read()) == {"reset": True}
        assert counter.snapshot() == {"total": 0, "paths": []}
        connection.close()
    finally:
        server.shutdown()
        server.server_close()


def test_a_held_request_is_answered_late_and_alone(sites: tuple[Path, int, serve.Counter]) -> None:
    """A plant's slow fetch (truth session 8, F-107): a request whose query holds ``hold=S`` is
    answered S seconds late, and others are served meanwhile, so the browser's own record says
    when the slow one started. Held by Playwright instead, WebKit's record moved its start to the
    release, and Firefox's page.goto waited for it (measured 2026-12-19)."""
    _root, port, counter = sites
    started = time.monotonic()
    held: list[tuple[int, bytes]] = []
    slow = threading.Thread(target=lambda: held.append(_status(port, "/clean/ok.txt?hold=2")))
    slow.start()
    # The server counts a request before it holds it, so once it is counted, it is held.
    deadline = started + 10
    while True:
        paths = counter.snapshot()["paths"]
        assert isinstance(paths, list)
        if "/clean/ok.txt?hold=2" in paths:
            break
        assert time.monotonic() < deadline, "the held request never reached the server"
        time.sleep(0.01)
    assert _status(port, "/clean/ok.txt") == (200, b"inside")
    assert slow.is_alive(), "another request waited for the held one"
    slow.join(timeout=10)
    assert held == [(200, b"inside")]
    assert time.monotonic() - started >= 2


@pytest.mark.parametrize(
    ("query", "seconds"),
    [
        ("", 0.0),
        ("hold=2.5", 2.5),
        ("a=1&hold=3", 3.0),
        ("hold=1e9", 30.0),
        ("hold=-1", 0.0),
        ("hold=nan", 0.0),
        ("hold=inf", 0.0),
        ("hold=soon", 0.0),
    ],
)
def test_a_hold_is_a_finite_number_of_seconds_at_most_thirty(query: str, seconds: float) -> None:
    assert serve.hold_seconds(query) == seconds


def test_the_server_refuses_a_link_out_of_a_site(sites: tuple[Path, int, serve.Counter]) -> None:
    root, port, _counter = sites
    try:
        os.symlink(root.parent / "secret.txt", root / "clean" / "link.txt")
    except (OSError, NotImplementedError):
        pytest.skip("this system does not let a test create a symbolic link (Linux CI does)")
    assert _status(port, "/clean/ok.txt")[0] == 200
    assert _status(port, "/clean/link.txt")[0] == 404


def test_every_request_is_counted_whatever_its_method(
    sites: tuple[Path, int, serve.Counter],
) -> None:
    """P7: only GET was counted, so a POST or a HEAD from a page left no trace. Each method is
    counted before it is answered (unsupported ones with 501), with its query string."""
    _root, port, counter = sites
    counter.reset()
    assert _status(port, "/clean/ok.txt?sent=1")[0] == 200
    for method in ("POST", "HEAD", "PUT", "OPTIONS", "PROPFIND"):
        _status(port, f"/clean/ok.txt?by={method}", method)
    assert counter.snapshot()["paths"] == [
        "/clean/ok.txt?sent=1",
        "POST /clean/ok.txt?by=POST",
        "HEAD /clean/ok.txt?by=HEAD",
        "PUT /clean/ok.txt?by=PUT",
        "OPTIONS /clean/ok.txt?by=OPTIONS",
        "PROPFIND /clean/ok.txt?by=PROPFIND",
    ]


def test_the_server_holds_a_burst_of_connections_it_has_not_yet_accepted() -> None:
    """F-87: a page fetches dozens of files at once. Connections that arrive while the accept loop
    is busy wait in the listen backlog. socketserver's default of 5 refused 35 of these 40 on
    Windows; serve.Server's holds every one. Nothing accepts here, so the backlog alone decides."""
    assert serve.Server.request_queue_size >= 128
    server = serve.Server(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    port = int(server.server_address[1])
    held: list[socket.socket] = []
    refused = 0
    try:
        for _ in range(40):
            client = socket.socket()
            client.settimeout(5)
            try:
                client.connect(("127.0.0.1", port))
            except OSError:
                refused += 1
                client.close()
            else:
                held.append(client)
    finally:
        for client in held:
            client.close()
        server.server_close()
    assert refused == 0


def test_the_outside_check_compares_the_whole_manifest(tmp_path: Path) -> None:
    """A host that changes only the served manifest's ``vendor`` mapping (an unpinned wheel beside
    the pinned one, which a worker fetches by), its ``static`` mapping, or adds a field, is
    caught, though every served file is still the commit's."""
    site = tmp_path / "site"
    assemble.assemble(site)
    base = "http://site.test/"

    rules = serve.parse_headers((site / "_headers").read_text(encoding="utf-8"))
    dropped: set[str] = set()

    def get(url: str) -> tuple[bytes, dict[str, str]]:
        """A correct host, which answers each address with the headers _headers gives it, and a
        folder's address with its index.html."""
        address = url.removeprefix(base)
        headers = {name.lower(): value for name, value in serve.headers_for(rules, "/" + address)}
        if address in dropped:
            headers.pop("content-security-policy")
        path = address + "index.html" if address == "" or address.endswith("/") else address
        return (site / path).read_bytes(), headers

    no_vendor: dict[str, Any] = {"sources": []}
    assert verify_served.verify(base, get, no_vendor) == []
    original = (site / "manifest.json").read_bytes()
    planted_wheel = {
        "sha256": "0" * 64,
        "size": 1,
        "sri": "sha256-A",
        "source": "x",
        "version": "0",
    }

    def plant_vendor(manifest: dict[str, Any]) -> None:
        manifest["vendor"][assemble.PLANTED_WHEEL] = planted_wheel

    def plant_static(manifest: dict[str, Any]) -> None:
        del manifest["static"]["index.html"]

    def plant_field(manifest: dict[str, Any]) -> None:
        manifest["note"] = "added by the host"

    plants: tuple[tuple[str, Callable[[dict[str, Any]], None]], ...] = (
        ("vendor", plant_vendor),
        ("static", plant_static),
        ("fields no build writes", plant_field),
    )
    for expected, change in plants:
        manifest = json.loads(original)
        change(manifest)
        text = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
        (site / "manifest.json").write_bytes(text.encode("utf-8") + b"\n")
        problems = verify_served.verify(base, get, no_vendor)
        assert any(expected in problem for problem in problems), (expected, problems)
    (site / "manifest.json").write_bytes(original)
    assert verify_served.verify(base, get, no_vendor) == []
    # A host that serves the worker's script without its content security policy is caught.
    dropped.add("engine/worker.mjs")
    problems = verify_served.verify(base, get, no_vendor)
    assert problems == [
        "engine/worker.mjs is not served with the Content-Security-Policy _headers gives"
    ]


def test_a_site_is_judged_by_its_own_commit_s_rules_not_by_this_clone_s(
    served_site: tuple[str, serve.Counter], monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-120 (CodeRabbit on #168): the rules that say what a commit's site holds change between
    commits, and a site lags the clone that checks it, or leads it. Here this process's own rules
    are changed, as a newer clone's or an older one's would be, and the honest site this commit
    built must still be exact: the check reads the served commit's own rules from git."""
    url, _ = served_site
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    assert verify_served.check(url, NO_VENDOR) == (head, [])
    rules = assemble.page_groups

    def newer(rev: str) -> dict[str, list[str]]:
        """A later commit's rules: a page whose file this commit does not hold."""
        return {**rules(rev), "later": ["synapse_web/a_page_of_a_later_commit.py"]}

    def older(rev: str) -> dict[str, list[str]]:
        """An earlier commit's rules: one page fewer."""
        groups = rules(rev)
        del groups[sorted(groups)[-1]]
        return groups

    for clone in (newer, older):
        monkeypatch.setattr(assemble, "page_groups", clone)
        assert verify_served.check(url, NO_VENDOR) == (head, []), clone.__name__


def test_one_check_reads_the_served_manifest_once(served_site: tuple[str, serve.Counter]) -> None:
    """The commit a manifest names chooses the verifier, so that verifier must judge that same
    manifest. A second read could name another commit, from a deploy landing mid-check or a host
    answering each request differently, and one commit's rules would judge another's site, which
    is F-120 again (S8-M-83)."""
    url, counter = served_site
    counter.reset()
    result = verify_served.check(url, NO_VENDOR)
    paths = counter.snapshot()["paths"]
    assert isinstance(paths, list)
    reads = [path for path in paths if str(path).endswith("manifest.json")]
    assert len(reads) == 1, reads
    assert result[1] == []


#: A full object name of the right shape, which no commit has.
NOT_A_COMMIT_HERE = "0123456789abcdef" * 2 + "01234567"


@pytest.mark.parametrize(
    ("named", "refusal", "git_runs"),
    [
        pytest.param("--remote=file:///elsewhere", "names no commit", False, id="an-option"),
        pytest.param("HEAD", "names no commit", False, id="a-symbolic-name"),
        pytest.param("170c423", "names no commit", False, id="an-abbreviated-name"),
        pytest.param(7, "names no commit", False, id="not-a-string"),
        pytest.param(NOT_A_COMMIT_HERE, "not in the history", True, id="outside-the-history"),
    ],
)
def test_only_a_full_commit_of_the_checked_out_history_has_its_verifier_run(
    named: object, refusal: str, git_runs: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The commit a served manifest names chooses which verifier runs, and a verifier is code. So
    the name must be a full object name, which git can read as nothing else, and the commit must
    be in the history checked out here (HEAD's), which whoever runs the check already runs. GitHub
    serves a fork's commit to anyone who fetches it by name, so "in this clone" is not enough
    (S8-M-83). Each is refused by name before any file of the commit is read."""
    calls: list[tuple[str, ...]] = []

    def git(*args: str, data: bytes | None = None) -> bytes:
        calls.append(args)
        if args[:2] == ("cat-file", "-t"):
            return b"commit\n"
        if args[0] == "merge-base":
            raise assemble.AssembleError("git merge-base: not an ancestor")
        if args[0] == "archive":
            raise AssertionError(f"the commit's files were read: git {' '.join(args)}")
        return b""

    manifest = json.dumps({"commit": named}).encode("utf-8")
    monkeypatch.setattr(assemble, "_git", git)
    monkeypatch.setattr(verify_served, "get", lambda url: (manifest, {}))
    _, problems = verify_served.check("http://site.test/", NO_VENDOR)
    assert len(problems) == 1, problems
    assert refusal in problems[0], problems
    assert bool(calls) is git_runs, calls


def test_a_manifest_that_is_not_json_is_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bytes that are not JSON are a refusal of what was served, before git runs, not a crash."""
    calls: list[tuple[str, ...]] = []

    def git(*args: str, data: bytes | None = None) -> bytes:
        calls.append(args)
        return b""

    monkeypatch.setattr(assemble, "_git", git)
    monkeypatch.setattr(verify_served, "get", lambda url: (b"{", {}))
    assert verify_served.check("http://site.test/", NO_VENDOR) == (
        "",
        ["the served manifest.json is not JSON"],
    )
    assert calls == []


def test_an_annotated_tag_is_refused_before_any_file_of_it_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A full name of an annotated tag passes every check that peels: ``^{commit}``, the ancestry,
    a path in its tree. So it would have run its commit's verifier, and been printed as the commit
    judged (CodeRabbit on #170). It is refused by its type. The tag is a real one, made in a clone
    that shares this clone's objects, so this clone gains nothing."""
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    clone = tmp_path / "clone"
    assemble._git("clone", "-q", "--shared", "--no-checkout", str(assemble.ROOT), str(clone))
    monkeypatch.setattr(assemble, "ROOT", clone)
    assemble._git("update-ref", "HEAD", head)
    identity = ("-c", "user.name=synapse-test", "-c", "user.email=synapse-test")
    assemble._git(*identity, "tag", "-a", "-m", "planted", "planted-annotated-tag", head)
    tag = assemble._git("rev-parse", "planted-annotated-tag").decode().strip()
    assert tag != head
    assert assemble._git("rev-parse", f"{tag}^{{commit}}").decode().strip() == head
    real = assemble._git
    calls: list[tuple[str, ...]] = []

    def git(*args: str, data: bytes | None = None) -> bytes:
        calls.append(args)
        return real(*args, data=data)

    manifest = json.dumps({"commit": tag}).encode("utf-8")
    monkeypatch.setattr(assemble, "_git", git)
    monkeypatch.setattr(verify_served, "get", lambda url: (manifest, {}))
    assert verify_served.check("http://site.test/", NO_VENDOR) == (
        tag,
        [f"the served manifest names a tag, not a commit: {tag}"],
    )
    assert not any(call[0] in {"merge-base", "archive"} for call in calls), calls


def test_the_command_prints_the_commit_it_judged(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An old commit's site is exact for that old commit. So the command must say which commit it
    judged, to be compared with the one expected (main, on GitHub or Software Heritage)."""
    judged = "ab" * 20

    def check(base: str, lock: object = None) -> tuple[str, list[str]]:
        return judged, []

    monkeypatch.setattr(verify_served, "check", check)
    assert verify_served.main(["http://site.test/"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["commit"] == judged, printed
    assert printed["exact"] is True, printed


#: The difference the ``byte`` plant makes, as the commit's own verifier names it, the label every
#: plant carries, and a commit judged (truth session 8, F-130).
BYTE_REFUSAL = "repo/synapse_kernel/release/objective.py is not the file at "
LABEL = "the served site is a test build with the plant 'byte'"
JUDGED = "cd" * 20


@pytest.mark.parametrize(
    ("reported", "own", "status"),
    [
        ([LABEL, BYTE_REFUSAL + JUDGED], [], 0),
        ([LABEL], [], 1),
        ([], [f"commit {JUDGED}'s own verifier did not finish: Killed"], 1),
        ([], [BYTE_REFUSAL + JUDGED], 1),
        ([], [], 1),
    ],
    ids=["by-its-plant", "by-its-label-alone", "unfinished", "by-this-clone", "exact"],
)
def test_a_plant_is_shown_refused_only_by_the_difference_it_plants(
    reported: list[str],
    own: list[str],
    status: int,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Web CI showed each plant refused by an exit status of 1. The test-build label every plant
    carries gives that status, and so does a verifier that never finished, so the step never
    showed a planted file refused (truth session 8, F-130; reported by CodeRabbit on #170). With
    ``--expect-refusal`` the command succeeds only on a difference the commit's own verifier
    reported (``reported``), never on a refusal this clone made itself (``own``), whatever its
    words."""
    problems: list[str] = [verify_served.Difference(problem) for problem in reported]
    problems += own

    def check(base: str, lock: object = None) -> tuple[str, list[str]]:
        return JUDGED, problems

    monkeypatch.setattr(verify_served, "check", check)
    assert verify_served.main(["http://site.test/", "--expect-refusal", BYTE_REFUSAL]) == status
    printed = json.loads(capsys.readouterr().out)
    assert printed["problems"] == reported + own, printed
    assert printed["expected_refusal"] == {"found": status == 0, "text": BYTE_REFUSAL}, printed


def test_a_verifier_ended_by_a_signal_never_shows_a_plant_refused(
    served_site: tuple[str, serve.Counter],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A verifier ended by a signal reports nothing, so it cannot show a plant refused: the command
    names it unfinished and fails (F-130). Only the verifier's own interpreter is ended; git runs
    as usual."""
    url, _ = served_site
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    real = subprocess.run

    def run(args: list[str], *rest: Any, **options: Any) -> Any:
        if args[:4] == [sys.executable, "-I", "-c", verify_served._AT_COMMIT]:
            return subprocess.CompletedProcess(args, -9, stdout="", stderr="")
        return real(args, *rest, **options)

    monkeypatch.setattr(subprocess, "run", run)
    assert verify_served.main([url, "--expect-refusal", BYTE_REFUSAL]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["problems"] == [f"commit {head}'s own verifier did not finish: no output"]
    assert printed["expected_refusal"] == {"found": False, "text": BYTE_REFUSAL}, printed


@pytest.mark.parametrize("text", ["", "the served site", LABEL])
def test_a_plant_s_label_is_never_the_refusal_expected(
    text: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The label every test build carries names the build, not what its plant changed, and every
    difference starts with the empty text: neither can be the refusal expected (F-130)."""

    def check(base: str, lock: object = None) -> tuple[str, list[str]]:
        return JUDGED, [verify_served.Difference(LABEL)]

    monkeypatch.setattr(verify_served, "check", check)
    with pytest.raises(SystemExit) as exited:
        verify_served.main(["http://site.test/", "--expect-refusal", text])
    assert exited.value.code == 2
    assert "not the test-build label" in capsys.readouterr().err


#: The workflow whose browsers job checks the test sites from outside the page, that step, and
#: the plants it must show refused (F-130).
WORKFLOW = assemble.ROOT / ".github" / "workflows" / "web.yml"
OUTSIDE_STEP = "- name: The served site equals git, checked from outside the page\n"
PLANTS_CHECKED_OUTSIDE = ("byte", "vendor-manifest")


def outside_check_problems(workflow: str) -> list[str]:
    """What is wrong with the outside check in the text ``workflow``: the clean site not required
    exact, or a plant not shown refused by the difference it plants, named; empty when neither.

    A reader for this one step's shape, so that the native job needs no YAML library: the step's
    ``run: |`` block of ten-space lines, a trailing backslash continuing a command.

    Raises:
        ValueError: The workflow has no such step, or the step no ``run: |`` block.
    """
    _, found, step = workflow.partition(OUTSIDE_STEP)
    if not found:
        raise ValueError("the workflow has no outside check")
    _, found, block = step.partition("        run: |\n")
    if not found:
        raise ValueError("the outside check has no run: | block")
    lines: list[str] = []
    for line in block.splitlines():
        if line.strip() and not line.startswith(" " * 10):
            break
        lines.append(line.strip())
    joined = "\n".join(lines).replace("\\\n", " ")
    commands = [line for line in joined.splitlines() if "scripts.web.verify_served" in line]
    problems: list[str] = []
    clean = [command for command in commands if "/clean/" in command]
    if len(clean) != 1 or "--expect-refusal" in clean[0] or "||" in clean[0]:
        problems.append(f"the clean site is not required exact: {clean}")
    planted: dict[str, str] = {}
    for command in commands:
        named = re.search(r"/plant-([a-z-]+)/", command)
        if named is not None:
            planted[named.group(1)] = command
    for name in PLANTS_CHECKED_OUTSIDE:
        command = planted.get(name, "")
        if "--expect-refusal" not in command or "||" in command:
            problems.append(f"the plant {name!r} is not shown refused by its own difference")
    return problems


def test_web_ci_shows_each_plant_refused_by_the_difference_it_plants() -> None:
    """Web CI requires the clean site exact and shows each plant refused by its own difference,
    named, so that a plant's label alone, or a verifier that did not finish, fails the step
    (F-130). Until then the step accepted any exit status of 1."""
    assert outside_check_problems(WORKFLOW.read_text(encoding="utf-8")) == []


def test_a_plant_shown_refused_by_a_status_is_named() -> None:
    """The negative control: the step as it was before F-130, which accepted any exit status of
    1, and the same step naming one refusal while still capturing the status."""
    before = (
        "      - name: The served site equals git, checked from outside the page\n"
        "        run: |\n"
        "          python -m scripts.web.verify_served http://127.0.0.1:8797/clean/\n"
        "          code=0\n"
        "          python -m scripts.web.verify_served http://127.0.0.1:8797/plant-byte/"
        " || code=$?\n"
        "          manifest=0\n"
        "          python -m scripts.web.verify_served"
        " http://127.0.0.1:8797/plant-vendor-manifest/ || manifest=$?\n"
        '          test "$code" -eq 1\n'
        "      - name: The browser tests\n"
    )
    unnamed = [
        "the plant 'byte' is not shown refused by its own difference",
        "the plant 'vendor-manifest' is not shown refused by its own difference",
    ]
    assert outside_check_problems(before) == unnamed
    captured = before.replace("/plant-byte/ ||", '/plant-byte/ --expect-refusal "repo/x" ||')
    assert outside_check_problems(captured) == unnamed


#: The refusal this clone writes for a commit whose verifier cannot be handed the manifest this
#: check read (truth session 8, F-133).
LEGACY_REFUSAL = "this commit's verifier reads the served manifest itself"


@pytest.mark.parametrize(
    ("appended", "expected", "judged", "status"),
    [
        pytest.param(
            "\n\ndef verify(base):\n    return ['never run']\n",
            LEGACY_REFUSAL,
            False,
            1,
            id="a-verifier-that-cannot-be-handed-the-manifest",
        ),
        pytest.param(
            "\n\ndef verify(base, get=get, lock=None):\n    return ['repo/planted is not']\n",
            "repo/planted is not",
            True,
            0,
            id="a-verifier-that-judged-the-site",
        ),
    ],
)
def test_only_what_the_commit_s_verifier_returned_is_a_difference(
    appended: str,
    expected: str,
    judged: bool,
    status: int,
    served_site: tuple[str, serve.Counter],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A commit whose verifier cannot be handed the manifest this check read is refused by this
    clone, which never runs that verifier. That refusal is not a difference the verifier found, so
    it cannot show a plant refused (truth session 8, F-133; reported by CodeRabbit on #170). What
    a verifier that judged the site returns crosses the process boundary as a Difference."""
    url, _ = served_site
    real = assemble.export_own_code

    def export(commit: str, target: Path) -> None:
        """The commit's own code, with its verifier replaced as the case plants."""
        real(commit, target)
        exported = target / "scripts" / "web" / "verify_served.py"
        exported.write_bytes(exported.read_bytes() + appended.encode("utf-8"))

    monkeypatch.setattr(assemble, "export_own_code", export)
    _, problems = verify_served.check(url, NO_VENDOR)
    assert len(problems) == 1 and problems[0].startswith(expected), problems
    assert isinstance(problems[0], verify_served.Difference) is judged, problems
    assert verify_served.main([url, "--expect-refusal", expected]) == status
    printed = json.loads(capsys.readouterr().out)
    assert printed["expected_refusal"] == {"found": status == 0, "text": expected}, printed


#: Each malformed reply the wrapper could print, and the guard in :func:`check` that refuses it.
#: With that guard removed, its case is no longer refused plainly: it crashes, or its difference is
#: counted (truth session 8, F-135; reported by CodeRabbit on #170).
MALFORMED = [
    pytest.param('["judged", "problems"]', id="not-an-object"),
    pytest.param('{"problems": ["repo/planted is not"]}', id="a-key-missing"),
    pytest.param(
        '{"extra": 1, "judged": true, "problems": ["repo/planted is not"]}', id="a-key-added"
    ),
    pytest.param(
        '{"judged": "false", "problems": ["repo/planted is not"]}', id="judged-not-boolean"
    ),
    pytest.param('{"judged": true, "problems": "repo/planted is not"}', id="problems-not-a-list"),
    pytest.param(
        '{"judged": true, "problems": ["repo/planted is not", 1]}', id="a-problem-not-text"
    ),
]


@pytest.mark.parametrize("reply", MALFORMED)
def test_a_malformed_reply_is_refused_plainly(
    reply: str,
    served_site: tuple[str, serve.Counter],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A reply that is not exactly ``{"judged": <bool>, "problems": [<text>, ...]}`` is refused
    by this clone, plainly: nothing in it can show a plant refused (F-135)."""
    url, _ = served_site
    monkeypatch.setattr(verify_served, "_AT_COMMIT", f"print({reply!r})")
    commit, problems = verify_served.check(url, NO_VENDOR)
    assert problems == [f"commit {commit}'s own verifier gave no list of differences"], problems
    assert not isinstance(problems[0], verify_served.Difference), problems
    assert verify_served.main([url, "--expect-refusal", "repo/planted is not"]) == 1
    printed = json.loads(capsys.readouterr().out)
    assert printed["expected_refusal"] == {"found": False, "text": "repo/planted is not"}, printed


def _host(site: Path, base: str) -> Callable[[str], tuple[bytes, dict[str, str]]]:
    """A correct host over a built site: each file at its path, a folder's address as the folder's
    index.html (as every host serves one), and each response with the headers _headers gives it."""
    rules = serve.parse_headers((site / "_headers").read_text(encoding="utf-8"))

    def get(url: str) -> tuple[bytes, dict[str, str]]:
        address = url.removeprefix(base)
        headers = {name.lower(): value for name, value in serve.headers_for(rules, "/" + address)}
        path = address + "index.html" if address == "" or address.endswith("/") else address
        return (site / path).read_bytes(), headers

    return get


def test_each_page_is_checked_at_the_address_a_visitor_loads(tmp_path: Path) -> None:
    """Visitors load a page by its folder: every link in the committed pages names one (`./parity/`,
    `../`), and Cloudflare Pages redirects `/d/index.html` to `/d/`. A host may answer the folder
    with other bytes than the file, so the check reads each page where a visitor reads it (truth
    session 8, F-134)."""
    site = tmp_path / "site"
    assemble.assemble(site)
    base = "http://site.test/"
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    honest = _host(site, base)
    assert verify_served.verify(base, honest, NO_VENDOR) == []

    def get(url: str) -> tuple[bytes, dict[str, str]]:
        """The same host, answering the parity page's folder with a page of its own."""
        data, headers = honest(url)
        if url == base + "parity/":
            data = b"<!doctype html><title>not the commit's page</title>"
        return data, headers

    assert verify_served.verify(base, get, NO_VENDOR) == [
        f"parity/ is not web/parity/index.html at {head}"
    ]


@pytest.fixture
def redirecting(served_site: tuple[str, serve.Counter]) -> Iterator[tuple[str, str]]:
    """A second host that answers every request with a redirect to the same path on the served
    site, which then serves the commit's own bytes."""
    target, _ = served_site

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (http.server's name)
            self.send_response(302)
            self.send_header("Location", urljoin(target, self.path.removeprefix("/elsewhere/")))
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 (its signature)
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/elsewhere/", target
    finally:
        server.shutdown()
        server.server_close()


def test_a_redirect_is_named_and_never_followed(redirecting: tuple[str, str]) -> None:
    """The check followed redirects without a word, to any host, so a site whose every address
    redirected elsewhere was exact, and the check could not say what a visitor's address itself
    serves. It follows none, and names each (F-134)."""
    base, target = redirecting
    refusal = f"manifest.json answered HTTP 302, a redirect to {target}manifest.json"
    assert verify_served.verify(base, verify_served.get, NO_VENDOR) == [refusal]
    assert verify_served.check(base, NO_VENDOR) == ("", [refusal])


def test_an_address_that_answers_an_error_is_named(tmp_path: Path) -> None:
    """A file the host does not serve stopped the check with urllib's error, which names no
    address. The check names it, and goes on to the others (F-134)."""
    site = tmp_path / "site"
    assemble.assemble(site)
    base = "http://site.test/"
    honest = _host(site, base)
    missing = "repo/synapse_kernel/release/objective.py"

    def get(url: str) -> tuple[bytes, dict[str, str]]:
        if url == base + missing:
            raise urllib.error.HTTPError(url, 404, "Not Found", http.client.HTTPMessage(), None)
        return honest(url)

    assert verify_served.verify(base, get, NO_VENDOR) == [f"{missing} answered HTTP 404"]
