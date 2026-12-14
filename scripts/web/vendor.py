"""Download the site's third-party files from their official sources; verify and extract them.

``python -I scripts/web/vendor.py --out DIR [--cache DIR]`` reads ``web/vendor.lock.json``. For each
source it uses a cached copy whose digest matches, or downloads it (a generic client name, no
personal detail, E-TP-19); it refuses a source whose SHA-256 (or npm ``sha512-`` integrity) is not
the lock's, then writes exactly the listed files, each refused unless its own size and SHA-256 are
the lock's. Nothing unlisted is written, so the site serves nothing third-party the lock does not
name (truth session 8, decision 5). It reads downloaded archives, so it runs isolated (``-I``): it
imports nothing from the repository.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import tarfile
import urllib.request
from pathlib import Path
from typing import Any, Final

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
LOCK: Final[Path] = ROOT / "web" / "vendor.lock.json"
DEFAULT_CACHE: Final[Path] = Path.home() / ".cache" / "synapse-web"
USER_AGENT: Final[str] = "synapse-build/1"


class VendorError(RuntimeError):
    """A download or a file is not the bytes the lock pins."""


def parse_lock(data: bytes) -> dict[str, Any]:
    """A lock from its bytes, as git stores them or as the file holds them."""
    lock: dict[str, Any] = json.loads(data.decode("utf-8"))
    return lock


def read_lock(path: Path = LOCK) -> dict[str, Any]:
    return parse_lock(path.read_bytes())


def _digest_ok(data: bytes, source: dict[str, Any]) -> bool:
    if "sha256" in source:
        return hashlib.sha256(data).hexdigest() == str(source["sha256"])
    algorithm, _, expected = str(source["integrity"]).partition("-")
    if algorithm != "sha512":
        raise VendorError(f"{source['name']}: unsupported integrity {algorithm!r}")
    return base64.b64encode(hashlib.sha512(data).digest()).decode("ascii") == expected


def fetch_source(source: dict[str, Any], cache: Path) -> bytes:
    """The source's bytes, from the cache if they verify, else downloaded and verified.

    Raises:
        VendorError: The bytes are not the lock's.
    """
    cached = cache / Path(str(source["url"])).name
    if cached.is_file():
        data = cached.read_bytes()
        if _digest_ok(data, source):
            return data
    request = urllib.request.Request(str(source["url"]), headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 (pinned https URL)
        data = bytes(response.read())
    if len(data) != int(source["size"]) or not _digest_ok(data, source):
        raise VendorError(f"{source['name']}: {source['url']} is not the pinned bytes")
    cache.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(data)
    return data


def _open_tar(stream: io.BytesIO, kind: str) -> tarfile.TarFile:
    """An archive opened for reading; the caller closes it (``with``)."""
    if kind == "tar.bz2":
        return tarfile.open(fileobj=stream, mode="r:bz2")  # noqa: SIM115 (the caller's with)
    return tarfile.open(fileobj=stream, mode="r:gz")  # noqa: SIM115 (the caller's with)


def _members(source: dict[str, Any], data: bytes) -> dict[str, bytes]:
    kind = source["kind"]
    if kind == "file":
        return {"": data}
    if kind not in ("tar.bz2", "tar.gz"):
        raise VendorError(f"{source['name']}: unknown kind {kind!r}")
    wanted = {spec["member"] for spec in source["files"].values()}
    out: dict[str, bytes] = {}
    with _open_tar(io.BytesIO(data), kind) as archive:
        for member in archive.getmembers():
            if member.name in wanted and member.isfile():
                handle = archive.extractfile(member)
                if handle is not None:
                    out[member.name] = handle.read()
    return out


def vendor(out: Path, cache: Path = DEFAULT_CACHE, lock: dict[str, Any] | None = None) -> list[str]:
    """Write every pinned file under ``out``; return the served paths written.

    Raises:
        VendorError: A source or a file is not the lock's.
    """
    written: list[str] = []
    for source in (lock or read_lock())["sources"]:
        members = _members(source, fetch_source(source, cache))
        for served, spec in sorted(source["files"].items()):
            data = members.get(spec["member"] or "")
            if data is None:
                raise VendorError(f"{source['name']}: {spec['member']} is not in the source")
            if len(data) != int(spec["size"]) or hashlib.sha256(data).hexdigest() != spec["sha256"]:
                raise VendorError(f"{served} is not the pinned bytes")
            target = out / served
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            written.append(served)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -I scripts/web/vendor.py")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    args = parser.parse_args(argv)
    written = vendor(args.out, args.cache)
    summary = {"written": len(written), "out": str(args.out)}
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
