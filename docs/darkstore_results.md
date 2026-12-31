# Dark-Store Frontier v1 — Scientific & Reality Ledger

**Mandatory honesty rule:** Separate **`REAL`** (public retail datasets, still **simulated replay** unless live POS verified) from **`CARDBOARD`** (`synapse_darkstore` synthetic world assumptions). Never merge cardboard figures with real-store claims.

## 1. Benchmark Scorecard (`Worst` beside `Mean`)

| Suite / Dataset | Label | Status | Policy vs Row-1 Rival | Mean Profit / Cost | Worst Store / Rep | Holm (`α=0.025`) | Notes |
| --- | --- | --- | --- | ---: | ---: | --- | --- |
| `FRN-50K` `train.parquet` (`CI 52954023877`, `history_only`) | **`REAL` (replay)** | Completed | `B1` / `BSP-low-EW` / `B-Opt` vs `A` | Drain `1,272.6 / 1,274.9 / 1,265.5` vs `1,319.7` | CI vs `A` crosses `0` (store-level min in `store_metrics.csv`) | `b1_sufficient_or_inconclusive` | Fair-tuned `BSP` within `0.18%` of `B1`; `O-Oracle = 447.2` |
| `FRN-50K` `eval.parquet` (`frn_eval_prereg_v3.json`) | **`REAL` (locked)** | **NOT dispatched** | `H1` signal vs control; `H2` tiered OR; `H3` `weather_lag1` | TBD (`CI frn-signal`) | TBD | TBD | SHA-256 `7ea57b78db29e2ed66a361735bd2152701a3bae5e4a38994e7187f3d79e131af` |
| `Corporación Favorita` (`benchmark_only`) | **`REAL` (gated)** | `SKIPPED_NO_CREDENTIALS` | `Global-GBDT` (`use_exogenous=True/False`) | TBD (needs `FAVORITA_DATA_DIR`) | TBD | TBD | Zero raw Kaggle CSVs committed ([licenses](darkstore_licenses.md)) |
| `M5 Forecasting` (`benchmark_only`) | **`REAL` (gated)** | `SKIPPED_NO_CREDENTIALS` | `Global-GBDT` (`use_exogenous=True/False`) | TBD (needs `M5_DATA_DIR`) | TBD | TBD | Zero raw Kaggle CSVs committed ([licenses](darkstore_licenses.md)) |
| `VN2` (`benchmark_only` / `AMBER`) | **`REAL` (gated)** | `SKIPPED_NO_CREDENTIALS` | `B-Opt` vs `Global-GBDT` / `DualBal` / `Emp-NV` | Synthetic smoke only (`480 / 337 / 223`) | TBD | `True` (synthetic only) | Real CSV login-gated; never cite smoke as real |
| `synapse_darkstore` (`6` presets, `eval_suite --reps 30`) | **`CARDBOARD`** | Pending CI `darkstore-hardsuite` | `SYNAPSE Dark-Store` vs `Row-1 IndependentTunedOR` | TBD (`₹/day`) | TBD (worst store & rep) | TBD | Synthetic physics, modeled rain/markdown/shrinkage |
| `hard_cases.py` (`20` ugly cases) | **`CARDBOARD`** | Pending post-merge verifier | Safeguard & conservation checks | N/A (pass/fail) | N/A | N/A | Mass/cash conservation, `DarkStoreObs` opacity, `FoodSafetyError` |

## 2. What Is `REAL` vs What Is `CARDBOARD`

- **`REAL`:** Public retail sales series (`FRN-50K`, `CC BY 4.0`; `Favorita`/`M5`/`VN2`, `benchmark_only` under login/competition rules). Still **not** live dark-store P&L until paired with real retailer CSVs and counted shelves.
- **`CARDBOARD`:** Synthetic `DarkStoreWorld` presets (`calm`, `monsoon_double_whammy`, `persistent_phantom`, `mw_rationing`, `markdown_cannibalization`, `chiller_cap`), hand-parameterized markdown elasticity, rain surge multipliers, lost-basket penalties, and persistent phantom injection. Use the downloadable **`darkstore_proof_pack.json`** (`where_it_fails` first) for demos — never as ROI proof.

## 3. Session Reality Score (`0–4` Placeholder)

- **Current score:** **`PENDING (0–4)`** — to be scored after CI (`frn-signal` + `darkstore-hardsuite`), post-merge verifier, and real operator pilot check.
  - `+1` Conservation, `FoodSafetyError`, `DarkStoreObs` opacity, and 20 hard-case tests green in CI.
  - `+1` `FRN-50K` `eval.parquet` (`prereg v3`) executed once with Holm `α=0.025` verdict reported honestly (even if null).
  - `+1` At least one `REAL` external panel (`Favorita`, `M5`, or `VN2`) executed without synthetic fallback.
  - `+1` At least `1` real store CSV + physical shelf-count override logged via `web_shadow` (see [shadow_audit_pilot.md](shadow_audit_pilot.md)).

## 4. Mandatory 1-Line Lesson (Coordinator Fills After CI / Verifier)

- **Lesson:** _TBD — coordinator to replace with 1 blunt sentence recording the main CI/verifier finding or failure mode._

## 5. References

- [`docs/frn_eval_prereg_v3.md`](frn_eval_prereg_v3.md) · [`docs/replenishment_v2_results.md`](replenishment_v2_results.md) · [`docs/darkstore_licenses.md`](darkstore_licenses.md) · [`docs/shadow_audit_pilot.md`](shadow_audit_pilot.md)
