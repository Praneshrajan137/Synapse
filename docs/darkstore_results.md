# Dark-Store Frontier v1 — Scientific & Reality Ledger

**Honesty rule:** **`REAL`** (public retail replay / locked / gated) and **`CARDBOARD`** (`synapse_darkstore` synthetic physics) never mix. CI run [`52994281035`](https://github.com/Praneshrajan137/Synapse/actions/runs/52994281035) (`feat/darkstore-frontier-v1` @ `9384a8c`, `allow_holdout_eval=false`, budget `18+12=30 min`): **`darkstore-hardsuite` PASS (`3m20s`)**, **`frn-signal` FAIL (`1m58s`)**.

## 1. `REAL` Panels (Simulated Replay / Locked / Gated)

| Panel / Run | Status | Row-1 Rival vs Arm | Mean (Drain / Fill) | Worst / Paired 95% CI | Holm (`α=0.025`) | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `FRN-50K` `train.parquet` `history_only` (`CI 52954023877`) | Replay PASS | `A` vs `B1` / `BSP-low-EW` / `B-Opt` | `1,319.7` (`0.837`) vs `1,272.6` (`0.816`) / `1,274.9` (`0.817`) / `1,265.5` (`0.814`) | `B1 +47.09 [-12.95, +107.23]`, `BSP +44.83 [-16.56, +102.90]`, `B-Opt +54.18 [-2.65, +113.10]` | `b1_sufficient_or_inconclusive` | `>=3%` gain **not** proven (CIs cross `0`; `B-Opt` `+4.1%` pt only); `O-Oracle=447.2` (`0.956`) |
| `FRN-50K` `train.parquet` `promo_known_hypothetical` (`CI 52994281035`) | **FAIL** (`1m58s`) | `exposure_profile`, `case_pack=1` | No artifacts produced | `ModuleNotFoundError: No module named 'torch'` | Not reached | `session2_eval.py:156,242` `_c_null()` loads `archive/replenishment_benchmarks/c_residual.py:16` (`import torch`); absent in lean runner pip install |
| `FRN-50K` `eval.parquet` (`frn_eval_prereg_v3.json`) | **NOT dispatched** | Locked holdout | Unrun — awaiting 1-line owner approval | Unrun | Unrun | SHA-256 `7ea57b78db29e2ed66a361735bd2152701a3bae5e4a38994e7187f3d79e131af` |
| `Corporación Favorita` (`benchmark_only`) | `SKIPPED_NO_CREDENTIALS` | `FAVORITA_DATA_DIR` unset | Unrun | Unrun | Unrun | `external_datasets.log`: `SKIPPED_NO_CREDENTIALS: favorita (configure FAVORITA_DATA_DIR secret)` |
| `M5 Forecasting` (`benchmark_only`) | `SKIPPED_NO_CREDENTIALS` | `M5_DATA_DIR` unset | Unrun | Unrun | Unrun | `external_datasets.log`: `SKIPPED_NO_CREDENTIALS: m5 (configure M5_DATA_DIR secret)` |
| `VN2` (`benchmark_only` / `AMBER`) | `SKIPPED_NO_CREDENTIALS` | Auth-gated CSV | Unrun (Colab/manual) | Unrun | Unrun | Never cite synthetic smoke (`480/337/223`) as real |

## 2. `CARDBOARD` — `synapse_darkstore` (`CI 52994281035`, `--reps 30`, `horizon_days=30`, `seed=20261231`)

All 6 presets: `is_cardboard=true`, `conserved=true`, `synapse_max_violations=0`, `noise_floor_delta=0.0`. Units: synthetic `₹/30d`.

| Preset | R1 Rival Mean / Med | R1 Worst Rep / Store | SYNAPSE Mean / Med | SY Worst Rep / Store | Mean Δ (SY−R1) [BCa 95% CI] | Worst Rep Δ | Holm `α=0.025` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `calm` | `3,560.24` / `3,631.97` | `149.54` / `-579.65` | `12,985.03` / `12,992.75` | `10,267.89` / `1,277.07` | `+9,424.79` `[+8,969.03, +9,916.37]` | `+6,736.14` | **True** |
| `monsoon_double_whammy` | `1,078.98` / `1,218.38` | `-1,676.33` / `-1,441.38` | `2,265.68` / `2,120.26` | `746.68` / **`-1,806.62`** | `+1,186.70` `[+918.53, +1,498.12]` | `-282.75` | **True** |
| `persistent_phantom` | `-8,380.18` / `-7,995.84` | `-16,136.18` / `-5,012.34` | `6,555.27` / `6,893.31` | `3,356.91` / `-579.35` | `+14,935.46` `[+14,062.76, +15,782.21]` | `+10,404.63` | **True** |
| `mw_rationing` | **`-632.76`** / `-541.72` | `-2,693.85` / `-1,349.67` | **`-742.21`** / `-808.84` | `-1,738.82` / **`-1,903.54`** | **`-109.45`** `[-280.34, +114.94]` | `-1,086.34` | **False (loses)** |
| `markdown_cannibalization` | `5,066.68` / `5,128.93` | `3,007.93` / `-249.09` | `12,142.10` / `12,284.70` | `7,973.90` / `963.68` | `+7,075.42` `[+6,709.47, +7,375.04]` | `+4,237.55` | **True** |
| `chiller_cap` | `-6,971.88` / `-7,459.75` | `-9,415.82` / `-2,509.18` | `-2,862.02` / `-3,178.91` | `-5,267.02` / `-1,588.03` | `+4,109.86` `[+3,852.90, +4,369.96]` | `+2,760.68` | **True** |

**Leave-one-out ablations (`Δ = SYNAPSE − ablation`; negative = switching OFF *improved* profit):**

| Preset | `no_signal` | `no_evsi` | `no_markdown` | `no_network_alloc` | `no_rebalance` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `calm` | `+5,283.14`* | `+443.31`* | `+1,923.56`* | **`-37.42`** | **`-206.75`** |
| `monsoon_double_whammy` | `+1,396.99`* | `+2.95` | **`-539.54`** | **`-290.72`** | **`-105.32`** |
| `persistent_phantom` | `+7,671.07`* | `+3,287.32`* | `+3,345.63`* | **`-96.05`** | **`-325.51`** |
| `mw_rationing` | `+566.42`* | **`-78.81`** | **`-630.28`** | **`-211.99`** | **`-70.47`** |
| `markdown_cannibalization` | `+6,928.71`* | **`-4.54`** | `0.00` (guarded) | **`-10.82`** | **`-217.22`** |
| `chiller_cap` | `+1,535.05`* | **`-231.43`** | **`-423.94`** | `+3,675.17`* | **`-38.48`** |

`*` = Holm `α=0.025` rejected (helped). Worst flips: `no_markdown` gained `+630.28` (`mw_rationing`), `+539.54` (`monsoon_double_whammy`), `+423.94` (`chiller_cap`); `no_rebalance` gained on **6/6** presets (`+38.48` to `+325.51`); `no_network_alloc` gained on **5/6** presets (helped only on `chiller_cap`).

## 3. Live Browser Smoke (`9384a8c`, `http://127.0.0.1:8000`)

Above-the-fold `"Where this fails"` strip visible (minor horizontal clip at `862px` width); Tabs 1–3 intact; Tab 4 `CARDBOARD SIMULATION` badges, 6/6 presets `Conserved: YES`, `Spoilage %` fixed to realistic `2.1%`–`14.9%`, signed Delta cells populated, `mw_rationing` honest `Where It Fails` callout, Reset/Undo & Proof Pack HTTP `200` download (`2,997B`), `0` console errors, `0` HTTP `>=400` errors.

## 4. Session Reality Score (`0–4`, min row = truth — do NOT sum)

| Row | Score (`0–4`) | Rationale |
| --- | :---: | --- |
| `FRN-50K train.parquet` | `2` | `history_only` ran (CIs cross `0`); `promo_known_hypothetical` CI failed on missing `torch` |
| `FRN-50K eval.parquet` (`prereg v3`) | **`0`** | Untouched — awaiting 1-line owner approval |
| External real panels (`Favorita` / `M5` / `VN2`) | **`0`** | Untouched — `SKIPPED_NO_CREDENTIALS` |
| `synapse_darkstore` (`CARDBOARD` 30-rep) | `2` | Conserved & verified; beats R1 on 5/6, loses `mw_rationing`; synthetic only |
| `web_shadow` pilot UI | `2` | Live browser smoke green; no real retailer CSV + shelf-count session yet |
| **Overall (= `min` across rows)** | **`0`** | Blocked on locked `eval.parquet` approval, external datasets, and 1 real-store pilot |

## 5. Mandatory 1-Line Notion Lesson

- **Lesson:** Notion's discipline of splitting `CARDBOARD` from `REAL`, putting `Worst` beside `Mean`, and running ablations exposed `mw_rationing` losing (`-109.45`) and three levers hurting profit when enabled (`no_markdown`, `no_rebalance`, `no_network_alloc`), while its local-test mindset missed the stripped CI runner lacking `torch` (`c_residual.py:16`) until `frn-signal` crashed in GitHub Actions at `1m58s`.

Refs: [`frn_eval_prereg_v3.md`](frn_eval_prereg_v3.md) · [`replenishment_v2_results.md`](replenishment_v2_results.md) · [`darkstore_licenses.md`](darkstore_licenses.md) · [`shadow_audit_pilot.md`](shadow_audit_pilot.md)
