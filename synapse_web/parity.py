"""The parity checks: one entry point, run natively for the reference and in each browser.

Truth session 8, stage A. Every check returns exact values only: hexadecimal floats, integers and
SHA-256 digests, never a rounded number. The browser computes :func:`compute` and compares its
canonical JSON with the native reference (``web/parity/native.json``) byte for byte; the native
run is itself held to values fixed before this session by ``tests/web/test_parity.py``:

* ``constants``: the bits of the four constants the exactness guard allows by reason (F-71);
* ``bootstrap_stream``: the analysis's resample stream, ``GOLDEN_DIGEST`` (truth session 6);
* ``phi``: exact Phi and its inverse over fixed grids, ``tests/kernel/proof/test_phi.py``'s golden;
* ``golden_decisions``: the fitted composition's 52 decisions, ``test_composition.py``'s golden;
* ``bench``: the bench's seven digests (``scripts/kernel/bench.py``, run unchanged, once);
* ``dry_run_analysis``: the frozen analysis of the dry run's 100 committed parts (run 46677876666,
  D3 seeds, both worlds), compared with the committed results field by field. The one field allowed
  to differ is ``numpy``, the version label ``analyse`` records (2.4.4 natively, 2.4.6 in Pyodide);
* ``dry_run_replicates``: a sample fixed before any browser ran it, j = 0 of every cell of both
  worlds: the incumbent and SYNAPSE re-run, priced, and compared with the committed part's row.

Nothing here reads R_C's signature: the dry run's seeds are the public D3 development seeds, and its
bootstrap is seeded from the fixed label below (PREREG-1 section 5's attempt boundary).

``python -m synapse_web.parity --out FILE`` writes the native reference.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import platform
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    import numpy.typing as npt

    from synapse_kernel.release.engine import Outcome
    from synapse_kernel.release.observation import StoreObservation
    from synapse_kernel.release.world import ReleaseWorld

__all__ = ["CHECKS", "canonical", "compute", "environment", "main", "summarise"]

ROOT: Final[Path] = Path(__file__).resolve().parents[1]
CHECKS: Final[tuple[str, ...]] = (
    "constants",
    "bootstrap_stream",
    "phi",
    "golden_decisions",
    "bench",
    "dry_run_analysis",
    "dry_run_replicates",
)
#: The dry run through the confirmatory workflow (truth session 7, A4): 100 parts on D3's seeds.
DRY_RUN: Final[str] = "docs/truth/confirm/rehearsals/archive/46677876666"
#: Copied from ``scripts/confirm/run.py``, which the browser cannot import (it starts processes);
#: ``tests/web/test_parity.py`` holds every copy equal to the runner's own value.
DRY_SIGNATURE: Final[bytes] = b"truth-session-6/dry-run/D3"
D3: Final[range] = range(448, 648)
ARM_FIELDS: Final[tuple[str, ...]] = ("cost", "fill", "lost", "wasted", "held", "end_on_hand")
REPORTS: Final[dict[str, str]] = {
    "W": "docs/truth/world/incumbent-report.json",
    "W-d1": "docs/truth/world/incumbent-report-d1.json",
}
WORLDS: Final[tuple[str, ...]] = ("W", "W-d1")
#: The replicate sample, fixed in the gate (finding 4) before any browser ran it.
SAMPLE_J: Final[int] = 0
#: The one field of ``analyse``'s result that records the environment, not a computation.
ANALYSIS_LABELS: Final[frozenset[str]] = frozenset({"numpy"})


def canonical(obj: object) -> str:
    """The repository's canonical JSON (CLAUDE.md): sorted keys, compact separators."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class _Log:
    """A policy wrapper that records every order, as the frozen golden test's ``_Log`` does."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.orders: list[npt.NDArray[np.int64]] = []

    def start(self, replicates: int) -> None:
        self.inner.start(replicates)

    def decide(self, obs: StoreObservation) -> npt.NDArray[np.int64]:
        out = np.asarray(self.inner.decide(obs)).copy()
        self.orders.append(out)
        return out


def _orders_digest(orders: Sequence[npt.NDArray[np.int64]]) -> str:
    """``scripts.challengers.isolate._digest``: the orders' int64 bytes, in decision order."""
    digest = hashlib.sha256()
    for array in orders:
        digest.update(np.ascontiguousarray(array, dtype=np.int64).tobytes())
    return digest.hexdigest()


