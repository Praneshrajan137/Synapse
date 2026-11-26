"""Check freeze C against itself: python docs/truth/sealed/check_freeze_c.py

Standard library only, and no git, so anyone can run it anywhere on a copy of the repository.
Freeze C (PREREG-1 section 5, truth session 6) fixes SYNAPSE's composition, its named components and
its trust map, ``s_c`` and ``n_c``, the analysis code and the numpy version before the confirmatory
round. This script refuses on any disagreement:

1. every file listed in ``SHA256SUMS-C`` exists and has the digest recorded there, read as git
   stores it (CRLF read as LF); the list includes ``SHA256SUMS``, ``SHA256SUMS-W`` and
   ``SHA256SUMS-D1``, so freeze C is chained to PREREG-1's seal, to freeze W and to deviation 1;
   and the frozen code trees hold no file the list does not name, so nothing can be added beside
   the frozen code without a deviation;
2. each item PREREG-1 section 5 lists for freeze C is ticked against the frozen files themselves:
   the composition, its named components and its trust map, stated alike in the parameters, the
   trust records and ``freeze-c.json``; fitted on exploratory seeds only, with every look at D2 and
   every evaluation count published; ``s_c`` and ``n_c`` recomputed from the published deltas by
   section 6's rule; the analysis code with its pinned bootstrap stream; the numpy version; the
   round and its time, recomputed from the beacon's genesis and period; the runner and its
   constants; the challenger code the dry run ran, recomputed; the dry run itself; the tests that
   define a defect (section 5: "a failure of a test committed before freeze C").

Exit 0 when everything agrees, 1 otherwise. A later change to a frozen file or choice is a deviation
(``DEVIATIONS.md``, PREREG-1 section 11).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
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
CHAIN = ("SHA256SUMS", "SHA256SUMS-W", "SHA256SUMS-D1")
#: Code trees closed by this freeze: a file added under one is a deviation, as an edit is.
CLOSED = (
    "synapse_kernel/challengers",
    "synapse_kernel/proof",
    "scripts/challengers",
    "scripts/confirm",
)
#: The challenger code a run records (``scripts.challengers.measure.code_digest``).
CODE = ("synapse_kernel/challengers", "scripts/challengers")
TESTS = ("tests/kernel/challengers", "tests/kernel/proof", "tests/confirm")
WORLD_FILES = {
    "W": "synapse_kernel/worlds/release_world.json",
    "W-d1": "synapse_kernel/worlds/release_world_d1.json",
}
REPORTED = "the final table in reported mode gives the tuning's J_i to the bit; both replays held"
#: Seed ranges (k) a fit may not touch: validation (s_c only), D3 (the dry run), D4, scoping.
PROTECTED = {
    "validation": (32, 63),
    "D3": (448, 647),
    "D4": (648, 775),
    "scoping": (1000, 1063),
}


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
        listed[name] = recorded
        path = ROOT / name
        if not path.is_file():
            failures.append(f"{name}: frozen file is missing")
        elif canonical_sha256(path) != recorded:
            failures.append(f"{name}: sha256 {canonical_sha256(path)} is not freeze C's {recorded}")
    return listed


def present(tree: str) -> set[str]:
    """Every file under ``tree`` in this copy, bytecode caches aside."""
    return {
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / tree).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
    }


def code_digest() -> str:
    """``scripts.challengers.measure.code_digest()["all"]``, recomputed with the standard library:
    every ``*.py`` directly under the two challenger trees, in path order, each as its name, a zero
    byte and its LF bytes."""
    names = [p.relative_to(ROOT).as_posix() for tree in CODE for p in (ROOT / tree).glob("*.py")]
    whole = hashlib.sha256()
    for name in sorted(names, key=lambda n: n.split("/")):
        whole.update(name.encode() + b"\x00" + (ROOT / name).read_bytes().replace(b"\r\n", b"\n"))
    return whole.hexdigest()


def sample_sd(values: list[float]) -> float:
    centre = math.fsum(values) / len(values)
    return math.sqrt(math.fsum((x - centre) * (x - centre) for x in values) / (len(values) - 1))


def n_c_for(s_c: float, margin: float) -> int:
    """PREREG-1 section 6: ``min(2000, max(200, ceil((2 * 1.96 * s_c / M_c)^2)))``."""
    ratio = 2.0 * 1.96 * s_c / margin
    return min(2000, max(200, math.ceil(ratio * ratio)))


def _meets(span: tuple[int, int]) -> list[str]:
    first, last = span
    return [name for name, (lo, hi) in PROTECTED.items() if not (last < lo or first > hi)]


def main() -> int:
    failures: list[str] = []
    listed = check_sums(failures)
    for text in failures:
        print(f"FAIL {text}")
    verdict = "OK" if not failures else "FAIL"
    print(f"{verdict} {len(listed)} frozen files hashed against SHA256SUMS-C")
    try:
        tick_items(failures, listed)
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        print(f"FAIL the items could not be read: {type(exc).__name__}: {exc}")
        return 1
    print("OK freeze C holds" if not failures else f"{len(failures)} failure(s)")
    return 1 if failures else 0


def tick_items(failures: list[str], listed: dict[str, str]) -> None:
    """Tick each freeze-C item of PREREG-1 section 5 against the frozen files."""
    freeze = json.loads((HERE / "freeze-c.json").read_text(encoding="utf-8"))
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

    extra = sorted(name for tree in CLOSED for name in present(tree) if name not in listed)
    tick(
        failures,
        not extra and sorted(freeze["closed_trees"]) == sorted(CLOSED),
        "the frozen code trees hold nothing the sums do not list",
        ", ".join(CLOSED) if not extra else f"unlisted: {extra}",
    )

    threshold = _load(files["threshold_record"])
    for world in WORLDS:
        params = _load(files["params"][WORLDS.index(world)])
        trust = _load(files["trust"][WORLDS.index(world)])
        stated = freeze["worlds"][world]
        components = ["lane rule (Freshness Guardian)", *sorted(set(stated["trust"].values()))]
        tick(
            failures,
            params["trust"] == trust["trust"] == stated["trust"]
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

    spans: dict[str, tuple[int, int]] = {}
    for rel in files["kappa"]:
        record = _load(rel)
        first, last = record["seeds"]["k"]
        spans[rel] = (int(first), int(last))
        tick(
            failures,
            record["replicate_evaluations"] > 0
            and len(record["evaluations"]) > 0
            and record["reported_check"] == REPORTED,
            f"evaluation counts published, the final table checked ({Path(rel).name})",
            f"{record['replicate_evaluations']} replicate-evaluations, "
            f"{len(record['evaluations'])} evaluations",
        )
    for rel in files["trust"]:
        record = _load(rel)
        first, last = record["d1"]
        spans[f"{rel} D1"] = (int(first), int(last))
        found = re.search(r"\(k (\d+)-(\d+)\)", record["rule"])
        spans[f"{rel} D2"] = (int(found.group(1)), int(found.group(2))) if found else (-1, -1)
    for world in WORLDS:
        for first, last in threshold["worlds"][world]["seeds"]["fit"]["k"]:
            spans[f"threshold {world} {first}-{last}"] = (int(first), int(last))
    meets = {name: _meets(span) for name, span in spans.items() if _meets(span)}
    tick(
        failures,
        not meets and all(span != (-1, -1) for span in spans.values()),
        "fitted on exploratory seeds only",
        f"{len(spans)} seed ranges, none in validation, D3, D4 or scoping"
        if not meets
        else str(meets),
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
    tick(
        failures,
        freeze["numpy"]["version"] == NUMPY
        and all(dry[w]["analysis"]["numpy"] == NUMPY for w in WORLDS),
        "the numpy version",
        f"{freeze['numpy']['version']}, the dry run's too; another is accepted only if the "
        "stream digest is equal",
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
    run_py = (ROOT / "scripts/confirm/run.py").read_text(encoding="utf-8")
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
        )
    tick(
        failures,
        all(dry_ok.values()),
        "the dry run, on D3 standing in for the round",
        json.dumps(dry_ok, sort_keys=True),
    )
    tests = sorted(name for name in listed if name.startswith(tuple(f"{t}/" for t in TESTS)))
    tick(
        failures,
        any(name.endswith(".py") for name in tests),
        "the tests that define a defect, committed before this freeze",
        f"{len(tests)} files under {', '.join(TESTS)}",
    )


if __name__ == "__main__":
    sys.exit(main())
