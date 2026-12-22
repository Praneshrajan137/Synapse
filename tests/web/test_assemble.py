"""The site's provenance tools: git's ids computed in Python equal git's own (truth session 8, B).

``web/engine/hash.mjs`` computes the same ids in the browser; the browser tests compare its
displayed commit with the one this module computes, so the two implementations check each other.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest

from scripts.web import assemble, repack, serve, vendor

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
            # The page refuses any other spelling (web/engine/provenance.mjs, PLAIN_VENDOR).
            assert re.fullmatch(r"vendor(?:/[A-Za-z0-9_-][A-Za-z0-9._-]*)+", served), served
            assert served not in seen
            seen.add(served)
            assert len(spec["sha256"]) == 64 and int(spec["size"]) > 0


class _Response:
    """What ``urlopen`` returns, for a download planted in the test."""

    def __init__(self, data: bytes) -> None:
        self._data = data

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self) -> bytes:
        return self._data


def _file_source(data: bytes) -> dict[str, Any]:
    digest = hashlib.sha256(data).hexdigest()
    return {
        "name": "planted",
        "url": "https://example.invalid/planted.whl",
        "kind": "file",
        "sha256": digest,
        "size": len(data),
        "files": {"vendor/planted.whl": {"member": None, "sha256": digest, "size": len(data)}},
    }


def test_downloaded_bytes_that_are_not_the_pinned_ones_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """#163's review: the guard on the downloaded bytes, planted, with a matching control. The
    cache holds nothing that verifies, so each case downloads."""
    source = _file_source(b"the pinned bytes")
    served: list[bytes] = [b"other bytes, same size!"[:16]]
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Response(served[0]))
    with pytest.raises(vendor.VendorError, match="is not the pinned bytes"):
        vendor.fetch_source(source, tmp_path / "cache")
    assert not (tmp_path / "cache" / "planted.whl").exists()
    served[0] = b"the pinned bytes"
    assert vendor.fetch_source(source, tmp_path / "cache") == b"the pinned bytes"
    assert (tmp_path / "cache" / "planted.whl").read_bytes() == b"the pinned bytes"


def test_an_extracted_file_that_is_not_the_pinned_one_is_refused(tmp_path: Path) -> None:
    """#163's review: the guard on each extracted file, planted. The archive verifies (its digest
    is the lock's), but a file in it is not the bytes the lock pins for that file."""
    payload = b"export const x = 1;\n"
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        info = tarfile.TarInfo("package/x.js")
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    data = buffer.getvalue()
    pinned = b"export const x = 2;\n"
    source: dict[str, Any] = {
        "name": "planted",
        "version": "0",
        "url": "https://example.invalid/planted.tgz",
        "kind": "tar.gz",
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "files": {
            "vendor/planted/x.js": {
                "member": "package/x.js",
                "sha256": hashlib.sha256(pinned).hexdigest(),
                "size": len(pinned),
            }
        },
    }
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "planted.tgz").write_bytes(data)
    with pytest.raises(vendor.VendorError, match="vendor/planted/x.js is not the pinned bytes"):
        vendor.vendor(tmp_path / "out", cache, {"sources": [source]})
    source["files"]["vendor/planted/x.js"]["sha256"] = hashlib.sha256(payload).hexdigest()
    assert vendor.vendor(tmp_path / "out", cache, {"sources": [source]}) == ["vendor/planted/x.js"]


def test_the_repacked_wheel_is_a_valid_zip_with_the_same_files() -> None:
    """The vendor plant's wheel: only the bytes change, so only an SRI hash can refuse it."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("numpy/__init__.py", "X = 1\n" * 50)
        archive.writestr("numpy-0.dist-info/RECORD", "numpy/__init__.py,,\n")
    original = buffer.getvalue()
    repacked = repack.repack_with_comment(original)
    assert repacked != original
    with zipfile.ZipFile(io.BytesIO(repacked)) as a, zipfile.ZipFile(io.BytesIO(original)) as b:
        assert a.testzip() is None
        assert a.namelist() == b.namelist()
        assert all(a.read(name) == b.read(name) for name in b.namelist())


def test_the_page_pins_the_same_sealed_sums_as_the_build() -> None:
    provenance = (ROOT / "web" / "engine" / "provenance.mjs").read_text(encoding="utf-8")
    listed = provenance.split("const SEALED = [", 1)[1].split("];", 1)[0]
    assert [line.strip().strip("',") for line in listed.split() if line.strip()] == list(
        assemble.SEALED
    )


def test_every_page_loads_the_lock() -> None:
    """Every page's worker takes the third-party files' paths and SRI hashes from the lock, so
    every page loads it, as a repository file the page checks (truth session 8, F-108)."""
    groups = assemble.page_groups(_git("rev-parse", "HEAD"))
    assert sorted(name for name, paths in groups.items() if assemble.LOCK_PATH not in paths) == []


def test_the_page_pins_the_same_anchors_and_lock_as_the_build() -> None:
    """The page shows the kernel's folder and the confirmatory commit it pins, never what a served
    manifest names, and reads the lock at the build's path (truth session 8, F-108)."""
    provenance = (ROOT / "web" / "engine" / "provenance.mjs").read_text(encoding="utf-8")
    assert f"const KERNEL = '{assemble.KERNEL}';" in provenance
    assert f"const CONFIRMATORY_COMMIT = '{assemble.CONFIRMATORY_COMMIT}';" in provenance
    assert f"const LOCK = '{assemble.LOCK_PATH}';" in provenance
    plain = r"const PLAIN_VENDOR = /^vendor(?:\/[A-Za-z0-9_-][A-Za-z0-9._-]*)+$/;"
    assert plain in provenance


