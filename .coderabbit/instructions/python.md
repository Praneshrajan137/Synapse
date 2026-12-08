---
id: python
name: Python
paths:
  - "**/*.py"
---

CLAUDE.md's Code Quality Rules apply:

- structlog for logging;
- no bare `except`;
- type hints that pass `mypy --strict`;
- deterministic `json.dumps`;
- Full Jitter retries from `synapse_common.retry`.

A command-line script under `scripts/` may print its report to standard output. Services and agents
log through structlog.

The project is developed on Windows and tested on Linux, so CI cannot catch these hazards that
CLAUDE.md records:

- A script whose run reaches a process pool, or the twin's Monte Carlo check, needs an
  `if __name__ == "__main__":` guard (E-TP-01).
- Text files are read and written with an explicit `encoding="utf-8"`. Printed text must not
  depend on a UTF-8 console (E-S13-07).
- `Path.relative_to` raises across drives (E-S13-08).
- A working-tree file's digest depends on its line endings, which a Windows checkout can change. A
  file pinned by digest is either marked `-text` in `.gitattributes` or hashed as git stores it,
  with LF line endings (`lf_sha256` in `scripts/check_run/checks.py`).

Scripts that read downloaded or archived files run with `python -I`. Do not suggest dropping `-I`.

A new check or guard comes with a test that plants the violation it refuses and fails without it.
