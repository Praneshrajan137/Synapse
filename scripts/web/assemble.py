"""Assemble the static site from one commit, with the manifest that lets a page prove what it runs.

``python -m scripts.web.assemble --out DIR [--commit REV] [--vendor DIR] [--plant NAME]``
``python -m scripts.web.assemble --test-sites DIR [--vendor DIR]`` (the clean site and every plant)

The output, every repository byte taken from git's objects (never from a working tree):

* ``<out>/``: the files under ``web/`` at the commit, its tests and tooling left out;
* ``<out>/tokens.css``: ``design-system/color/dist/tokens.css`` (the chromatic tokens);
* ``<out>/repo/<path>``: every repository file a page loads;
* ``<out>/vendor/...``: the pinned third-party files (:mod:`scripts.web.vendor`);
* ``<out>/manifest.json``: for every repository file a page loads, its git blob id, SHA-256 and
  size; the entries of every git tree from the root to each such file; the commit object's bytes;
  for every vendor file, its SHA-256 and the SRI string the worker's fetches carry; and the blob id
  of every static file, for :mod:`scripts.web.verify_served`.

``web/engine/provenance.mjs`` recomputes each loaded file's blob id and SHA-256, every tree on its
path, the root tree and the commit id, refuses on any mismatch, and shows the commit and the
kernel's tree for a visitor to compare with GitHub or Software Heritage. This module computes the
same ids in Python and, for a clean build, refuses unless they equal git's own: the two
implementations check each other.

A commit's own rules decide its site: which files each page loads, and what its manifest says. So
a commit other than this checkout's HEAD is built by that commit's own assembler, exported from git
and run in a fresh isolated interpreter on this clone, as checking it out and running it would
(truth session 8, F-123: main's rules had built F-108's commit with the lock left out of every
group, a site that commit's own page refuses). HEAD's site is built here, by this checkout.
That assembler is code, so it runs only for a commit in the history checked out here (HEAD's):
a commit merely fetched by name is refused before any of its code is written out (F-131).

**Plants** (``--plant``, for tests only; nothing of them ships in a clean build):

* ``byte``: one byte of ``synapse_kernel/release/objective.py`` served changed, the manifest not;
* ``frozen``: that change with the manifest rebuilt to match, so only the sealed sums can tell;
* ``ulp``: ``synapse_web/parity.py`` moves every sampled cost up by one unit in the last place,
  the manifest rebuilt: the page computes, and parity must fail;
* ``reference``: one value of the native reference moved by one unit in the last place, the
  manifest rebuilt: the page computes, and the comparison must report that value;
* ``memory``: ``synapse_web/boot.py`` adds a name to a frozen module before the run-time check,
  the manifest rebuilt: the check must refuse.
* ``proof-part``: one raw part of the confirmatory attempt, SYNAPSE's cost on its first replicate
  one unit in the last place higher, the manifest rebuilt: the proof page must refuse the committed
  results as not that part's own, and render no file of the map;
* ``proof-map``: the committed ``MAP.md`` saying C1 fails on W, the manifest rebuilt: the proof
  page's rebuild must differ from that file, and from no other;
* ``proof-blind``: ``docs/truth/proof/sentences.json``, which the blind words' sums seal and which
  does not change by design, one byte longer, the manifest rebuilt: the page must refuse it by
  that list, as it shows the two files that do change by design (F-86).
* ``proof-signature``: ``synapse_web/proofmap.py`` names the round's signature with its last digit
  changed, the manifest rebuilt: the page's verifier must refuse it before the map is asked for;
* ``proof-seed``: world W's results record the bootstrap's seed one higher, the manifest rebuilt:
  the signature verifies, and the page must refuse the seeds it derives as different;
* ``proof-substituted``: ``synapse_web/proofmap.py`` reports the map recomputed from a signature
  other than the one the page verified, the manifest rebuilt: the page must refuse the map
  (F-119, CodeRabbit on #168: each of the page's own checks is shown failing on its plant);
* ``proof-signature-hex``: ``synapse_web/proofmap.py`` names the round's signature one digit
  short, so it is not hexadecimal bytes at all, the manifest rebuilt: the page must refuse it by
  name, not stop as if the check could not run (F-122, CodeRabbit on #168).
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

ROOT: Final[Path] = Path(__file__).resolve().parents[2]
#: The commit whose code this module is, when :func:`main` runs that commit's own assembler and sets
#: it; None when it runs from a checkout, whose HEAD it builds in this process (F-123).
OWN_COMMIT: str | None = None
#: Runs a commit's own assembler, exported by :func:`export_own_code`, on this clone.
_BY_ITS_OWN: Final[str] = """
import sys
from pathlib import Path

rules, clone, commit = sys.argv[1:4]
sys.path.insert(0, rules)
from scripts.web import assemble