def test_the_engine_loads_the_one_wheel_the_lock_pins() -> None:
    """The worker loads one NumPy wheel by name; it must be the lock's one wheel."""
    wheels = [
        served
        for source in vendor.read_lock()["sources"]
        for served in source["files"]
        if served.startswith("vendor/wheels/")
    ]
    assert len(wheels) == 1
    worker = (ROOT / "web" / "engine" / "worker.mjs").read_text(encoding="utf-8")
    assert f"const WHEEL = '{wheels[0]}';" in worker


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


def test_the_repack_helper_runs_isolated(tmp_path: Path) -> None:
    """The assembler runs the helper as ``python -I``; run it the same way here."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("x.txt", "x")
    source, target = tmp_path / "in.zip", tmp_path / "out.zip"
    source.write_bytes(buffer.getvalue())
    helper = ROOT / "scripts" / "web" / "repack.py"
    subprocess.run([sys.executable, "-I", str(helper), str(source), str(target)], check=True)
    with zipfile.ZipFile(target) as archive:
        assert archive.comment == repack.COMMENT
        assert archive.read("x.txt") == b"x"


ASSEMBLER = "scripts/web/assemble.py"


def _another_commit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    assembler: bytes | None,
    *,
    in_history: bool = True,
) -> str:
    """A commit that differs from HEAD only in its assembler (it has none when ``assembler`` is
    None), made in a clone that shares this clone's objects, so this clone gains nothing. That
    clone becomes the assembler's root. The commit is in that clone's history, under a commit
    with HEAD's own tree that becomes its HEAD; with ``in_history`` false it is a child of HEAD
    that HEAD does not reach, as a commit merely fetched is (F-131)."""
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    clone = tmp_path / "clone"
    assemble._git("clone", "-q", "--shared", "--no-checkout", str(assemble.ROOT), str(clone))
    monkeypatch.setattr(assemble, "ROOT", clone)
    assemble._git("update-ref", "HEAD", head)
    assemble._git("read-tree", head)
    if assembler is None:
        assemble._git("update-index", "--force-remove", ASSEMBLER)
    else:
        blob = assemble._git("hash-object", "-w", "--stdin", data=assembler).decode().strip()
        assemble._git("update-index", "--cacheinfo", f"100644,{blob},{ASSEMBLER}")
    tree = assemble._git("write-tree").decode().strip()
    identity = ("-c", "user.name=synapse-test", "-c", "user.email=synapse-test")
    made = assemble._git(*identity, "commit-tree", tree, "-p", head, "-m", "planted")
    commit = made.decode().strip()
    if in_history:
        own = assemble._git("rev-parse", f"{head}^{{tree}}").decode().strip()
        top = assemble._git(*identity, "commit-tree", own, "-p", commit, "-m", "HEAD's tree")
        assemble._git("update-ref", "HEAD", top.decode().strip())
    return commit


def test_another_commit_s_site_is_built_by_that_commit_s_own_assembler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A commit's own rules decide its site: which files each page loads, and what its manifest
    says. So another commit's site built by this checkout's rules is not that commit's site. Main's
    assembler built F-108's commit with the lock left out of every group, which that commit's own
    page refuses (truth session 8, F-123, S8-M-92). Here the other commit's assembler marks its
    manifest, so the mark shows whose rules built the site."""
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    own = assemble._git("show", f"{head}:{ASSEMBLER}")
    line = b'    manifest["plant"] = plant\n'
    assert own.count(line) == 1
    marked = own.replace(line, b'    manifest["plant"] = "built-by-its-own-commit"\n')
    commit = _another_commit(tmp_path, monkeypatch, marked)
    assert assemble.main(["--out", str(tmp_path / "site"), "--commit", commit]) == 0
    manifest = json.loads((tmp_path / "site" / "manifest.json").read_bytes())
    assert (manifest["commit"], manifest["plant"]) == (commit, "built-by-its-own-commit")


