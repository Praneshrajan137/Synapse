"""The site's provenance tools: git's ids computed in Python equal git's own (truth session 8, B).

``web/engine/hash.mjs`` computes the same ids in the browser; the browser tests compare its
displayed commit with the one this module computes, so the two implementations check each other.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts.web import assemble, serve, vendor

ROOT = Path(__file__).resolve().parents[2]
#: The kernel's tree, the confirmatory run's own (truth session 8, S8-M-06).
KERNEL_TREE = "d90187290701bb5b06cf4f920d7604dea938c3f0"


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


def test_blob_tree_and_commit_ids_equal_gits() -> None:
    path = "synapse_kernel/release/engine.py"
    data = assemble.read_blobs("HEAD", [path])[path]
    assert assemble.blob_id(data) == _git("rev-parse", f"HEAD:{path}")
    entries = assemble.ls_tree("HEAD", "synapse_kernel/release")
    assert assemble.tree_id((e.mode, e.name, e.oid) for e in entries) == _git(
        "rev-parse", "HEAD:synapse_kernel/release"
    )
    root = assemble.ls_tree("HEAD")
    assert assemble.tree_id((e.mode, e.name, e.oid) for e in root) == _git(
        "rev-parse", "HEAD^{tree}"
    )
    obj = subprocess.run(
        ["git", "-C", str(ROOT), "cat-file", "commit", "HEAD"], capture_output=True, check=True
    ).stdout
    assert assemble.commit_id(obj) == _git("rev-parse", "HEAD")


def test_the_kernel_is_still_the_confirmatory_runs() -> None:
    assert _git("rev-parse", "HEAD:synapse_kernel") == KERNEL_TREE
    assert _git("rev-parse", f"{assemble.CONFIRMATORY_COMMIT}:synapse_kernel") == KERNEL_TREE


def test_a_clean_manifest_reproduces_the_commit_and_a_planted_one_does_not() -> None:
    commit = _git("rev-parse", "HEAD")
    paths = ["synapse_kernel/release/objective.py", "synapse_kernel/release/engine.py"]
    files = assemble.read_blobs(commit, paths)
    clean = assemble.build_manifest(commit, commit, files, {"t": paths})
    assert clean["commit"] == commit
    assert clean["files"][paths[0]]["blob"] == _git("rev-parse", f"HEAD:{paths[0]}")
    kernel = next(e for e in clean["trees"][""] if e[1] == "synapse_kernel")
    assert kernel[2] == KERNEL_TREE
    planted = dict(files)
    planted[paths[0]] = files[paths[0]] + b"# planted\n"
    changed = assemble.build_manifest(commit, commit, planted, {"t": paths})
    assert changed["commit"] != commit
    assert next(e for e in changed["trees"][""] if e[1] == "synapse_kernel")[2] != KERNEL_TREE
    untouched = next(e for e in changed["trees"][""] if e[1] == "docs")
    assert untouched == next(e for e in clean["trees"][""] if e[1] == "docs")


def test_every_plant_applies_exactly_once() -> None:
    commit = _git("rev-parse", "HEAD")
    for _name, (path, change) in assemble.CONSISTENT_PLANTS.items():
        data = assemble.read_blobs(commit, [path])[path]
        assert change(data) != data


def test_the_vendor_lock_pins_every_file() -> None:
    lock = vendor.read_lock()
    seen: set[str] = set()
    for source in lock["sources"]:
        assert source["url"].startswith("https://")
        assert "sha256" in source or str(source.get("integrity", "")).startswith("sha512-")
        for served, spec in source["files"].items():
            assert served.startswith("vendor/") and served not in seen
            seen.add(served)
            assert len(spec["sha256"]) == 64 and int(spec["size"]) > 0


def test_a_tampered_download_is_refused(tmp_path: Path) -> None:
    source = {
        "name": "planted",
        "url": "https://example.invalid/planted.whl",
        "kind": "file",
        "sha256": "0" * 64,
        "size": 3,
        "files": {"vendor/planted.whl": {"member": None, "sha256": "0" * 64, "size": 3}},
    }
    (tmp_path / "planted.whl").write_bytes(b"abc")
    with pytest.raises(OSError):  # the cache does not verify, so it downloads: refused offline
        vendor.fetch_source(source, tmp_path)


def test_the_headers_give_the_page_and_the_worker_the_policy() -> None:
    rules = serve.parse_headers((ROOT / "web" / "_headers").read_text(encoding="utf-8"))
    for path in (
        "/index.html",
        "/parity/",
        "/engine/worker.mjs",
        "/vendor/pyodide/pyodide.asm.wasm",
    ):
        headers = dict(serve.headers_for(rules, path))
        policy = headers["Content-Security-Policy"]
        assert "default-src 'none'" in policy
        assert "script-src 'self' 'wasm-unsafe-eval'" in policy
        assert "connect-src 'self'" in policy
        assert "'unsafe-eval'" not in policy
        assert headers["X-Content-Type-Options"] == "nosniff"


def test_the_committed_reference_is_canonical_json() -> None:
    """Read as git stores it, since the site serves git's bytes: a Windows checkout may show the
    working copy with CR LF line ends, which is not what is committed or served."""
    text = assemble._git("show", "HEAD:web/parity/native.json").decode("utf-8")
    assert "\r" not in text
    assert text == json.dumps(json.loads(text), sort_keys=True, separators=(",", ":")) + "\n"
