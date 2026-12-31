# Frozen Reference Archives

These directories contain frozen reference snapshots removed from the active
`synapse_replenishment/` runtime and default test path to keep the codebase lean.

- `replenishment_v3/` — Frozen v3 5-state bitemporal contract, adapters, decide engine,
  CLI, fixture tests, and JSON fixtures (archived from `synapse_replenishment/` and
  `tests/replenishment/`).
- `replenishment_benchmarks/` — Frozen exact Bellman DP micro-benchmark (`exact_dp.py`)
  and 8-scenario stress suite (`stress.py`).

Do not import from `archive/` in active runtime code or CI workflows.
