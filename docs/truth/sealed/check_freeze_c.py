"""Check freeze C against itself: python -I docs/truth/sealed/check_freeze_c.py

Standard library only, and no git, so anyone can run it anywhere on a copy of the repository. Run it
isolated (``-I``), so that no file beside it, nor the working directory, can stand in for a module
it imports.

Freeze C (PREREG-1 section 5, truth session 6) fixes these before the confirmatory round:
- SYNAPSE's composition, its named components and its trust map;
- ``s_c`` and ``n_c``;
- the analysis code and the numpy version.

This script refuses on any disagreement, in two groups.

**1. The files.**
- Every file listed in ``SHA256SUMS-C`` exists and has the digest recorded there, read as git stores
  it (CRLF read as LF). No listed name is absolute or climbs out of the repository.
- The list includes ``SHA256SUMS``, ``SHA256SUMS-W`` and ``SHA256SUMS-D1``, so freeze C is
  chained to PREREG-1's seal, to freeze W and to deviation 1. Every file those sums list is
  re-hashed by its own sums file's rule, and then each earlier seal's own checker runs, isolated.
  So a run that checks freeze C before asking for the round also checks the frozen world and the
  incumbent's tables.
- The frozen code trees hold no file and no link that the list does not name.
- Nothing unfrozen can stand in for the run's code:
  - no ``scripts/__init__``;
  - no package or extension module beside a frozen module;
  - no hash-based bytecode under the run's packages. CPython loads it without reading the source,
    or on a hash anyone can compute;
  - no timestamp bytecode that this interpreter would load in place of a frozen source and whose
    code differs from that source's own;
  - no root-level module that a run started at the root would import in place of one it needs.
    That covers the standard library, the third-party packages the run imports (measured) and
    the run's own packages. ``scripts`` has no ``__init__``, so a ``scripts.py`` would win.
- This interpreter's environment does not hold the repository. The runner treats a module under the
  environment as the environment's own, so an environment that held the repository would hide the
  repository from the runner's module audit.
- ``SHA256SUMS-C.ots``, the OpenTimestamps proof, is a proof of these very sums.

**2. Each item of PREREG-1 section 5**, ticked against the frozen files themselves:
- the composition, its named components and its trust map, stated alike in the parameters, the trust
  records and ``freeze-c.json``;
- the kappa tables of the parameters, equal to their records, whose evaluation counts are published
  and consistent;
- fitted on exploratory seeds only: every record's seeds lie where its role allows;
- every look at D2 published;
- ``s_c`` and ``n_c``, recomputed from the published deltas by section 6's rule;
- the analysis code, with its pinned bootstrap stream;
- the numpy version, as stated and as the runner enforces it;
- the interpreter, CPython 3.11, as stated and as the dry run recorded it (the runner records it and
  does not refuse another);
- the round and its time, recomputed from the beacon's genesis and period;
- the runner and its constants;
- the challenger code that the dry run ran, recomputed;
- the dry run itself, run on GitHub's runners;
- the tests that define a defect (section 5: "a failure of a test committed before freeze C").

Exit 0 when everything agrees, 1 otherwise. A later change to a frozen file or choice is a deviation
(``DEVIATIONS.md``, PREREG-1 section 11).
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import marshal
import math
import os
import re
import subprocess
import sys
import sysconfig
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CELLS = ("N", "L", "S1", "S2", "S3")
WORLDS = ("W", "W-d1")
ROUND = 34714612
ROUND_TIME = "2026-12-11T00:00:00Z"
GENESIS = 1692803367
PERIOD = 3
NUMPY = "2.4.4"
PYTHON = "3.11"
CHAIN = ("SHA256SUMS", "SHA256SUMS-W", "SHA256SUMS-D1")
#: Each chained seal's checker, and its name. PREREG-1's seal names files beside it and hashes their
#: bytes as they are; freeze W and deviation 1 name paths from the root and read CRLF as LF.
EARLIER = {
    "SHA256SUMS": ("check_prereg.py", "PREREG-1's seal"),
    "SHA256SUMS-W": ("check_freeze_w.py", "freeze W"),
    "SHA256SUMS-D1": ("check_deviation_1.py", "deviation 1"),
}
#: Code trees closed by this freeze: a file added under one is a deviation, as an edit is.
CLOSED = (
    "synapse_kernel/challengers",
    "synapse_kernel/proof",
    "scripts/challengers",
    "scripts/confirm",
)
#: The challenger code a run records (``scripts.challengers.measure.code_digest``).
CODE = ("synapse_kernel/challengers", "scripts/challengers")
#: The run's own top-level packages, so where planted bytecode could be loaded (measured: the run
#: imports these three from the repository and nothing else). ``scripts`` has no ``__init__``:
#: it is a namespace package, which a root-level module of the same name would replace.
IMPORT_ROOTS = ("synapse_kernel", "scripts", "synapse_beacon")
TESTS = ("tests/kernel/challengers", "tests/kernel/proof", "tests/confirm")
#: Top-level modules a run imports besides the standard library and its own packages: none may sit
#: at the root. Measured 2026-11-30 from the run's imports, the beacon self-test's (py_ecc) and a
#: challenger's, under numpy 2.4.4 (``annotated_types`` and ``typing_inspection`` come with
#: pydantic, which py_ecc's ``eth_utils`` loads); ``simpy``, ``tlz`` and the two site hooks are kept
#: although the run does not import them.
THIRD_PARTY = (
    "numpy",
    "simpy",
    "py_ecc",
    "eth_typing",
    "eth_utils",
    "eth_hash",
    "cytoolz",
    "toolz",
    "tlz",
    "pydantic",
    "pydantic_core",
    "typing_extensions",
    "annotated_types",
    "typing_inspection",
    "sitecustomize",
    "usercustomize",
)
#: The suffixes CPython imports a module from, on any platform: source (``.pyw`` on Windows),
#: bytecode, and extension modules (``.pyd`` on Windows, ``.so`` elsewhere, either with a tag).
SUFFIXES = (".py", ".pyw", ".pyc", ".pyd", ".so")
WORLD_FILES = {
    "W": "synapse_kernel/worlds/release_world.json",
    "W-d1": "synapse_kernel/worlds/release_world_d1.json",
}
REPORTED = "the final table in reported mode gives the tuning's J_i to the bit; both replays held"
OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
#: Seed ranges (k), as the gate names them (section 7, item 4).
RANGES = {
    "tuning": (0, 31),
    "validation": (32, 63),
    "D1": (64, 191),
    "D2": (192, 319),
    "D3": (448, 647),
    "D4": (648, 775),
    "scoping": (1000, 1063),
}
#: Ranges a fit may not touch: validation (s_c only), D3 (the dry run), D4, scoping (instruments).
PROTECTED = ("validation", "D3", "D4", "scoping")


def canonical_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _load(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def tick(failures: list[str], ok: bool, item: str, detail: str) -> None:
    print(("OK   " if ok else "FAIL ") + f"{item}: {detail}")
    if not ok:
        failures.append(item)


def check_sums(failures: list[str]) -> dict[str, str]:
    listed: dict[str, str] = {}
    for line in (HERE / "SHA256SUMS-C").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        recorded, name = line.split(maxsplit=1)
        name = name.lstrip("*").strip()
        if not _plain(name):
            failures.append(f"{name}: a frozen name must be a plain path inside the repository")
            continue
        listed[name] = recorded
        path = ROOT / name
        if not path.is_file() or path.is_symlink():
            failures.append(f"{name}: frozen file is missing (or a link)")
        elif canonical_sha256(path) != recorded:
            failures.append(f"{name}: sha256 {canonical_sha256(path)} is not freeze C's {recorded}")
    return listed


def _plain(name: str) -> bool:
    """Whether a listed name is a plain path inside the repository."""
    return not (
        name.startswith(("/", "\\")) or ":" in name or "\\" in name or ".." in name.split("/")
    )


def check_chained(failures: list[str]) -> int:
    """Every file the chained sums list, each hashed by its own sums file's rule. The earlier seals'
    checkers are among these files, so none of them is run before its bytes are the sealed ones."""
    count = 0
    for sums in CHAIN:
        raw = sums == "SHA256SUMS"
        for line in (HERE / sums).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            recorded, name = line.split(maxsplit=1)
            name = name.lstrip("*").strip()
            if not _plain(name):
                failures.append(f"{sums}: {name}: a sealed name must be a plain path")
                continue
            path = HERE / name if raw else ROOT / name
            count += 1
            if not path.is_file() or path.is_symlink():
                failures.append(f"{sums}: {name}: sealed file is missing (or a link)")
                continue
            data = path.read_bytes()
            actual = hashlib.sha256(data if raw else data.replace(b"\r\n", b"\n")).hexdigest()
            if actual != recorded:
                failures.append(f"{sums}: {name}: sha256 {actual} is not the sealed {recorded}")
    return count


def earlier_seals() -> list[tuple[str, bool, str]]:
    """Each earlier seal's own checker, run isolated: the seal, whether it holds, its last line."""
    out: list[tuple[str, bool, str]] = []
    for checker, seal in EARLIER.values():
        done = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", str(HERE / checker)],
            capture_output=True,
            check=False,
            cwd=ROOT,
        )
        lines = done.stdout.decode("utf-8", "replace").strip().splitlines()
        out.append((seal, done.returncode == 0, lines[-1] if lines else "(no output)"))
    return out