assemble.ROOT = Path(clone)
assemble.OWN_COMMIT = commit
sys.argv = ["python -m scripts.web.assemble", *sys.argv[4:]]
raise SystemExit(assemble.main())
"""
DRY_RUN: Final[str] = "docs/truth/confirm/rehearsals/archive/46677876666"
#: The confirmatory run's commit (truth session 7, S7-M-37) and its kernel tree (truth session 8,
#: S8-M-06), shown on the page as claims a visitor checks elsewhere, never as the page's own proof.
CONFIRMATORY_COMMIT: Final[str] = "3c2756cab3ed4c5b9fc4541f0e71348d5121d978"
KERNEL: Final[str] = "synapse_kernel"
SEALED: Final[tuple[str, ...]] = (
    "docs/truth/sealed/SHA256SUMS-W",
    "docs/truth/sealed/SHA256SUMS-C",
    "docs/truth/sealed/SHA256SUMS-D1",
    "docs/truth/proof/SHA256SUMS-BLIND",
)
#: The repository Python outside the kernel that each group's worker can run:
#: ``synapse_web.boot``, which ``web/engine/worker.mjs`` runs first on every page, the page's own
#: entry modules, and every module those can import, deferred imports included. A page refuses to
#: boot when any file of its group is missing or differs, so a group holds no code its worker
#: cannot run: the parity page once depended on Play's (CodeRabbit on #166).
#: ``tests/web/test_groups.py`` holds each list equal to that import closure, both ways.
PYTHON: Final[dict[str, tuple[str, ...]]] = {
    "parity": (
        "scripts/kernel/__init__.py",
        "scripts/kernel/bench.py",
        "synapse_web/__init__.py",
        "synapse_web/boot.py",
        "synapse_web/frozen.py",
        "synapse_web/parity.py",
    ),
    # One group per page (truth session 8, F-97): Budget and Play once shared a group, so a file
    # only Play runs could stop Budget.
    "budget": (
        "synapse_web/__init__.py",
        "synapse_web/boot.py",
        "synapse_web/budget.py",
        "synapse_web/frozen.py",
    ),
    "play": (
        "synapse_contest/__init__.py",
        "synapse_contest/engine.py",
        "synapse_web/__init__.py",
        "synapse_web/boot.py",
        "synapse_web/frozen.py",
        "synapse_web/play.py",
    ),
    # synapse_beacon's initializer: the contest command verifies its round with it, in a deferred
    # import (S8-D-06). The page never runs that check, but the guard's rule counts every deferred
    # import as one the worker can run. The initializer imports only the standard library.
    "contest": (
        "synapse_beacon/__init__.py",
        "synapse_contest/__init__.py",
        "synapse_contest/engine.py",
        "synapse_contest/protocol.py",
        "synapse_contest/run.py",
        "synapse_contest/statistic.py",
        "synapse_contest/world.py",
        "synapse_web/__init__.py",
        "synapse_web/boot.py",
        "synapse_web/contest.py",
        "synapse_web/frozen.py",
        "synapse_web/jsondiff.py",
    ),
    # The map's rebuild runs the attempt's own code: the confirmatory runner and its outputs, the
    # challengers' runner (its parts' check hashes them), and the map's build, each listed in
    # freeze C's sums or the blind words' sums.
    "proof": (
        "scripts/challengers/__init__.py",
        "scripts/challengers/child.py",
        "scripts/challengers/isolate.py",
        "scripts/challengers/measure.py",
        "scripts/confirm/__init__.py",
        "scripts/confirm/outputs.py",
        "scripts/confirm/run.py",
        "scripts/proof_map/__init__.py",
        "scripts/proof_map/__main__.py",
        "scripts/proof_map/recompute.py",
        "scripts/proof_map/render.py",
        "scripts/proof_map/words.py",
        "synapse_beacon/__init__.py",
        "synapse_web/__init__.py",
        "synapse_web/boot.py",
        "synapse_web/frozen.py",
        "synapse_web/jsondiff.py",
        "synapse_web/proofmap.py",
    ),
}
#: Files under ``web/`` that build or test the site and are not served.
NOT_SERVED: Final[tuple[str, ...]] = (
    "web/tests/",
    "web/package.json",
    "web/package-lock.json",
    "web/playwright.config.mjs",
    "web/vendor.lock.json",
)
PLANTS: Final[tuple[str, ...]] = (
    "byte",
    "frozen",
    "ulp",
    "reference",
    "memory",
    "vendor",
    "vendor-manifest",
    "vendor-both",
    "lock-unloaded",
    "anchors",
    "groups-outside",
    "contest-reference",
    "contest-computation",
    "contest-statistic",
    "verifier",
    "noble",
    "noble-hashes",
    "blind-unloaded",
    "verifier-unloaded",
    "proof-part",
    "proof-map",
    "proof-blind",
    "proof-signature",
    "proof-seed",
    "proof-substituted",
    "proof-signature-hex",
    "stall",
)
#: The third-party pins; a build reads them from the commit it builds, never the working tree.
LOCK_PATH: Final[str] = "web/vendor.lock.json"
#: A key the ``vendor-manifest`` plant adds to the served manifest's vendor mapping.
PLANTED_WHEEL: Final[str] = "vendor/wheels/numpy-0.0.0-planted.whl"
#: Paths the ``groups-outside`` plant adds to every served group. Each resolves outside ``repo/``,
#: in one of the three spellings a URL parser normalises: "..", a backslash, a percent-encoded "..".
OUTSIDE_REPO: Final[tuple[str, ...]] = (
    "../planted-outside-1",
    "..\\planted-outside-2",
    "%2e%2e/planted-outside-3",
)
#: The contest rehearsal's round and its native reference (truth session 8, stage E).
CONTEST_ROUND: Final[str] = "tests/beacon/fixtures/quicknet-round-34052212.json"
CONTEST_REFERENCE: Final[str] = "web/contest/native.json"
VERIFIER: Final[str] = "scripts/beacon/confirm_core.mjs"
#: The blind words' sums, which seal the verifier (stamped in Bitcoin before the confirmatory run).
BLIND_SUMS: Final[str] = "docs/truth/proof/SHA256SUMS-BLIND"
#: What the confirmatory map is drawn from: the attempt's parts, results and checker's report
#: (truth session 8, G). A build reads the inputs from the commit it builds.
MAP_INPUTS: Final[str] = "docs/truth/proof/map-inputs.json"
MAP_OUT: Final[str] = "docs/truth/proof/map"
#: The attempt's part the ``proof-part`` plant changes, and the map file ``proof-map`` changes.
ATTEMPT_PART: Final[str] = "docs/truth/confirm/archive/48728451916/parts/part-W-L-0of10.json.gz"
MAP_FILE: Final[str] = f"{MAP_OUT}/MAP.md"
#: World W's committed results, whose bootstrap seed the ``proof-seed`` plant changes.
ATTEMPT_RESULTS_W: Final[str] = (
    "docs/truth/confirm/archive/48728451916/results/8d6ae8ff07eee40ccbfe75eddd348ce4-W.json"
)
#: The proof page's mirror of the map's build, which two plants change (F-119).
PROOFMAP: Final[str] = "synapse_web/proofmap.py"


class AssembleError(RuntimeError):
    """The commit cannot be assembled, or the ids computed here are not git's."""