def test_another_commit_s_assembler_failing_fails_the_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The other commit's assembler is what builds its site, so when it fails the command fails,
    with its exit status, and writes nothing."""
    commit = _another_commit(tmp_path, monkeypatch, b"raise SystemExit(3)\n")
    assert assemble.main(["--out", str(tmp_path / "site"), "--commit", commit]) == 3
    assert not (tmp_path / "site").exists()


def test_a_commit_without_an_assembler_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A commit with no assembler of its own has no rules to build its site by. It is refused by
    name, and none of its code is written out (truth session 8, F-128; reported by CodeRabbit on
    #170, where every other test kept an assembler in place)."""
    commit = _another_commit(tmp_path, monkeypatch, None)
    exported: list[str] = []
    monkeypatch.setattr(assemble, "export_own_code", lambda c, _into: exported.append(c))
    with pytest.raises(assemble.AssembleError, match=f"commit {commit} has no {ASSEMBLER}"):
        assemble.main(["--out", str(tmp_path / "site"), "--commit", commit])
    assert exported == []
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize("in_history", [True, False], ids=["in-head-s-history", "merely-fetched"])
def test_only_a_commit_of_head_s_history_has_its_assembler_run(
    in_history: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another commit's assembler is code, and it ran with the builder's rights for any commit this
    clone held, one merely fetched by name included (truth session 8, F-131; reported by
    CodeRabbit on #170). It runs only for a commit in HEAD's history, as verify_served runs a
    commit's verifier: any other is refused by name before any of its code is written out. The
    planted assembler leaves a mark when it runs, and the commit in HEAD's history shows that it
    does (the positive control)."""
    mark = tmp_path / "it-ran"
    where = str(mark)
    planted = f"open({where!r}, 'w').close()\n".encode()
    commit = _another_commit(tmp_path, monkeypatch, planted, in_history=in_history)
    real = assemble.export_own_code
    exported: list[str] = []

    def export(named: str, into: Path) -> None:
        exported.append(named)
        real(named, into)

    monkeypatch.setattr(assemble, "export_own_code", export)
    argv = ["--out", str(tmp_path / "site"), "--commit", commit]
    if in_history:
        assert assemble.main(argv) == 1
        assert (exported, mark.exists()) == ([commit], True)
        return
    with pytest.raises(assemble.AssembleError, match=f"commit {commit} is not in the history"):
        assemble.main(argv)
    assert (exported, mark.exists()) == ([], False)
    assert not (tmp_path / "site").exists()


def test_a_python_without_extraction_filters_is_refused_by_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Python's tarfile gained its extraction filters in 3.11.4, while ``pyproject.toml`` allowed
    3.11.0. Without them, writing out another commit's code, which the assembler and
    verify_served both do, raised a TypeError. It is refused by name, before any file is written
    (truth session 8, F-127; reported by CodeRabbit on #170)."""
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    monkeypatch.delattr(tarfile, "data_filter")
    into = tmp_path / "rules"
    into.mkdir()
    with pytest.raises(assemble.AssembleError, match=r"Python 3\.11\.4"):
        assemble.export_own_code(head, into)
    assert list(into.iterdir()) == []


def test_the_declared_python_has_extraction_filters() -> None:
    """The floor ``pyproject.toml`` declares is one whose tarfile can filter (F-127)."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    floor = re.fullmatch(r">=\s*(\d+)\.(\d+)(?:\.(\d+))?", project["requires-python"])
    assert floor is not None, project["requires-python"]
    assert tuple(int(part or 0) for part in floor.groups()) >= (3, 11, 4)


def test_head_s_site_is_built_by_this_checkout_in_this_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HEAD's site is built by this checkout's own assembler, in this process, as before: the
    loop that edits the assembler and rebuilds the test sites runs the edited code."""

    def elsewhere(*args: object) -> int:
        raise AssertionError(f"HEAD's site was built by another interpreter: {args}")

    monkeypatch.setattr(assemble, "_by_its_own_assembler", elsewhere, raising=False)
    head = assemble._git("rev-parse", "HEAD").decode().strip()
    assert assemble.main(["--out", str(tmp_path / "default")]) == 0
    assert assemble.main(["--out", str(tmp_path / "named"), "--commit", head]) == 0
    for name in ("default", "named"):
        manifest = json.loads((tmp_path / name / "manifest.json").read_bytes())
        assert manifest["commit"] == head