def holds_root(folders: set[Path], root: Path) -> list[str]:
    """Those of ``folders`` that are ``root`` or lie above it."""
    return sorted(str(f) for f in folders if root.resolve().is_relative_to(f.resolve()))


def environment_holds_root() -> list[str]:
    """This interpreter's environment folders that hold the repository: the same folders the
    runner treats a module under as the environment's, not the repository's
    (``run.audit_modules``). One that held the repository would hide every repository file from
    that audit."""
    folders = {Path(p) for p in sysconfig.get_paths().values()}
    folders |= {Path(sys.prefix), Path(sys.base_prefix)}
    return holds_root(folders, ROOT)


def frozen_everywhere() -> set[str]:
    """Every name that PREREG-1's seal, freeze W, deviation 1 or freeze C lists."""
    names: set[str] = set()
    for sums in (*CHAIN, "SHA256SUMS-C"):
        for line in (HERE / sums).read_text(encoding="utf-8").splitlines():
            if line.strip():
                names.add(line.split(maxsplit=1)[1].lstrip("*").strip())
    return names


def walk(tree: str) -> tuple[set[str], list[str]]:
    """Every file under ``tree`` in this copy, bytecode caches aside, and every link found. A
    ``.pyc`` outside ``__pycache__`` is a file like any other: CPython imports it as a module."""
    files: set[str] = set()
    links: list[str] = []
    for current, dirs, names in os.walk(ROOT / tree, followlinks=False):
        here = Path(current)
        for name in list(dirs):
            if (here / name).is_symlink():
                links.append((here / name).relative_to(ROOT).as_posix())
            if name == "__pycache__":
                dirs.remove(name)
        for name in names:
            path = here / name
            rel = path.relative_to(ROOT).as_posix()
            if path.is_symlink():
                links.append(rel)
            else:
                files.add(rel)
    return files, links


