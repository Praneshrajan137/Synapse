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
"""

from __future__ import annotations

import argparse
import http.server
import json
import threading
from pathlib import Path
from typing import Final
from urllib.parse import unquote, urlsplit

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
            path = unquote(urlsplit(self.path).path)
            parts = path.lstrip("/").split("/", 1)
            site, rest = (parts[0], "/" + (parts[1] if len(parts) > 1 else ""))
            folder = (sites / site).resolve()
            if rest.endswith("/"):
                rest += "index.html"
            target = (folder / rest.lstrip("/")).resolve()
            if not site or folder.parent != sites.resolve() or folder not in target.parents:
                self.send_error(404)
                return
            if not target.is_file():
                self.send_error(404)
                return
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


def make_control_handler(counter: Counter) -> type[http.server.BaseHTTPRequestHandler]:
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
        Server(("127.0.0.1", args.control), make_control_handler(counter)),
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
