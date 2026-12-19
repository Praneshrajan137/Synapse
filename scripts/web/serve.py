"""Serve assembled sites for the browser tests, with the deploy's headers, counting every request.

``python -m scripts.web.serve --sites DIR --port P --control C [--no-csp] [--foreign F]``

* ``/<name>/<path>`` is ``DIR/<name>/<path>``, so the clean site and every plant are served side by
  side from one origin (``scripts.web.assemble --test-sites``).
* Each site's own ``_headers`` file (Cloudflare Pages' format: a path pattern line, then indented
  ``Name: value`` lines) gives the headers of its responses, so a test asserts the headers the
  deployed site will send, not a copy of them. ``--no-csp`` drops every ``Content-Security-Policy``
  header: the privacy tests prove the request counter catches a planted fetch with the CSP off,
  since with it on the CSP could stop the fetch before any counter saw it.
* Every request is counted. ``GET /count`` on the control port answers ``{"total": n, "paths":
  [...]}``, ``POST /reset`` zeroes it; the control port is a different origin, which pages never
  call. ``--foreign F`` also serves a "foreign origin" on port ``F`` that counts and answers 204 to
  anything, the target of planted cross-origin fetches.
* ``POST /served`` on the control port, with a JSON list of request paths, answers for each the
  path in its site of the file the site handler serves for it, or null for a 404. It answers from
  ``served_file``, the handler's own mapping, so a test that must know which file a fetch reached
  asks the server instead of copying its rules (truth session 8, F-104).
* A request whose query holds ``hold=S`` is answered S seconds late, at most 30, and others are
  served meanwhile: a plant's slow fetch, whose start the browser's own record then gives (F-107).
  Held by Playwright instead, WebKit's record moved the start to the release, and Firefox's
  ``page.goto`` waited for it (measured 2026-12-19). The site's own pages send no query.
"""

from __future__ import annotations

import argparse
import http.server
import json
import math
import threading
import time
from pathlib import Path
from typing import Final
from urllib.parse import parse_qs, unquote, urlsplit

MIME: Final[dict[str, str]] = {
    ".html": "text/html; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".wasm": "application/wasm",
    ".whl": "application/octet-stream",
    ".zip": "application/zip",
    ".gz": "application/gzip",
    ".py": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}


#: The longest a request may ask to be held: a plant's slow fetch, never a stalled test (F-107).
MAX_HOLD: Final = 30.0


def hold_seconds(query: str) -> float:
    """How long a request asks to be held by ``hold=S`` in its query: S seconds when S is a finite
    number above zero, at most MAX_HOLD, and otherwise none."""
    asked = parse_qs(query).get("hold")
    if not asked:
        return 0.0
    try:
        seconds = float(asked[0])
    except ValueError:
        return 0.0
    if not math.isfinite(seconds) or seconds <= 0:
        return 0.0
    return min(seconds, MAX_HOLD)


class Server(http.server.ThreadingHTTPServer):
    """A threading server whose listen backlog holds a page's burst of fetches.

    A page checks dozens of files at once. With socketserver's default backlog of 5, a connection
    that arrived while the accept loop was busy was refused. On a loaded Windows laptop, one of
    Play's 71 files failed mid-load with ERR_CONNECTION_REFUSED (truth session 8, F-87). With
    nothing accepting, 35 of 40 connections were refused at 5 and none at 128.
    """

    request_queue_size = 128


class Counter:
    """Every request seen, thread-safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._paths: list[str] = []

    def add(self, path: str) -> None:
        with self._lock:
            self._paths.append(path)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {"total": len(self._paths), "paths": list(self._paths)}

    def reset(self) -> None:
        with self._lock:
            self._paths.clear()


def parse_headers(text: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """Cloudflare Pages' ``_headers``: ``(pattern, [(name, value), ...])`` rules, in order."""
    rules: list[tuple[str, list[tuple[str, str]]]] = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw[0].isspace():
            rules.append((raw.strip(), []))
        elif rules:
            name, _, value = raw.strip().partition(":")
            rules[-1][1].append((name.strip(), value.strip()))
    return rules


def matches(pattern: str, path: str) -> bool:
    """A ``_headers`` pattern: exact, or ending in ``*`` for every path with that prefix."""
    if pattern.endswith("*"):
        return path.startswith(pattern[:-1])
    return path == pattern


def headers_for(rules: list[tuple[str, list[tuple[str, str]]]], path: str) -> list[tuple[str, str]]:
    """Every header the rules give ``path``; a name given twice is joined with ``, ``."""
    combined: dict[str, str] = {}
    order: list[str] = []
    for pattern, values in rules:
        if matches(pattern, path):
            for name, value in values:
                if name in combined:
                    combined[name] = f"{combined[name]}, {value}"
                else:
                    combined[name] = value
                    order.append(name)
    return [(name, combined[name]) for name in order]