def code_digest() -> str:
    """``scripts.challengers.measure.code_digest()["all"]``, recomputed with the standard library:
    every ``*.py`` directly under the two challenger trees, in path order, each as its name, a zero
    byte and its LF bytes."""
    names = [p.relative_to(ROOT).as_posix() for tree in CODE for p in (ROOT / tree).glob("*.py")]
    whole = hashlib.sha256()
    for name in sorted(names, key=lambda n: n.split("/")):
        whole.update(name.encode() + b"\x00" + (ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return whole.hexdigest()


def _importable(base: Path) -> list[Path]:
    """Files that would load as the module ``base`` names: source, bytecode or an extension."""
    found = [base.with_name(base.name + suffix) for suffix in SUFFIXES]
    found = [p for p in found if p.is_file()]
    found += [p for p in base.parent.glob(base.name + ".*.so") if p.is_file()]
    found += [p for p in base.parent.glob(base.name + ".*.pyd") if p.is_file()]
    return found


def _bytecode_flags(header: bytes) -> int | None:
    """The flags CPython reads from a ``.pyc`` header, or None where it would reject the file (too
    short, or flags it does not know) and compile the source instead."""
    if len(header) < 16:
        return None
    flags = int.from_bytes(header[4:8], "little")
    return None if flags & ~0b11 else flags


def stand_in_bytecode(source: Path) -> list[str]:
    """Timestamp bytecode that this interpreter would load in place of compiling ``source``, and
    whose code is not the source's own.

    CPython loads a timestamp ``.pyc`` when its recorded mtime and size are the source's. git does
    not store mtimes, so one committed with a guessed checkout time could carry other code. Each
    such file is compared (``==``, which ignores the file name) with a fresh compile of the
    source. Hash-based bytecode is refused on its own, whatever its source (:func:`shadows`)."""
    tag = sys.implementation.cache_tag
    if tag is None:
        return []
    found: list[str] = []
    stat = source.stat()
    stamp = (int(stat.st_mtime) & 0xFFFFFFFF, stat.st_size & 0xFFFFFFFF)
    for level, optimization in ((0, ""), (1, ".opt-1"), (2, ".opt-2")):
        pyc = source.parent / "__pycache__" / f"{source.stem}.{tag}{optimization}.pyc"
        if not pyc.is_file():
            continue
        data = pyc.read_bytes()
        flags = _bytecode_flags(data[:16])
        if data[:4] != importlib.util.MAGIC_NUMBER or flags is None or flags & 1:
            continue  # another interpreter's, rejected by CPython, or hash-based
        recorded = (int.from_bytes(data[8:12], "little"), int.from_bytes(data[12:16], "little"))
        if recorded != stamp:
            continue  # stale: CPython compiles the source instead
        fresh = compile(source.read_bytes(), str(source), "exec", dont_inherit=True, optimize=level)
        try:
            same = marshal.loads(data[16:]) == fresh
        except (ValueError, EOFError, TypeError):
            same = False
        if not same:
            rel = pyc.relative_to(ROOT).as_posix()
            found.append(f"{rel}: bytecode that would load in place of its source, with other code")
    return found


def shadows(frozen: set[str]) -> list[str]:
    """What could stand in for the run's code without changing a frozen byte."""
    found: list[str] = []
    for init in _importable(ROOT / "scripts" / "__init__"):
        found.append(f"{init.relative_to(ROOT).as_posix()}: a scripts package would run first")
    roots = tuple(f"{top}/" for top in IMPORT_ROOTS)
    for rel in sorted(frozen):
        if not rel.endswith(".py"):
            continue
        module = ROOT / rel
        stem = module.with_suffix("")
        if module.name != "__init__.py" and stem.is_dir():
            found.append(f"{stem.relative_to(ROOT).as_posix()}/: a package beside frozen {rel}")
        for other in _importable(stem):
            if other.suffix in (".so", ".pyd"):
                found.append(f"{other.relative_to(ROOT).as_posix()}: loads before frozen {rel}")
        if rel.startswith(roots) and module.is_file():
            found += stand_in_bytecode(module)
    for top in IMPORT_ROOTS:
        for cache in (ROOT / top).rglob("__pycache__"):
            for pyc in cache.glob("*.pyc"):
                with pyc.open("rb") as handle:
                    flags = _bytecode_flags(handle.read(16))
                if flags is not None and flags & 1:
                    rel = pyc.relative_to(ROOT).as_posix()
                    found.append(
                        f"{rel}: hash-based bytecode, loaded without reading its source or on a "
                        "hash anyone can compute"
                    )
    for name in sorted(set(sys.stdlib_module_names) | set(THIRD_PARTY) | set(IMPORT_ROOTS)):
        base = ROOT / name
        # The run's own packages are regular packages or, for scripts, checked above.
        package = (
            name not in IMPORT_ROOTS and base.is_dir() and bool(_importable(base / "__init__"))
        )
        if _importable(base) or package:
            found.append(f"{name}: a root-level module that a run started here imports as {name}")
    return found


def ots_digest(path: Path) -> str | None:
    """The file digest an OpenTimestamps detached proof commits to, or None if it is not one."""
    data = path.read_bytes() if path.is_file() else b""
    if not data.startswith(OTS_MAGIC) or len(data) < len(OTS_MAGIC) + 34:
        return None
    version, op = data[len(OTS_MAGIC)], data[len(OTS_MAGIC) + 1]
    if version != 1 or op != 0x08:  # version 1, a sha256 of the file
        return None
    return data[len(OTS_MAGIC) + 2 : len(OTS_MAGIC) + 34].hex()


def sample_sd(values: list[float]) -> float:
    centre = math.fsum(values) / len(values)
    return math.sqrt(math.fsum((x - centre) * (x - centre) for x in values) / (len(values) - 1))


def n_c_for(s_c: float, margin: float) -> int:
    """PREREG-1 section 6: ``min(2000, max(200, ceil((2 * 1.96 * s_c / M_c)^2)))``."""
    ratio = 2.0 * 1.96 * s_c / margin
    return min(2000, max(200, math.ceil(ratio * ratio)))


def within(span: tuple[int, int], *allowed: str) -> bool:
    """Whether every k in ``span`` lies inside one of the named ranges."""
    first, last = span
    return first <= last and any(RANGES[a][0] <= first and last <= RANGES[a][1] for a in allowed)


def meets(span: tuple[int, int], *names: str) -> bool:
    first, last = span
    return any(not (last < RANGES[n][0] or first > RANGES[n][1]) for n in names)


def main() -> int:
    failures: list[str] = []
    listed = check_sums(failures)
    chained = check_chained(failures)
    for text in failures:
        print(f"FAIL {text}")
    verdict = "OK" if not failures else "FAIL"
    print(
        f"{verdict} {len(listed)} frozen files hashed against SHA256SUMS-C, and the chained sums' "
        f"{chained} files against theirs"
    )
    try:
        tick_items(failures, listed)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        print(f"FAIL the items could not be read: {type(exc).__name__}: {exc}")
        return 1
    print("OK freeze C holds" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


def tick_files(failures: list[str], freeze: dict[str, Any], listed: dict[str, str]) -> None:
    """The chain, the closed trees, what could shadow the run's code, and the timestamp proof."""
    files = freeze["files"]
    named = [
        rel for group in files.values() for rel in (group if isinstance(group, list) else [group])
    ]
    missing = [rel for rel in named if rel not in listed]
    tick(failures, not missing, "every file freeze-c.json names is in SHA256SUMS-C", str(missing))

    chain = {name: canonical_sha256(HERE / name) for name in CHAIN}
    tick(
        failures,
        all(f"docs/truth/sealed/{n}" in listed for n in CHAIN) and chain == freeze["chain"],
        "chained to PREREG-1's seal, freeze W and deviation 1",
        json.dumps({k: v[:16] for k, v in chain.items()}, sort_keys=True),
    )
    for seal, holds, last in earlier_seals():
        tick(failures, holds, f"{seal} holds, by its own checker run isolated", last)

    extra: list[str] = []
    links: list[str] = []
    for tree in CLOSED:
        present, found = walk(tree)
        extra += sorted(name for name in present if name not in listed)
        links += found
    tick(
        failures,
        not extra and not links and sorted(freeze["closed_trees"]) == sorted(CLOSED),
        "the frozen code trees hold nothing the sums do not list",
        ", ".join(CLOSED) if not (extra or links) else f"unlisted: {extra}; links: {links}",
    )

    found = shadows(frozen_everywhere())
    tick(
        failures,
        not found,
        "nothing unfrozen can stand in for the run's code",
        "no scripts/__init__, no package or extension beside a frozen module, no hash-based "
        "bytecode, no live bytecode other than its source's, no root-level shadow"
        if not found
        else "; ".join(found[:5]),
    )
    held = environment_holds_root()
    tick(
        failures,
        not held,
        "this interpreter's environment does not hold the repository",
        "none of its folders holds the repository's root"
        if not held
        else f"the repository lies under {held}",
    )

    stamped = ots_digest(HERE / "SHA256SUMS-C.ots")
    tick(
        failures,
        stamped == canonical_sha256(HERE / "SHA256SUMS-C"),
        "the OpenTimestamps proof is of these sums",
        f"SHA256SUMS-C.ots commits to {str(stamped)[:16]}",
    )


def tick_items(failures: list[str], listed: dict[str, str]) -> None:
    """Tick each freeze-C item of PREREG-1 section 5 against the frozen files."""
    freeze = json.loads((HERE / "freeze-c.json").read_text(encoding="utf-8"))
    tick_files(failures, freeze, listed)
    files = freeze["files"]

    threshold = _load(files["threshold_record"])
    for world in WORLDS:
        params = _load(files["params"][WORLDS.index(world)])
        trust = _load(files["trust"][WORLDS.index(world)])
        stated = freeze["worlds"][world]
        components = ["lane rule (Freshness Guardian)", *sorted(set(params["trust"].values()))]
        tick(
            failures,
            params["trust"] == trust["trust"] == trust["params"]["trust"] == stated["trust"]
            and stated["named_components"] == components
            and params["surge_threshold"]
            == threshold["worlds"][world]["threshold"]
            == stated["surge_threshold"],
            f"the composition, its named components and its trust map ({world})",
            f"trust {json.dumps(stated['trust'], sort_keys=True)}; components {components}",
        )
        looks = trust["looks"]
        opened = [look for look in looks if look.get("d2_opened", True)]
        counted = bool(opened) and all(
            all(c["n"] == 128 for c in look["cells"].values())
            and all(len(d["cost"]) == len(d["fill"]) == 128 for d in look["deltas"].values())
            for look in opened
        )
        whole = [look for look in looks if look["entry"] == "whole"]
        tick(
            failures,
            counted
            and len(whole) == 1
            and whole[0]["passes"] is True
            and whole[0]["trust"] == stated["trust"]
            and len(trust["run_files"]) == stated["trust_run_files"],
            f"every look at D2 published, with its runs ({world})",
            f"{len(looks)} looks, {len(opened)} opened D2 (the whole check included), "
            f"{len(trust['run_files'])} run files",
        )

    # Each range: (first, last), the ranges its role allows, and whether it is a fit (a fit must
    # also stay off every protected range). The role is stated, never read out of a name.
    spans: dict[str, tuple[tuple[int, int], tuple[str, ...], bool]] = {}
    for rel in files["kappa"]:
        record = _load(rel)
        name = Path(rel).name
        component, world = name.removeprefix("kappa-").removesuffix(".json").split("-", 1)
        params = _load(f"docs/truth/composition/params-{world}.json")
        evaluations = [float(e["pooled_cost"]) for e in record["evaluations"]]
        consistent = (
            record["replicate_evaluations"]
            == (len(evaluations) - 1) * record["replicates_where_it_acts"]
            and record["pooled_cost"] == evaluations[-1] == min(evaluations)
            and record["pooled_cost_at_one"] == evaluations[0]
            and record["reported_check"] == REPORTED
        )
        tick(
            failures,
            consistent and params[f"{component}_kappa"] == record["kappa"],
            f"the kappa table and its evaluation counts ({name})",
            f"{record['replicate_evaluations']} replicate-evaluations in {len(evaluations)} "
            "evaluations, the last the lowest; the parameters' table is the record's",
        )
        first, last = record["seeds"]["k"]
        spans[f"{name}"] = ((int(first), int(last)), ("tuning",), True)
    for rel in files["trust"]:
        record = _load(rel)
        first, last = record["d1"]
        spans[f"{Path(rel).name} D1"] = ((int(first), int(last)), ("D1",), True)
        found = re.search(r"\(k (\d+)-(\d+)\)", record["rule"])
        d2 = (int(found.group(1)), int(found.group(2))) if found else (-1, -1)
        spans[f"{Path(rel).name} D2"] = (d2, ("D2",), True)
    for world in WORLDS:
        seeds = threshold["worlds"][world]["seeds"]
        for first, last in seeds["fit"]["k"]:
            spans[f"threshold {world} {first}-{last}"] = (
                (int(first), int(last)),
                ("tuning", "D1"),
                True,
            )
        for first, last in seeds["s1_look"]["k"]:
            spans[f"threshold {world} S1 look {first}-{last}"] = (
                (int(first), int(last)),
                ("D1",),
                False,
            )
    for rel in files["measurements"]:
        first, last = _load(rel)["seeds_k"]
        spans[f"{Path(rel).name}"] = ((int(first), int(last)), ("D1",), False)
    first, last = _load(files["instruments"])["seeds_k"]
    spans["instruments.json"] = ((int(first), int(last)), ("scoping",), False)
    power_rule = re.search(r"\(k (\d+)-(\d+)\)", _load(files["power"])["rule"])
    spans["power.json"] = (
        (int(power_rule.group(1)), int(power_rule.group(2))) if power_rule else (-1, -1),
        ("validation",),
        False,
    )
    run_py = (ROOT / "scripts/confirm/run.py").read_text(encoding="utf-8")
    d3 = re.search(r"^D3 = range\((\d+), (\d+)\)$", run_py, re.MULTILINE)
    spans["the dry run"] = (
        (int(d3.group(1)), int(d3.group(2)) - 1) if d3 else (-1, -1),
        ("D3",),
        False,
    )
    wrong = {
        name: span
        for name, (span, allowed, fit) in spans.items()
        if not within(span, *allowed) or (fit and meets(span, *PROTECTED))
    }
    tick(
        failures,
        not wrong,
        "fitted on exploratory seeds only, every record's seeds where its role allows",
        f"{len(spans)} seed ranges: fits in tuning, D1 and D2; measurements in D1; instruments in "
        "scoping; s_c in validation; the dry run in D3"
        if not wrong
        else str(wrong),
    )

    power = _load(files["power"])
    bad: list[str] = []
    for world in WORLDS:
        margins = _load(freeze["incumbent_reports"][world])["M_c"]
        for cell in CELLS:
            entry = power["worlds"][world][cell]
            deltas = [float(d) for d in entry["deltas"]]
            s_c = sample_sd(deltas)
            n_c = n_c_for(s_c, float(margins[cell]))
            if (
                len(deltas) != 32
                or not math.isclose(s_c, entry["s_c"], rel_tol=1e-12, abs_tol=1e-12)
                or n_c != entry["n_c"]
                or n_c != freeze["worlds"][world]["n_c"][cell]
                or entry["M_c"] != margins[cell]
            ):
                bad.append(f"{world} {cell}")
    tick(
        failures,
        not bad and power["composition_commit"] == freeze["power_composition_commit"],
        "s_c and n_c, computed with the frozen arms",
        "recomputed from the 32 published deltas per cell and world; the run's composition commit "
        + freeze["power_composition_commit"][:7]
        if not bad
        else f"differ: {bad}",
    )

    analysis = (ROOT / files["analysis"]).read_text(encoding="utf-8")
    golden = re.search(r'GOLDEN_DIGEST: Final\[str\] = "([0-9a-f]{64})"', analysis)
    label = 'BOOTSTRAP_LABEL: Final[bytes] = b"synapse/prereg-1/bootstrap/"' in analysis
    tick(
        failures,
        golden is not None and golden.group(1) == freeze["numpy"]["stream_digest"] and label,
        "the analysis code, its bootstrap stream pinned",
        freeze["numpy"]["stream_digest"][:16],
    )
    dry = {world: _load(files["dry_run"][WORLDS.index(world)]) for world in WORLDS}
    numpys = {dry[w]["analysis"]["numpy"] for w in WORLDS} | {
        part["environment"]["numpy"] for w in WORLDS for part in dry[w]["parts"]
    }
    tick(
        failures,
        freeze["numpy"]["version"] == NUMPY
        and f'NUMPY = "{NUMPY}"\n' in run_py
        and numpys == {NUMPY},
        "the numpy version",
        f"{NUMPY}: stated, refused otherwise by the runner and the merge, and the dry run's",
    )
    pythons = {str(dry[w]["merge_environment"]["python"]) for w in WORLDS} | {
        str(part["environment"]["python"]) for w in WORLDS for part in dry[w]["parts"]
    }
    tick(
        failures,
        freeze["python"] == PYTHON and all(p.startswith(f"{PYTHON}.") for p in pythons),
        "the interpreter",
        f"CPython {PYTHON}: stated, and the dry run's parts and merges ran {sorted(pythons)}; "
        "the runner records it and does not refuse another",
    )
    emitted = datetime.fromtimestamp(GENESIS + (ROUND - 1) * PERIOD, UTC)
    tick(
        failures,
        freeze["round"] == ROUND
        and freeze["round_time"] == ROUND_TIME
        and emitted.strftime("%Y-%m-%dT%H:%M:%SZ") == ROUND_TIME,
        "the confirmatory round",
        f"drand quicknet {freeze['round']}, emitted at genesis + (r - 1) x 3 s = {ROUND_TIME}",
    )
    attempt_py = (ROOT / "scripts/confirm/attempt.py").read_text(encoding="utf-8")
    constants = (
        f"ROUND = {ROUND}\n" in run_py
        and f"ROUND = {ROUND}\n" in attempt_py
        and 'CONFIRM_LABEL = b"synapse/prereg-1/confirm/"\n' in run_py
    )
    tick(
        failures,
        all(rel in listed for rel in files["runner"]) and constants,
        "the runner and its attempt rule",
        ", ".join(Path(rel).name for rel in files["runner"]) + "; R_C and the seed label in both",
    )
    digest = code_digest()
    tick(
        failures,
        digest == freeze["code_digest"] and all(dry[w]["code"]["all"] == digest for w in WORLDS),
        "the challenger code the dry run ran is the frozen code",
        digest[:16],
    )
    dry_ok: dict[str, bool] = {}
    for world in WORLDS:
        run = dry[world]
        items = len(_load(WORLD_FILES[world])["items"])
        per_item = run["per_item"]
        on_runners = bool(run["parts"]) and all(
            part["environment"]["github"]["GITHUB_RUN_ID"] for part in run["parts"]
        )
        dry_ok[world] = (
            run["world"] == world
            and run["attempt"] == "dry-run"
            and run["signature"] is None
            and run["round"] is None
            and all(
                run["replicates"][c] == min(200, freeze["worlds"][world]["n_c"][c]) for c in CELLS
            )
            and sorted(run["analysis"]["cells"]) == sorted(CELLS)
            and {"C1", "holm", "ablations"} <= set(run["analysis"])
            and len(per_item["items"]) == items
            and per_item["arms"] == ["incumbent", "synapse", "lane"]
            and all(
                len(per_item["cells"][c][arm]) == items for c in CELLS for arm in per_item["arms"]
            )
            and sorted(run["launches"]) == sorted(run["arms"])
            and all(len(run["rows"][c]) == run["replicates"][c] for c in CELLS)
            and on_runners
            and bool(run["merge_environment"]["github"]["GITHUB_RUN_ID"])
        )
    tick(
        failures,
        all(dry_ok.values()),
        "the dry run, on D3 standing in for the round, parts and merge on GitHub's runners",
        json.dumps(dry_ok, sort_keys=True),
    )
    tests = sorted(name for name in listed if name.startswith(tuple(f"{t}/" for t in TESTS)))
    tick(
        failures,
        bool(tests) and tests == sorted(freeze["defect_tests"]),
        "the tests that define a defect, committed before this freeze",
        f"{len(tests)} files under {', '.join(TESTS)}, as freeze-c.json names them",
    )


if __name__ == "__main__":
    sys.exit(main())