def _git(*args: str, data: bytes | None = None) -> bytes:
    done = subprocess.run(
        ["git", "-C", str(ROOT), *args], input=data, capture_output=True, check=False
    )
    if done.returncode != 0:
        raise AssembleError(f"git {' '.join(args)}: {done.stderr.decode(errors='replace')}")
    return done.stdout


def _sha1(data: bytes) -> str:
    return hashlib.sha1(data, usedforsecurity=False).hexdigest()


def blob_id(data: bytes) -> str:
    """Git's id of a blob: SHA-1 of ``blob <size>\\0`` and the bytes."""
    return _sha1(b"blob %d\x00" % len(data) + data)


def tree_id(entries: Iterable[tuple[str, str, str]]) -> str:
    """Git's id of a tree from its ``(mode, name, id)`` entries, in git's stored order."""
    body = b"".join(
        f"{mode} {name}".encode() + b"\x00" + bytes.fromhex(oid) for mode, name, oid in entries
    )
    return _sha1(b"tree %d\x00" % len(body) + body)


def commit_id(obj: bytes) -> str:
    """Git's id of a commit from the commit object's bytes."""
    return _sha1(b"commit %d\x00" % len(obj) + obj)


@dataclass(frozen=True)
class Entry:
    mode: str
    kind: str
    oid: str
    name: str


def ls_tree(rev: str, path: str = "") -> list[Entry]:
    """One tree's entries, in git's stored order, modes as git stores them (``40000`` for trees)."""
    target = f"{rev}:{path}" if path else rev
    out: list[Entry] = []
    for record in _git("ls-tree", "-z", target).split(b"\x00"):
        if not record:
            continue
        meta, name = record.split(b"\t", 1)
        mode, kind, oid = meta.decode().split(" ")
        out.append(Entry(mode.lstrip("0") or "0", kind, oid, name.decode("utf-8")))
    return out


def ls_files(rev: str, path: str) -> list[str]:
    """Every file under ``path`` at ``rev``, as repository paths."""
    out = _git("ls-tree", "-r", "-z", "--name-only", rev, "--", path)
    return sorted(p.decode("utf-8") for p in out.split(b"\x00") if p)


def read_blobs(rev: str, paths: Iterable[str]) -> dict[str, bytes]:
    """Each path's bytes at ``rev``, as git stores them, in one ``git cat-file --batch``."""
    names = sorted(set(paths))
    request = "".join(f"{rev}:{name}\n" for name in names).encode("utf-8")
    raw = _git("cat-file", "--batch", data=request)
    out: dict[str, bytes] = {}
    at = 0
    for name in names:
        newline = raw.index(b"\n", at)
        header = raw[at:newline].decode()
        if header.endswith("missing"):
            raise AssembleError(f"{name} is not in {rev}")
        size = int(header.split(" ")[2])
        out[name] = raw[newline + 1 : newline + 1 + size]
        at = newline + 1 + size + 1
    return out


def _sums_paths(blobs: Mapping[str, bytes], sums: str) -> list[str]:
    out = []
    for line in blobs[sums].decode("utf-8").splitlines():
        if line.strip():
            out.append(line.split(maxsplit=1)[1].lstrip("*").strip())
    return out