def summarise(world: ReleaseWorld, outcome: Outcome) -> dict[str, Any]:
    """``scripts.challengers.isolate.summarise``, line for line (that module starts processes)."""
    from synapse_kernel.release.objective import fill_rate, item_costs, replicate_costs

    prices = [item.price for item in world.items]

    def priced(counts: npt.NDArray[np.int64]) -> float:
        return math.fsum(p * float(c) for p, c in zip(prices, counts.tolist(), strict=True))

    return {
        "cost": replicate_costs(world, outcome)[0],
        "fill": fill_rate(outcome)[0],
        "lost": priced(outcome.lost[0]),
        "wasted": priced(outcome.wasted[0]),
        "held": priced(outcome.holding2[0]) / 48.0,
        "end_on_hand": int(outcome.end_on_hand[0].sum()),
        "item_cost": item_costs(world, outcome)[0].tolist(),
    }


def _exact(value: object) -> object:
    """A summary value as exact text: floats as ``float.hex``, lists element by element."""
    if isinstance(value, float):
        return value.hex()
    if isinstance(value, list):
        return [_exact(v) for v in value]
    return value


def _bits(value: object) -> object:
    """A float as its exact bits (``float.hex``), so ``-0.0`` differs from ``0.0`` and a NaN
    equals itself; anything else as it is."""
    return value.hex() if isinstance(value, float) else value


def _differences(mine: object, theirs: object, path: str = "", limit: int = 3) -> list[str]:
    """Where two JSON values differ, as ``path: mine != theirs``, the first ``limit`` only."""
    out: list[str] = []

    def walk(a: object, b: object, at: str) -> None:
        if len(out) >= limit:
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                walk(a.get(key, "<absent>"), b.get(key, "<absent>"), f"{at}/{key}")
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b, strict=True)):
                walk(x, y, f"{at}/{i}")
        elif type(a) is not type(b) or _bits(a) != _bits(b):
            shown = [v.hex() if isinstance(v, float) else repr(v)[:80] for v in (a, b)]
            out.append(f"{at or '/'}: {shown[0]} != {shown[1]}")

    walk(mine, theirs, path)
    return out


# -- the checks ----------------------------------------------------------------------------------


def constants(root: Path = ROOT) -> dict[str, Any]:
    """The bits of the constants the exactness guard allows by reason (truth session 8, F-71)."""
    from synapse_kernel.challengers import surge
    from synapse_kernel.challengers.sentinel_release import WORLD_FRACTILE
    from synapse_kernel.policies import sentinel
    from synapse_kernel.release import rng

    return {
        "item_cap": surge.ITEM_CAP.hex(),
        "two_pow_minus_53": rng._TWO_POW_MINUS_53.hex(),
        "z_critical": sentinel.inverse_normal(sentinel.critical_fractile()).hex(),
        "z_world": sentinel.inverse_normal(WORLD_FRACTILE).hex(),
    }


def bootstrap_stream(root: Path = ROOT) -> dict[str, Any]:
    """The analysis's bounded-integer resample stream at its golden seed (truth session 6)."""
    from synapse_kernel.proof import analysis

    sizes = dict.fromkeys(analysis.CELLS, analysis.GOLDEN_N)
    digest = analysis.stream_digest(analysis.index_stream(analysis.GOLDEN_SEED, sizes))
    return {"sha256": digest, "golden": digest == analysis.GOLDEN_DIGEST}


def phi(root: Path = ROOT) -> dict[str, Any]:
    """Exact Phi on 1,001 points and its inverse on 199 levels: ``test_phi.py``'s grid, digested."""
    from synapse_kernel.proof.analysis import phi as phi_fn
    from synapse_kernel.proof.analysis import phi_inverse

    out = bytearray()
    for i in range(1001):
        out += phi_fn(-38.0 + 76.0 * i / 1000).hex().encode() + b","
    for k in range(1, 200):
        out += phi_inverse(k / 200).hex().encode() + b","
    return {"sha256": hashlib.sha256(bytes(out)).hexdigest()}


