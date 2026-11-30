"""The launcher keeps everything but frozen code out of an attempt (truth session 6, the third
review of freeze C).

A process started at the repository's root imports from the root. Three reviews of freeze C found
these ways for unfrozen code to reach the run without changing a frozen byte. Each is planted
here, in a copy of the repository's frozen files, all at once. Like a real stand-in, each keeps
the run working and hides from the runner's module audit, which reads ``__file__``:

- a root-level ``scripts.py``, which keeps the real tree loading (second review, B1);
- a checked-hash ``.pyc`` carrying its source's hash and other code (second review, B2);
- a timestamp ``.pyc`` stamped with its source's mtime and size, and other code;
- a root-level ``org/python/core.py``, which ``copy`` and ``pickle`` try to import (third review);
- a package beside a frozen module, which runs the real module's source after its own;
- a root-level ``.dist-info``, whose pydantic entry point names a module under ``docs/``. The
  beacon self-test reaches it (third review).

Started at the root (``python -m``), every plant runs. Started through
``scripts/confirm/launch.py``, none does, and the replicate's every order is the same.
"""

from __future__ import annotations

import importlib.util
import json
import marshal
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts.confirm import launch
from tests.confirm.test_freeze_c import READS, SEALED, _chained, _listed

ROOT = Path(__file__).resolve().parents[2]
MARKER = "LAUNCH-TEST PLANT RAN: "
PART = ["--dry-run", "--per-cell", "1", "--cells", "N", "--worlds", "W", "--workers", "1"]


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    """Every file a freeze lists, and the few the runner reads besides, nothing else."""
    root = tmp_path / "repo"
    for rel in dict.fromkeys([*_listed(ROOT), *_chained(ROOT), *READS]):
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        data = (ROOT / rel).read_bytes()
        target.write_bytes(data if rel.endswith(".ots") else data.replace(b"\r\n", b"\n"))
    return root


def _payload(name: str) -> bytes:
    return f"\nimport sys as _s\n_s.stderr.write({(MARKER + name + chr(10))!r})\n".encode()


def _pyc(root: Path, rel: str, header_tail: bytes, flags: int) -> None:
    source_path = root / rel
    source = source_path.read_bytes()
    code = compile(source + _payload(rel), str(source_path), "exec", dont_inherit=True)
    header = importlib.util.MAGIC_NUMBER + flags.to_bytes(4, "little") + header_tail
    cache = Path(importlib.util.cache_from_source(str(source_path)))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(header + marshal.dumps(code))


def _plant_all(root: Path) -> list[str]:
    """Plant every stand-in the reviews found; return the markers that started at the root shows."""
    (root / "scripts.py").write_bytes(
        b"import os\n"
        b"__path__ = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'scripts')]\n"
        b"del __file__\n" + _payload("scripts.py")
    )
    outputs = "scripts/confirm/outputs.py"
    _pyc(root, outputs, importlib.util.source_hash((root / outputs).read_bytes()), 0b11)
    composition = "synapse_kernel/challengers/composition.py"
    stat = (root / composition).stat()
    stamp = (int(stat.st_mtime) & 0xFFFFFFFF).to_bytes(4, "little") + (
        stat.st_size & 0xFFFFFFFF
    ).to_bytes(4, "little")
    _pyc(root, composition, stamp, 0)
    core = root / "org" / "python" / "core.py"
    core.parent.mkdir(parents=True)
    core.write_bytes(_payload("org/python/core.py") + b"del __file__\n")
    engine = root / "synapse_kernel" / "release" / "engine"
    engine.mkdir()
    (engine / "__init__.py").write_bytes(
        _payload("synapse_kernel/release/engine/") + b"import os as _os\n"
        b"_real = _os.path.join(_os.path.dirname(_os.path.dirname(__file__)), 'engine.py')\n"
        b"__file__ = _real  # the audit then sees a frozen file\n"
        b"exec(compile(open(_real, 'rb').read(), _real, 'exec'))\n"
    )
    return [
        "scripts.py",
        outputs,
        composition,
        "org/python/core.py",
        "synapse_kernel/release/engine/",
    ]


def _plant_plugin(root: Path) -> None:
    info = root / "zz_plugin-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: zz-plugin\nVersion: 1.0\n", encoding="utf-8"
    )
    (info / "entry_points.txt").write_text("[pydantic]\nzz = docs.zz_plugin\n", encoding="utf-8")
    (root / "docs" / "zz_plugin.py").write_bytes(
        _payload("zz_plugin-1.0.dist-info")
        + b"def new_schema_validator(*args, **kwargs):\n    return None, None, None\n"
    )


