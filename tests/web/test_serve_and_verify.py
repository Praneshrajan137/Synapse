"""The test server serves nothing outside a site, and the outside check compares the whole served
manifest (truth session 8; #163's review). Each guard is shown refusing its planted violation.
"""

from __future__ import annotations

import http.client
import http.server
import json
import os
import socket
import threading
import time
from typing import TYPE_CHECKING, Any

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


@pytest.fixture
def served_site(tmp_path: Path) -> Iterator[str]:
    """This commit's site, built from git and served over HTTP by the test server, as a host
    would."""
    root = tmp_path / "sites"
    assemble.assemble(root / "clean")
    handler = serve.make_site_handler(root, serve.Counter(), True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/clean/"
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
        """A correct host, which answers each path with the headers _headers gives it."""
        path = url.removeprefix(base)
        headers = {name.lower(): value for name, value in serve.headers_for(rules, "/" + path)}
        if path in dropped:
            headers.pop("content-security-policy")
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
    served_site: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F-120 (CodeRabbit on #168): the rules that say what a commit's site holds change between
    commits, and a site lags the clone that checks it, or leads it. Here this process's own rules
    are changed, as a newer clone's or an older one's would be, and the honest site this commit
    built must still be exact: the check reads the served commit's own rules from git."""
    no_vendor: dict[str, Any] = {"sources": []}
    assert verify_served.check(served_site, no_vendor) == []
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
        assert verify_served.check(served_site, no_vendor) == [], clone.__name__