def golden_decisions(root: Path = ROOT) -> dict[str, Any]:
    """The fitted composition (W's parameters) on S1 at development seed k = 67, every order."""
    from synapse_kernel.challengers.registry import build
    from synapse_kernel.release import seeds
    from synapse_kernel.release.engine import run
    from synapse_kernel.release.incumbent import load_incumbent_tables
    from synapse_kernel.release.scenario import build_scenario
    from synapse_kernel.release.world import load_release_world

    params = json.loads((root / "docs/truth/composition/params-W.json").read_text(encoding="utf-8"))
    world, tables = load_release_world(), load_incumbent_tables()
    log = _Log(build("synapse", world, tables, params))
    run(world, [build_scenario(world, "S1", seeds.explore_seed(67))], log)
    return {"decisions": len(log.orders), "sha256": _orders_digest(log.orders)}


def bench(root: Path = ROOT) -> dict[str, Any]:
    """The bench's seven digests, by ``scripts.kernel.bench.measure`` itself, run unchanged.

    Its timings are left out of the comparison: they measure the machine, not the computation
    (stage C measures speed on its own terms).
    """
    from scripts.kernel import bench as bench_module
    from synapse_kernel.release.world import RELEASE_WORLD

    measured = bench_module.measure(RELEASE_WORLD)
    return {key: measured[key] for key in sorted(measured) if key.endswith("_digest")}


def _load_parts(root: Path) -> list[dict[str, Any]]:
    folder = root / DRY_RUN / "parts"
    parts: list[dict[str, Any]] = []
    for path in sorted(folder.glob("part-*.json.gz")):
        parts.append(json.loads(gzip.decompress(path.read_bytes()).decode("utf-8")))
    return parts


def _rows(parts: Sequence[Mapping[str, Any]], world: str) -> dict[str, list[dict[str, Any]]]:
    """Each cell's rows of ``world`` in replicate order, checked whole as the merge checks them."""
    from synapse_kernel.proof.analysis import CELLS
    from synapse_kernel.release import seeds

    mine = [p for p in parts if p.get("world") == world]
    out: dict[str, list[dict[str, Any]]] = {}
    for cell in CELLS:
        rows = sorted(
            (row for part in mine for row in part["rows"].get(cell, [])), key=lambda r: int(r["j"])
        )
        if [int(r["j"]) for r in rows] != list(range(len(D3))):
            raise ValueError(f"{world} {cell}: replicates are missing or repeated")
        wrong = [int(r["j"]) for r in rows if int(r["seed"]) != seeds.explore_seed(D3[int(r["j"])])]
        if wrong:
            raise ValueError(f"{world} {cell}: replicates {wrong[:5]} ran another seed")
        out[cell] = rows
    return out


def _arm(rows: Sequence[Mapping[str, Any]]) -> Any:
    """``scripts.confirm.run._arm``: one arm's fields as float arrays, in replicate order."""
    from synapse_kernel.proof.analysis import Arm

    def col(key: str) -> npt.NDArray[np.float64]:
        return np.asarray([float(r[key]) for r in rows], dtype=np.float64)

    return Arm(*(col(field) for field in ARM_FIELDS))


def _int_total(values: Sequence[int]) -> int:
    """An integer total, exact, without the built-in ``sum`` (the exactness guard forbids it)."""
    from synapse_kernel.challengers.exact import isum

    return int(isum(np.asarray(values, dtype=np.int64))) if values else 0