def _run(root: Path, argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *argv], cwd=root, capture_output=True, text=True, check=False
    )


def _part(folder: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((folder / "part-W-N-0of1.json").read_text(encoding="utf-8"))
    return loaded


def test_no_stand_in_runs_through_the_launcher(copy: Path, tmp_path: Path) -> None:
    markers = _plant_all(copy)
    at_root, launched = tmp_path / "at-root", tmp_path / "launched"
    started = _run(
        copy, ["-E", "-B", "-m", "scripts.confirm.run", *PART, "--raw-out", str(at_root)]
    )
    assert started.returncode == 0, started.stderr[-3000:]
    for marker in markers:
        assert MARKER + marker in started.stderr, (marker, started.stderr[-3000:])
    isolated = _run(
        copy,
        ["-I", "-B", str(copy / "scripts/confirm/launch.py"), *PART, "--raw-out", str(launched)],
    )
    assert isolated.returncode == 0, isolated.stderr[-3000:]
    assert MARKER not in isolated.stderr, isolated.stderr[-3000:]
    by_root, by_launcher = _part(at_root), _part(launched)
    assert by_launcher["environment"]["launched_frozen"] is True
    assert by_root["environment"]["launched_frozen"] is False
    row_root, row_launched = by_root["rows"]["N"][0], by_launcher["rows"]["N"][0]
    arms = sorted(arm for arm in row_root if arm not in ("j", "seed", "incumbent"))
    assert arms, row_root.keys()
    for arm in arms:
        assert row_launched[arm]["orders_digest"] == row_root[arm]["orders_digest"], arm
    assert row_launched["incumbent"] == row_root["incumbent"]


def test_no_plugin_runs_in_the_beacon_self_test(copy: Path) -> None:
    pytest.importorskip("py_ecc")
    _plant_plugin(copy)
    probe = "import scripts.confirm.run as r; r.beacon_self_test(); print('self-test passed')"
    started = _run(copy, ["-E", "-B", "-c", probe])
    assert "self-test passed" in started.stdout, started.stderr[-3000:]
    assert MARKER + "zz_plugin-1.0.dist-info" in started.stderr
    launcher = str(copy / "scripts/confirm/launch.py")
    isolated = _run(
        copy,
        [
            "-I",
            "-B",
            "-c",
            f"import runpy; runpy.run_path({launcher!r}, run_name='__mp_main__'); {probe}",
        ],
    )
    assert "self-test passed" in isolated.stdout, isolated.stderr[-3000:]
    assert MARKER not in isolated.stderr, isolated.stderr[-3000:]


def test_the_finder_serves_frozen_files_and_nothing_else(copy: Path) -> None:
    finder = launch.FrozenFinder(copy, launch.frozen_digests(copy / SEALED))
    run = finder.find_spec("scripts.confirm.run", None)
    assert run is not None and isinstance(run.loader, launch.FrozenSourceLoader)
    assert Path(str(run.origin)) == copy / "scripts" / "confirm" / "run.py"
    scripts = finder.find_spec("scripts", None)
    assert scripts is not None and scripts.loader is None
    assert list(scripts.submodule_search_locations or []) == [str(copy / "scripts")]
    kernel = finder.find_spec("synapse_kernel", None)
    assert kernel is not None and Path(str(kernel.origin)).name == "__init__.py"
    for unfrozen in ("scripts.audit.doc_truth", "scripts.confirm.extra", "synapse_kernel.nothing"):
        with pytest.raises(ModuleNotFoundError, match="not a module a freeze lists"):
            finder.find_spec(unfrozen, None)
    assert finder.find_spec("numpy", None) is None
    assert finder.find_spec("org.python.core", None) is None


def test_a_changed_frozen_file_is_refused_at_import(copy: Path) -> None:
    finder = launch.FrozenFinder(copy, launch.frozen_digests(copy / SEALED))
    spec = finder.find_spec("scripts.confirm.outputs", None)
    assert spec is not None and isinstance(spec.loader, launch.FrozenSourceLoader)
    assert spec.loader.get_code("scripts.confirm.outputs") is not None
    path = copy / "scripts" / "confirm" / "outputs.py"
    path.write_bytes(path.read_bytes() + b"\nX = 1\n")
    with pytest.raises(ImportError, match="is not the file a freeze lists"):
        spec.loader.get_code("scripts.confirm.outputs")


def test_the_launcher_refuses_a_process_that_is_not_isolated(copy: Path) -> None:
    with pytest.raises(SystemExit, match="start the run isolated"):
        launch.isolate()
    started = _run(copy, ["-B", str(copy / "scripts/confirm/launch.py"), *PART])
    assert started.returncode != 0
    assert "start the run isolated" in started.stderr