def page_groups(rev: str) -> dict[str, list[str]]:
    """The repository files each page loads.

    ``parity`` loads every file of the kernel's tree, so that tree's id is checked by content, not
    taken on trust; the Python its worker runs (:data:`PYTHON`); every file freeze W and deviation 1
    list, which the run-time checks read; the sealed sums; and the dry run's committed parts and
    results. Every page loads the lock, whose pins its worker fetches the third-party files by.
    """
    sealed = read_blobs(rev, SEALED)
    parity = {
        *ls_files(rev, KERNEL),
        *PYTHON["parity"],
        *_sums_paths(sealed, "docs/truth/sealed/SHA256SUMS-W"),
        *_sums_paths(sealed, "docs/truth/sealed/SHA256SUMS-D1"),
        *SEALED,
        "docs/truth/composition/params-W.json",
        "docs/truth/composition/params-W-d1.json",
        "docs/truth/world/incumbent-report.json",
        "docs/truth/world/incumbent-report-d1.json",
        *ls_files(rev, f"{DRY_RUN}/parts"),
        f"{DRY_RUN}/results/dry-run-W.json",
        f"{DRY_RUN}/results/dry-run-W-d1.json",
        "web/parity/native.json",
    }
    # What running the store needs (stage C's budget, Play and the contest): W's world, its
    # tables, the composition's parameters, and the files freeze W's run-time check reads. The
    # kernel's whole tree is loaded here too, so its id is checked by content on these pages too.
    running = {
        *ls_files(rev, KERNEL),
        *_sums_paths(sealed, "docs/truth/sealed/SHA256SUMS-W"),
        "docs/truth/sealed/SHA256SUMS-W",
        "docs/truth/sealed/SHA256SUMS-C",
        "docs/truth/composition/params-W.json",
        "docs/truth/world/incumbent-report.json",
    }
    budget = {*running, *PYTHON["budget"]}
    play = {*running, *PYTHON["play"]}
    # The contest rehearsal: what running the store needs, the contest's own Python, the beacon
    # verifier and the blind words' sums that seal it (stamped in Bitcoin before the confirmatory
    # run), the round and the reference.
    contest = {
        *running,
        *PYTHON["contest"],
        VERIFIER,
        "docs/truth/proof/SHA256SUMS-BLIND",
        CONTEST_ROUND,
        CONTEST_REFERENCE,
    }
    # The confirmatory attempt's map, rebuilt in the browser (truth session 8, G): what the map's
    # build reads, measured with an audit hook on open (S8-M-36) and held to it by
    # tests/web/test_proofmap.py. The challengers' folders are whole: the runner's check of the
    # parts hashes every source file in them (scripts.challengers.measure.code_digest), so a file
    # left out would change the digest. The boot checks read the kernel's tree and freeze W's
    # files, as on every page; deviation 1's listed files are hashed by its run-time check. The
    # page verifies the round's signature with the stamped verifier, as the contest page does.
    inputs = json.loads(read_blobs(rev, [MAP_INPUTS])[MAP_INPUTS])
    attempt = {
        *ls_files(rev, str(inputs["parts"])),
        *ls_files(rev, str(inputs["results"])),
        str(inputs["report"]),
        # Sealed in the blind words' sums before the round; the page binds the inputs to it (F-86).
        f"docs/truth/confirm/attempts/{inputs['nonce']}.json",
    }
    proof = {
        *ls_files(rev, KERNEL),
        *PYTHON["proof"],
        *ls_files(rev, "scripts/proof_map"),
        *ls_files(rev, "scripts/confirm"),
        *ls_files(rev, "scripts/challengers"),
        *_sums_paths(sealed, "docs/truth/sealed/SHA256SUMS-W"),
        *_sums_paths(sealed, "docs/truth/sealed/SHA256SUMS-D1"),
        *SEALED,
        *(
            f"docs/truth/composition/{name}-{world}.json"
            for name in ("dry-run", "params")
            for world in ("W", "W-d1")
        ),
        "docs/truth/composition/power.json",
        "docs/truth/world/incumbent-report.json",
        "docs/truth/world/incumbent-report-d1.json",
        MAP_INPUTS,
        "docs/truth/proof/sentences.json",
        "docs/truth/proof/PROOF.template.md",
        *ls_files(rev, MAP_OUT),
        *attempt,
        VERIFIER,
    }
    groups = {
        "parity": parity,
        "budget": budget,
        "play": play,
        "contest": contest,
        "proof": proof,
    }
    # Every page's worker takes the third-party files' paths and SRI hashes from the lock, so every
    # page loads it, as a repository file it checks: the served manifest's own list of them binds
    # nothing (truth session 8, F-108).
    return {name: sorted({*paths, LOCK_PATH}) for name, paths in groups.items()}


def _sri(data: bytes) -> str:
    return "sha256-" + base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")