def dry_run_analysis(root: Path = ROOT) -> dict[str, Any]:
    """The frozen analysis of the dry run's committed parts, against its committed results."""
    from synapse_kernel.proof.analysis import CELLS, CellRun, analyse, bootstrap_seed

    parts = _load_parts(root)
    out: dict[str, Any] = {}
    for world in WORLDS:
        by_cell = _rows(parts, world)
        arms = sorted({arm for p in parts if p.get("world") == world for arm in p["arms"]})
        margins = json.loads((root / REPORTS[world]).read_text(encoding="utf-8"))["M_c"]
        runs: dict[str, Any] = {}
        for cell in CELLS:
            rows = by_cell[cell]
            reports = [r["synapse"]["report"] for r in rows]
            deciders = reports[0]["deciders"]
            challenger = [k for k, name in enumerate(deciders) if name != "incumbent"]
            runs[cell] = CellRun(
                margin=float(margins[cell]),
                incumbent=_arm([r["incumbent"] for r in rows]),
                synapse=_arm([r["synapse"] for r in rows]),
                lane=_arm([r["lane"] for r in rows]),
                ablations={
                    arm.removeprefix("without:"): _arm([r[arm] for r in rows])
                    for arm in arms
                    if arm.startswith("without:")
                },
                clipped=_int_total(
                    [int(rep["clipped"][0][k]) for rep in reports for k in challenger]
                ),
                decisions=_int_total(
                    [int(rep["decided"][0][k]) for rep in reports for k in challenger]
                ),
            )
        result = json.loads(canonical(analyse(runs, bootstrap_seed(DRY_SIGNATURE))))
        committed_path = root / DRY_RUN / "results" / f"dry-run-{world}.json"
        committed = json.loads(committed_path.read_text(encoding="utf-8"))["analysis"]
        computed = {k: v for k, v in result.items() if k not in ANALYSIS_LABELS}
        reference = {k: v for k, v in committed.items() if k not in ANALYSIS_LABELS}
        differences = _differences(computed, reference)
        # The labels (the NumPy that ran) describe the environment, so they stay out of what is
        # compared; analysis_labels() reports them beside it.
        out[world] = {
            "sha256_without_labels": _sha256(canonical(computed)),
            "equals_committed_without_labels": not differences,
            "first_differences": differences,
        }
    return out


def analysis_labels(root: Path = ROOT) -> dict[str, Any]:
    """What ``analyse`` records about its environment here, and what the committed results record.

    Shown beside the comparison, never in it: 2.4.6 in Pyodide and 2.4.4 natively by design.
    """
    out: dict[str, Any] = {"here": {"numpy": np.__version__}}
    for world in WORLDS:
        path = root / DRY_RUN / "results" / f"dry-run-{world}.json"
        committed = json.loads(path.read_text(encoding="utf-8"))["analysis"]
        out[f"committed {world}"] = {k: committed.get(k) for k in sorted(ANALYSIS_LABELS)}
    return out


def _world(label: str, root: Path) -> tuple[ReleaseWorld, dict[str, Any]]:
    """A world and its incumbent tables, checked as the runner's ``child.load`` checks them."""
    from synapse_kernel.release import integrity
    from synapse_kernel.release.incumbent import load_incumbent_tables
    from synapse_kernel.release.world import load_release_world

    if label == "W":
        world, tables = load_release_world(), load_incumbent_tables()
        integrity.assert_world_frozen(world)
        integrity.assert_tables_frozen(tables)
        return world, tables
    from synapse_kernel import deviation1

    world, tables = deviation1.load(root)
    deviation1.assert_world(world)
    deviation1.assert_tables(tables)
    return world, tables