def served_file(sites: Path, request_path: str) -> tuple[Path, Path, str] | None:
    """The file the site handler serves for a request's path, or None for a 404.

    It returns the site's folder, the file, and the file's path in the site. The ``_headers`` rules
    are matched against that path, so a file's headers do not depend on how its path was spelled.
    This is the one mapping from a request to a file: the handler serves by it, and the control
    port answers from it which file a request reached (``POST /served``). The browser spec held a
    copy of it, which missed a doubled slash and a percent-escape (truth session 8, F-103), then an
    encoded slash and an encoded ``..`` (F-104). The path is percent-decoded and resolved on this
    file system, so on Windows a backslash also separates, case does not count, and a trailing dot
    or space is dropped (measured 2026-12-19). A path that leaves its site, by ``..`` or by a link,
    is None.
    """
    site, _, rest = unquote(request_path).lstrip("/").partition("/")
    if not site:
        return None
    folder = (sites / site).resolve()
    if folder.parent != sites.resolve():
        return None
    if not rest or rest.endswith("/"):
        rest += "index.html"
    target = (folder / rest.lstrip("/")).resolve()
    if folder not in target.parents or not target.is_file():
        return None
    return folder, target, "/" + target.relative_to(folder).as_posix()


def make_site_handler(
    sites: Path, counter: Counter, csp: bool
) -> type[http.server.BaseHTTPRequestHandler]:
    class Site(http.server.BaseHTTPRequestHandler):
        def parse_request(self) -> bool:
            # Every request is counted, whatever its method and with its query, before it is
            # answered: a request a page or a worker sends is what the privacy test must see, and
            # a POST or a HEAD would otherwise be answered 501 unseen (truth session 8, P7).
            parsed = super().parse_request()
            if parsed:
                split = urlsplit(self.path)
                seen = unquote(split.path) + (f"?{split.query}" if split.query else "")
                counter.add(seen if self.command == "GET" else f"{self.command} {seen}")
            return parsed

        def do_GET(self) -> None:  # noqa: N802 (http.server's name)
            found = served_file(sites, urlsplit(self.path).path)
            if found is None:
                self.send_error(404)
                return
            folder, target, rest = found
            # not-a-retry: a plant's slow response, held as long as its own query asks (F-107)
            time.sleep(hold_seconds(urlsplit(self.path).query))
            data = target.read_bytes()
            headers_file = folder / "_headers"
            rules = (
                parse_headers(headers_file.read_text(encoding="utf-8"))
                if headers_file.is_file()
                else []
            )
            self.send_response(200)
            self.send_header("Content-Type", MIME.get(target.suffix, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            for name, value in headers_for(rules, rest):
                if not csp and name.lower() == "content-security-policy":
                    continue
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return Site


def served_path(sites: Path, request: str) -> str | None:
    """The path in its site of the file a request reaches, without its leading slash, or None."""
    found = served_file(sites, urlsplit(request).path)
    return None if found is None else found[2].lstrip("/")


def make_control_handler(counter: Counter, sites: Path) -> type[http.server.BaseHTTPRequestHandler]:
    class Control(http.server.BaseHTTPRequestHandler):
        def _answer(self, body: object) -> None:
            data = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            self._answer(counter.snapshot())

        def do_POST(self) -> None:  # noqa: N802
            if urlsplit(self.path).path == "/served":
                length = int(self.headers.get("Content-Length") or 0)
                asked = json.loads(self.rfile.read(length) or b"null")
                if not isinstance(asked, list) or not all(isinstance(p, str) for p in asked):
                    self.send_error(400, "a JSON list of request paths")
                    return
                self._answer([served_path(sites, request) for request in asked])
                return
            counter.reset()
            self._answer({"reset": True})

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return Control


def make_foreign_handler(counter: Counter) -> type[http.server.BaseHTTPRequestHandler]:
    class Foreign(http.server.BaseHTTPRequestHandler):
        def parse_request(self) -> bool:
            # Counted before it is answered, whatever its method (truth session 8, P7).
            parsed = super().parse_request()
            if parsed:
                counter.add(f"foreign:{self.command} {self.path}")
            return parsed

        def _answer(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

        do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _answer  # noqa: N815

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return Foreign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.web.serve")
    parser.add_argument("--sites", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--control", type=int, required=True)
    parser.add_argument("--foreign", type=int, default=None)
    parser.add_argument("--no-csp", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args(argv)
    counter = Counter()
    servers = [
        Server((args.host, args.port), make_site_handler(args.sites, counter, not args.no_csp)),
        Server(("127.0.0.1", args.control), make_control_handler(counter, args.sites)),
    ]
    if args.foreign is not None:
        servers.append(Server(("127.0.0.1", args.foreign), make_foreign_handler(counter)))
    for server in servers[1:]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print(
        f"serving {args.sites} on http://{args.host}:{args.port}/ (control {args.control})",
        flush=True,
    )
    servers[0].serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