def lock_vendor_mapping(lock: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The manifest's ``vendor`` mapping that a lock implies: each served path with its SHA-256,
    size, SRI hash, source and version. A build writes exactly this when every file is the
    pinned bytes; ``verify_served`` expects exactly this, and so does every page, which computes
    it from the lock it checks (``web/engine/provenance.mjs``, truth session 8, F-108)."""
    out: dict[str, dict[str, Any]] = {}
    for source in lock["sources"]:
        for served, spec in source["files"].items():
            digest = bytes.fromhex(str(spec["sha256"]))
            out[served] = {
                "sha256": spec["sha256"],
                "size": spec["size"],
                "sri": "sha256-" + base64.b64encode(digest).decode("ascii"),
                "source": source["name"],
                "version": source["version"],
            }
    return out


def build_manifest(
    rev: str, commit: str, files: Mapping[str, bytes], groups: Mapping[str, list[str]]
) -> dict[str, Any]:
    """The provenance of ``files`` (repository path to bytes), computed from their bytes.

    Each tree on a file's path is taken from git and its entries for the files and trees changed in
    ``files`` are replaced by the ids their new bytes give, bottom up; the commit object's ``tree``
    line follows. So a clean build gives git's ids, and a planted one gives the ids a page would
    compute from what it is served.
    """
    dirs = {""}
    for path in files:
        parts = path.split("/")[:-1]
        dirs.update("/".join(parts[: i + 1]) for i in range(len(parts)))
    trees: dict[str, list[list[str]]] = {}
    for directory in sorted(dirs, key=lambda d: (-d.count("/") if d else 1, d)):
        trees[directory] = [[e.mode, e.name, e.oid] for e in ls_tree(rev, directory)]
    ids = {path: blob_id(data) for path, data in files.items()}
    # Bottom up: replace each file's and each child tree's entry with the id computed here.
    for directory in sorted(dirs, key=lambda d: d.count("/") + (1 if d else 0), reverse=True):
        prefix = f"{directory}/" if directory else ""
        for entry in trees[directory]:
            child = prefix + entry[1]
            if child in ids:
                entry[2] = ids[child]
            elif child in trees:
                entry[2] = tree_id((m, n, o) for m, n, o in trees[child])
    root = tree_id((m, n, o) for m, n, o in trees[""])
    original = _git("cat-file", "commit", commit)
    first, rest = original.split(b"\n", 1)
    if not first.startswith(b"tree "):
        raise AssembleError("a commit object begins with its tree")
    obj = b"tree " + root.encode() + b"\n" + rest
    return {
        "format": 1,
        "commit": commit_id(obj),
        "commit_object": base64.b64encode(obj).decode("ascii"),
        "trees": trees,
        "files": {
            path: {
                "blob": ids[path],
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
            }
            for path, data in sorted(files.items())
        },
        "groups": {name: sorted(paths) for name, paths in groups.items()},
        "anchors": {
            "kernel": KERNEL,
            "confirmatory_commit": CONFIRMATORY_COMMIT,
            "sealed": list(SEALED),
        },
    }


def _replace_once(data: bytes, old: bytes, new: bytes, where: str) -> bytes:
    if data.count(old) != 1:
        raise AssembleError(f"plant: {old!r} occurs {data.count(old)} times in {where}, not once")
    return data.replace(old, new)


#: Plants that change a repository file before the manifest is built (the manifest then agrees).
def _repack(target: Path) -> None:
    """``target`` repacked in place by scripts/web/repack.py, run isolated (``python -I``), as every
    script that reads a downloaded archive is run here."""
    helper = Path(__file__).with_name("repack.py")
    subprocess.run([sys.executable, "-I", str(helper), str(target), str(target)], check=True)


def _plant_contest_digest(data: bytes) -> bytes:
    """Day 3's digest in the contest reference, its last hex digit changed."""
    digest = json.loads(data)["days"][3]["digest"]
    changed = digest[:-1] + ("0" if digest[-1] != "0" else "1")
    return _replace_once(
        data, f'"digest":"{digest}"'.encode(), f'"digest":"{changed}"'.encode(), CONTEST_REFERENCE
    )


def _plant_contest_statistic(data: bytes) -> bytes:
    """The contest reference's statistic, the upper end of its interval one unit in the last place
    higher. The days are untouched, so the page must find the statistic, and only it, different."""
    high = json.loads(data)["statistic"]["high"]
    if not isinstance(high, float) or not 0.0 < high < float("inf"):
        raise AssembleError(f"plant: the reference's upper end {high!r} is not a positive float")
    # For a positive finite double, the next larger one is the next bit pattern.
    (bits,) = struct.unpack("<Q", struct.pack("<d", high))
    (changed,) = struct.unpack("<d", struct.pack("<Q", bits + 1))
    return _replace_once(
        data, f'"high":{high!r}'.encode(), f'"high":{changed!r}'.encode(), CONTEST_REFERENCE
    )


def _plant_proof_part(data: bytes) -> bytes:
    """The attempt's part, SYNAPSE's cost on the part's first replicate one unit in the last place
    higher, recompressed. Nothing else in the part changes, so the committed results beside it are
    no longer its own: they differ from it at that cost."""
    raw = gzip.decompress(data)
    cost = json.loads(raw)["rows"]["L"][0]["synapse"]["cost"]
    if not isinstance(cost, float) or not 0.0 < cost < float("inf"):
        raise AssembleError(f"plant: the part's first cost {cost!r} is not a positive float")
    # For a positive finite double, the next larger one is the next bit pattern.
    (bits,) = struct.unpack("<Q", struct.pack("<d", cost))
    (changed,) = struct.unpack("<d", struct.pack("<Q", bits + 1))
    old = f'"synapse":{{"cell":"L","cost":{cost!r},'.encode()
    new = f'"synapse":{{"cell":"L","cost":{changed!r},'.encode()
    return gzip.compress(_replace_once(raw, old, new, ATTEMPT_PART), mtime=0)


def _plant_proof_seed(data: bytes) -> bytes:
    """World W's results, the bootstrap's seed as the run recorded it one higher. The signature is
    untouched, so the page must find the seed it derives from it different from this one."""
    seed = json.loads(data)["analysis"]["seed"]
    if type(seed) is not int or seed <= 0:
        raise AssembleError(
            f"plant: the results' bootstrap seed {seed!r} is not a positive integer"
        )
    return _replace_once(
        data, f'"seed":{seed}'.encode(), f'"seed":{seed + 1}'.encode(), ATTEMPT_RESULTS_W
    )


CONSISTENT_PLANTS: Final[dict[str, tuple[str, Callable[[bytes], bytes]]]] = {
    "frozen": (
        "synapse_kernel/release/objective.py",
        lambda d: d + b"# planted\n",
    ),
    "ulp": (
        "synapse_web/parity.py",
        lambda d: _replace_once(
            d,
            b'"cost": replicate_costs(world, outcome)[0],',
            b'"cost": float(np.nextafter(replicate_costs(world, outcome)[0], np.inf)),',
            "synapse_web/parity.py",
        ),
    ),
    "reference": (
        "web/parity/native.json",
        lambda d: _replace_once(
            d,
            b'"z_world":"-0x1.38cff4a42ac37p-2"',
            b'"z_world":"-0x1.38cff4a42ac38p-2"',
            "web/parity/native.json",
        ),
    ),
    "memory": (
        "synapse_web/boot.py",
        lambda d: _replace_once(
            d,
            b"    files = frozen.assert_frozen()\n",
            b"    from synapse_kernel.release import objective as _planted\n"
            b"\n"
            b"    _planted.planted_binding = 1  # type: ignore[attr-defined]\n"
            b"    files = frozen.assert_frozen()\n",
            "synapse_web/boot.py",
        ),
    ),
    "contest-reference": (CONTEST_REFERENCE, _plant_contest_digest),
    "contest-statistic": (CONTEST_REFERENCE, _plant_contest_statistic),
    # The computation changed, not the reference: every day's cost one unit in the last place
    # higher, so the first day differs and, through the chain, every later one (P7).
    "contest-computation": (
        "synapse_contest/run.py",
        lambda d: _replace_once(
            d,
            b"    return math.fsum(float(v) for v in per_item)\n",
            b"    return float(np.nextafter(math.fsum(float(v) for v in per_item), np.inf))\n",
            "synapse_contest/run.py",
        ),
    ),
    "proof-part": (ATTEMPT_PART, _plant_proof_part),
    "proof-map": (
        MAP_FILE,
        lambda d: _replace_once(d, b"C1 holds on W:", b"C1 fails on W:", MAP_FILE),
    ),
    "proof-blind": ("docs/truth/proof/sentences.json", lambda d: d + b"\n"),
    # The page's own three checks (F-119): the signature, the seeds, the signature the map used.
    "proof-signature": (
        PROOFMAP,
        lambda d: _replace_once(
            d,
            b'        "signature": signatures.pop(),\n',
            b'        "signature": (lambda s: s[:-1] + ("1" if s[-1] == "0" else "0"))(\n'
            b"            signatures.pop()\n"
            b"        ),\n",
            PROOFMAP,
        ),
    ),
    "proof-seed": (ATTEMPT_RESULTS_W, _plant_proof_seed),
    "proof-substituted": (
        PROOFMAP,
        lambda d: _replace_once(
            d,
            b"    return out, substituted\n",
            b'    return out, {**substituted, "signature": "00" * 48}\n',
            PROOFMAP,
        ),
    ),
    # A signature that is not hexadecimal bytes at all, which decoding refuses (F-122).
    "proof-signature-hex": (
        PROOFMAP,
        lambda d: _replace_once(
            d,
            b'        "signature": signatures.pop(),\n',
            b'        "signature": signatures.pop()[:-1],\n',
            PROOFMAP,
        ),
    ),
}


def assemble(
    out: Path,
    rev: str = "HEAD",
    vendor_dir: Path | None = None,
    plant: str | None = None,
) -> dict[str, Any]:
    """Write the site for ``rev`` to ``out``; return its manifest.

    Raises:
        AssembleError: A clean build's ids are not git's, or a plant cannot apply.
    """
    if plant is not None and plant not in PLANTS:
        raise AssembleError(f"unknown plant {plant!r}; the plants are {PLANTS}")
    commit = _git("rev-parse", f"{rev}^{{commit}}").decode().strip()
    groups = page_groups(commit)
    loaded = sorted({path for paths in groups.values() for path in paths})
    files = read_blobs(commit, loaded)
    if plant in CONSISTENT_PLANTS:
        path, change = CONSISTENT_PLANTS[plant]
        files[path] = change(files[path])
    manifest = build_manifest(commit, commit, files, groups)
    if plant in (
        None,
        "byte",
        "vendor",
        "vendor-manifest",
        "vendor-both",
        "lock-unloaded",
        "anchors",
        "groups-outside",
        "verifier",
        "noble",
        "noble-hashes",
        "blind-unloaded",
        "verifier-unloaded",
    ):
        real_tree = _git("rev-parse", f"{commit}^{{tree}}").decode().strip()
        computed = manifest["trees"]
        root = tree_id((m, n, o) for m, n, o in computed[""])
        if root != real_tree or manifest["commit"] != commit:
            raise AssembleError(f"computed tree {root} / commit {manifest['commit']} are not git's")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    static_paths = [
        p for p in ls_files(commit, "web") if not any(p.startswith(n) for n in NOT_SERVED)
    ]
    static = read_blobs(commit, [*static_paths, "design-system/color/dist/tokens.css"])
    served_static: dict[str, dict[str, Any]] = {}
    for path, data in static.items():
        target = out / (path.removeprefix("web/") if path.startswith("web/") else "tokens.css")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        served_static[target.relative_to(out).as_posix()] = {
            "blob": blob_id(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "source": path,
        }
    for path, data in files.items():
        target = out / "repo" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    vendor_entries: dict[str, dict[str, Any]] = {}
    if vendor_dir is not None:
        from scripts.web.vendor import parse_lock

        lock = parse_lock(read_blobs(commit, [LOCK_PATH])[LOCK_PATH])
        for source in lock["sources"]:
            for served, spec in source["files"].items():
                data = (vendor_dir / served).read_bytes()
                if hashlib.sha256(data).hexdigest() != spec["sha256"]:
                    raise AssembleError(f"{served} in {vendor_dir} is not the pinned bytes")
                target = out / served
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                vendor_entries[served] = {
                    "sha256": spec["sha256"],
                    "size": spec["size"],
                    "sri": _sri(data),
                    "source": source["name"],
                    "version": source["version"],
                }
    if plant == "vendor-manifest":
        # The served mapping alone changed: an unpinned wheel listed beside the pinned one. The
        # page refuses it by the lock it checks (truth session 8, F-108), and verify_served by the
        # lock at the commit (#163).
        if not vendor_entries:
            raise AssembleError("the vendor-manifest plant needs the vendor files")
        pinned = next(p for p in vendor_entries if p.startswith("vendor/wheels/numpy-"))
        vendor_entries[PLANTED_WHEEL] = dict(vendor_entries[pinned])
    if plant == "vendor-both":
        # The served NumPy wheel repacked, as the vendor plant repacks it, and its entry in the
        # served manifest changed to match the new bytes. A worker that fetched with the served
        # entry's SRI hash would accept it under the commit's own id: only one that takes its pins
        # from the lock it has checked can refuse it (truth session 8, F-108).
        if not vendor_entries:
            raise AssembleError("the vendor-both plant needs the vendor files")
        pinned = next(p for p in vendor_entries if p.startswith("vendor/wheels/numpy-"))
        _repack(out / pinned)
        repacked = (out / pinned).read_bytes()
        vendor_entries[pinned] = {
            **vendor_entries[pinned],
            "sha256": hashlib.sha256(repacked).hexdigest(),
            "size": len(repacked),
            "sri": _sri(repacked),
        }
    if plant in ("blind-unloaded", "verifier-unloaded", "lock-unloaded"):
        # The served manifest's groups without the blind words' sums, without the beacon verifier
        # they seal, or without the lock the third-party pins come from, everything else as built.
        # The files the groups still list are the commit's, so they pass the blob, tree and commit
        # checks: only a page that requires the file itself can see that it went unread (truth
        # session 8, F-99 and F-108).
        left_out = {
            "blind-unloaded": BLIND_SUMS,
            "verifier-unloaded": VERIFIER,
            "lock-unloaded": LOCK_PATH,
        }[plant]
        for name, paths in manifest["groups"].items():
            manifest["groups"][name] = [path for path in paths if path != left_out]
    if plant == "groups-outside":
        # The served groups list paths that resolve outside repo/, its files and ids as built. A
        # worker that allowed its group's paths unchecked would fetch each before any check
        # refused it: a request outside the boundary the page promises (CodeRabbit on #169).
        for name, paths in manifest["groups"].items():
            manifest["groups"][name] = [*paths, *OUTSIDE_REPO]
    if plant == "anchors":
        # The served manifest's anchors changed, its files and ids as built: another loaded folder
        # named as the kernel's, and the build's own commit as the confirmatory one. A page that
        # showed what the manifest names would show that folder's tree id as the kernel's (truth
        # session 8, F-108's class).
        manifest["anchors"] = {
            **manifest["anchors"],
            "kernel": "synapse_web",
            "confirmatory_commit": commit,
        }
    manifest["vendor"] = vendor_entries
    manifest["static"] = served_static
    manifest["plant"] = plant
    (out / "manifest.json").write_bytes(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    )
    if plant == "byte":
        # One byte changed and the size kept, so the blob id refuses it, not the size check
        # (truth session 8, P7: appended bytes had tripped only the size check).
        target = out / "repo" / "synapse_kernel" / "release" / "objective.py"
        flipped = bytearray(target.read_bytes())
        flipped[flipped.index(b"objective")] ^= 0x01
        target.write_bytes(bytes(flipped))
    if plant == "vendor":
        # The served NumPy wheel repacked: the same files, a valid wheel, other bytes. Only the
        # SRI hash the worker fetches it with can refuse it, so the refusal shows that check
        # (F-77; truth session 8, P7: a flipped byte also broke the zip, which hid the cause).
        # The archive is read by scripts/web/repack.py in an isolated interpreter (python -I),
        # as every script that reads a downloaded archive is run here.
        (target,) = (out / "vendor" / "wheels").glob("numpy-*.whl")
        _repack(target)
    if plant == "noble":
        # One byte of a noble module the contest page imports, its size kept: the worker fetches
        # each such module with its SRI hash and must refuse this one by name (P7).
        target = out / "vendor" / "noble-curves" / "abstract" / "der.js"
        flipped = bytearray(target.read_bytes())
        flipped[flipped.index(b"export")] ^= 0x01
        target.write_bytes(bytes(flipped))
    if plant == "noble-hashes":
        # noble's SHA-256, which the contest page uses itself, changed so that running it leaves a
        # mark, its size kept: the opening line of its first comment becomes a statement. The
        # worker runs it unchecked, as the engine's own code (checked from outside by
        # verify_served); the page must never run it. The worker refuses it by name before the
        # page imports it (truth session 8, F-98).
        target = out / "vendor" / "noble-hashes" / "sha2.js"
        data = target.read_bytes()
        end = data.index(b"\n", data.index(b"\n") + 1) + 1
        mark = b"globalThis.synapsePlantedSha2 = true; /**"
        if not data.startswith(b"/**\n") or len(mark) >= end:
            raise AssembleError("noble's sha2.js no longer opens as the noble-hashes plant expects")
        target.write_bytes(mark + b" " * (end - 1 - len(mark)) + b"\n" + data[end:])
    if plant == "verifier":
        # The served verifier no longer matches the manifest, the sealed sums or the import map's
        # integrity: the engine must refuse it, and the browser must refuse to import it.
        target = out / "repo" / VERIFIER
        target.write_bytes(target.read_bytes() + b"// planted\n")
    if plant == "stall":
        # The engine stalls after its check, where WebKit's did once on CI (truth session 8, F-111):
        # Pyodide never finishes starting, and no error is raised. Every page must say it is still
        # waiting, not wait in silence.
        target = out / "engine" / "worker.mjs"
        start = b"pyodide = await loadPyodide({ indexURL: new URL('vendor/pyodide/', SITE).href });"
        data = target.read_bytes()
        if data.count(start) != 1:
            raise AssembleError("the worker no longer starts Pyodide as the stall plant expects")
        target.write_bytes(
            data.replace(start, b"pyodide = await new Promise(() => {}); // planted: a stall")
        )
    return manifest


def export_own_code(commit: str, into: Path) -> None:
    """Write ``commit``'s own ``scripts/web`` under ``into``, from git's objects: the code that
    builds and judges that commit's site by its own rules (F-120, F-123).

    Python's tarfile gained the extraction filters this needs in 3.11.4 (PEP 706). An older one
    has no ``filter`` argument and would raise a TypeError, so it is refused by name instead,
    before anything is written (F-127)."""
    if not hasattr(tarfile, "data_filter"):
        raise AssembleError(
            "this Python's tarfile has no extraction filters, which came in Python 3.11.4: use"
            " Python 3.11.4 or later to build or check another commit's site"
        )
    archive = _git("archive", "--format=tar", commit, "scripts/web")
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(into, filter="data")


def _commit_of(rev: str) -> str:
    return _git("rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}").decode().strip()


def _by_its_own_assembler(commit: str, argv: list[str]) -> int:
    """Build ``commit``'s site with that commit's own assembler and arguments, in a fresh isolated
    interpreter on this clone, and return its exit status: its own command line judges them.

    That assembler is code, so it runs only for a commit in the history checked out here
    (HEAD's), which whoever builds already runs, as :mod:`scripts.web.verify_served` runs a
    commit's verifier: a commit merely fetched, a fork's included, is refused by name before any
    of its code is written out (truth session 8, F-131; reported by CodeRabbit on #170)."""
    try:
        _git("merge-base", "--is-ancestor", commit, "HEAD")
    except AssembleError:
        raise AssembleError(
            f"commit {commit} is not in the history checked out here (HEAD's): its assembler"
            " is code, and runs only from history you already run. Check out a branch that"
            " holds it, such as main"
        ) from None
    try:
        _git("cat-file", "-e", f"{commit}:scripts/web/assemble.py")
    except AssembleError:
        raise AssembleError(
            f"commit {commit} has no scripts/web/assemble.py to build with"
        ) from None
    with tempfile.TemporaryDirectory(prefix="synapse-assemble-") as rules:
        export_own_code(commit, Path(rules))
        command = [*argv, "--commit", commit]
        done = subprocess.run(
            [sys.executable, "-I", "-c", _BY_ITS_OWN, rules, str(ROOT), commit, *command],
            check=False,
        )
    return done.returncode


def main(argv: list[str] | None = None) -> int:
    given = sys.argv[1:] if argv is None else list(argv)
    named = argparse.ArgumentParser(add_help=False)
    named.add_argument("--commit", default="HEAD")
    commit = _commit_of(named.parse_known_args(given)[0].commit)
    if commit != (OWN_COMMIT or _commit_of("HEAD")):
        return _by_its_own_assembler(commit, given)
    parser = argparse.ArgumentParser(prog="python -m scripts.web.assemble")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--out", type=Path, help="write one site here")
    target.add_argument("--test-sites", type=Path, help="write the clean site and every plant here")
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--vendor", type=Path, default=None, help="scripts.web.vendor's --out")
    parser.add_argument("--plant", choices=PLANTS, default=None)
    args = parser.parse_args(given)
    summary: dict[str, Any] = {}
    if args.out is not None:
        manifest = assemble(args.out, args.commit, args.vendor, args.plant)
        summary[str(args.out)] = manifest["commit"]
    else:
        for name in (None, *PLANTS):
            folder = args.test_sites / ("clean" if name is None else f"plant-{name}")
            manifest = assemble(folder, args.commit, args.vendor, name)
            summary[folder.name] = manifest["commit"]
    print(json.dumps(summary, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