def dry_run_replicates(root: Path = ROOT) -> dict[str, Any]:
    """Re-run the fixed sample of the dry run's replicates; compare each with its committed row."""
    from synapse_kernel.challengers.registry import build
    from synapse_kernel.proof.analysis import CELLS
    from synapse_kernel.release.engine import run
    from synapse_kernel.release.incumbent import Incumbent
    from synapse_kernel.release.scenario import build_scenario

    parts = _load_parts(root)
    out: dict[str, Any] = {}
    for label in WORLDS:
        world, tables = _world(label, root)
        selection = json.loads((root / REPORTS[label]).read_text(encoding="utf-8"))["selection"]
        params = json.loads(
            (root / f"docs/truth/composition/params-{label}.json").read_text(encoding="utf-8")
        )
        by_cell = _rows(parts, label)
        for cell in CELLS:
            row = by_cell[cell][SAMPLE_J]
            scenario = build_scenario(world, cell, int(row["seed"]))
            version = selection[cell]["selected"]
            incumbent = summarise(world, run(world, [scenario], Incumbent(world, tables[version])))
            log = _Log(build("synapse", world, tables, params))
            synapse = {
                **summarise(world, run(world, [scenario], log)),
                "orders_digest": _orders_digest(log.orders),
            }
            fields = (*ARM_FIELDS, "item_cost")
            mine = {
                "incumbent": {f: _exact(incumbent[f]) for f in fields},
                "synapse": {f: _exact(synapse[f]) for f in (*fields, "orders_digest")},
            }
            theirs = {
                "incumbent": {f: _exact(row["incumbent"][f]) for f in fields},
                "synapse": {f: _exact(row["synapse"][f]) for f in (*fields, "orders_digest")},
            }
            differences = _differences(mine, theirs)
            out[f"{label}/{cell}/j{SAMPLE_J}"] = {
                "seed": int(row["seed"]),
                "sha256": _sha256(canonical(mine)),
                "equals_committed_part": not differences,
                "first_differences": differences,
            }
    return out


_CHECKS: Final[dict[str, Callable[[Path], dict[str, Any]]]] = {
    "constants": constants,
    "bootstrap_stream": bootstrap_stream,
    "phi": phi,
    "golden_decisions": golden_decisions,
    "bench": bench,
    "dry_run_analysis": dry_run_analysis,
    "dry_run_replicates": dry_run_replicates,
}


def compute(checks: Sequence[str] = CHECKS, root: Path = ROOT) -> dict[str, Any]:
    """Run the named checks, in :data:`CHECKS` order; exact values only.

    Raises:
        ValueError: An unknown check.
    """
    unknown = [name for name in checks if name not in _CHECKS]
    if unknown:
        raise ValueError(f"unknown checks {unknown}; the checks are {list(CHECKS)}")
    return {name: _CHECKS[name](root) for name in CHECKS if name in checks}


def compare(result: Mapping[str, Any], reference: Mapping[str, Any]) -> dict[str, Any]:
    """Each computed check against the reference: equal as canonical JSON, or where it differs.

    Run in Python, in the browser too: JavaScript's JSON reads a 64-bit seed as a rounded double,
    so a comparison made there could pass or fail for the wrong reason.
    """
    out: dict[str, Any] = {}
    for name in CHECKS:
        if name not in result:
            continue
        mine, theirs = canonical(result[name]), canonical(reference.get(name))
        out[name] = {
            "equal": mine == theirs,
            "sha256": _sha256(mine),
            "first_differences": []
            if mine == theirs
            else _differences(result[name], reference.get(name)),
        }
    return out


def run_in_browser(checks: Sequence[str], reference_text: str) -> str:
    """What the browser's worker calls: compute, time each check, compare, re-check the kernel.

    Returns canonical JSON: per check its comparison and seconds, the run-time check's file count
    after computing, and the environment.
    """
    import time

    from synapse_web import boot

    reference = json.loads(reference_text)
    result: dict[str, Any] = {}
    seconds: dict[str, float] = {}
    for name in CHECKS:
        if name in checks:
            started = time.perf_counter()
            result.update(compute([name]))
            seconds[name] = round(time.perf_counter() - started, 3)
    return canonical(
        {
            "comparison": compare(result, reference),
            "seconds": seconds,
            "recheck_files": boot.recheck(),
            "environment": environment(),
            "labels": analysis_labels() if "dry_run_analysis" in checks else {},
        }
    )


def environment() -> dict[str, str]:
    """Where the checks ran: recorded beside them, never compared."""
    return {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "numpy": np.__version__,
        "platform": platform.platform(),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m synapse_web.parity")
    parser.add_argument("--out", type=Path, required=True, help="where to write the reference")
    parser.add_argument("--checks", default=",".join(CHECKS), help="comma-separated check names")
    args = parser.parse_args(argv)
    names = [name for name in args.checks.split(",") if name]
    result = compute(names)
    args.out.write_bytes((canonical(result) + "\n").encode("utf-8"))
    print(canonical({"environment": environment(), "checks": names, "out": str(args.out)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
