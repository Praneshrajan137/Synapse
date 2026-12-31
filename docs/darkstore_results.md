# Dark-Store Frontier v1 — Scientific & Reality Ledger

**Honesty rule:** **`REAL`** (public retail replay / locked / gated) and **`CARDBOARD`** (`synapse_darkstore` synthetic physics) never mix. Latest CI: [`52996039741`](https://github.com/Praneshrajan137/Synapse/actions/runs/52996039741) (`61345b7`, `allow_holdout_eval=false`, **`19m33s`** total `<= 30m` budget, **zero `torch`** in `pip_freeze.txt`): **`frn-signal` PASS (`15m40s`, peak `3.88 GiB`)**, **`darkstore-hardsuite` PASS (`3m53s`)**.

## 1. `REAL` Panels (`FRN-50K` 64 Stores, Paired BCa 95% CI, Holm `α=0.025`)

| Panel / Run | Status | Row-1 Rival vs Arm | Mean 64-Store Drain / Fill | Δ vs Prior / Rival [95% BCa CI] | Holm (`α=0.025`) | Verdict / Caveat |
| --- | --- | --- | --- | --- | --- | --- |
| `FRN-50K` `train.parquet` `history_only` (`CI 52954023877`) | Replay PASS | `A` vs `B1` / `BSP-low-EW` / `B-Opt` | `1,319.72` (`0.837`) vs `1,272.63` (`0.816`) / `1,274.89` (`0.817`) / `1,265.54` (`0.814`) | CIs vs `A` cross `0` (`B-Opt +54.18 [-2.65, +113.10]`) | `b1_sufficient_or_inconclusive` | Baseline (`tier_by=None` bug hurt `CBS`/`Emp-NV`/`DualBal` at `1,633–1,736`) |
| `FRN-50K` `train.parquet` `promo_known_hypothetical` (`CI 52996039741`) | **Replay PASS** (0 `torch`) | `A` vs `B1` / `BSP-low-EW` / `B-Opt` (`C-Null == B1`) | `1,319.72` (`0.837`) vs `1,266.58` (`0.813`) / `1,275.50` (`0.810`) / `1,274.63` (`0.805`) | vs `history_only` (per-store): `B1 +0.09 [-0.18, +0.37]` (**`+0.48%`**, worst `-3.66`), `BSP -0.01 [-0.21, +0.20]` (`-0.05%`), `B-Opt -0.14 [-0.40, +0.12]` (`-0.72%`) | **False** (`H1` **`FALLS`**; vs `A` also crosses `0`: `B1 +0.83 [-0.07, +1.80]`) | `O-Oracle=447.22` (`0.956`); `A`/`O-Oracle` exact `0.00%` match; `bopt_beats_b1=False` (`+0.13 [-0.30, +0.61]`). Note: `CBS`/`Emp-NV`/`DualBal` jumped `+17.2%` to `+22.6%` (`1,352.55` / `1,389.56` / `1,320.75`, Holm True) — **confounded with the `tier_by=shelf_life_hours` fairness fix**, NOT pure promo lift! |
| `FRN-50K` `eval.parquet` (`frn_eval_prereg_v3.json`) | **NOT dispatched** | Locked holdout (1 shot) | Unrun — **recommend HOLD** | `H1` missed `>=3%` on `train.parquet` | Unrun | SHA-256 `7ea57b78db29e2ed66a361735bd2152701a3bae5e4a38994e7187f3d79e131af` |
| `Favorita` / `M5` / `VN2` (`benchmark_only`) | `SKIPPED_NO_CREDENTIALS` | Env secrets unset | Unrun | Unrun | Unrun | `external_datasets.log`: exact `SKIPPED_NO_CREDENTIALS` for `favorita` & `m5`; `VN2` login-gated |

## 2. `CARDBOARD` — `synapse_darkstore` (`CI 52996039741` vs `52994281035`, `--reps 30`, `horizon_days=30`, `seed=20261231`)

All 6 presets: `is_cardboard=true`, `conserved=true`, `synapse_max_violations=0`, `noise_floor_delta=0.0`. Units: synthetic `₹/30d`. Policy simplification (`61345b7`: `use_lateral_rebalance=False` default, `_greedy_mw_alloc` gated to binding caps, markdowns gated on MW/rider/cap scarcity) **improved 6/6 presets**.

| Preset | R1 Mean / Worst Store | SY v1 (`9384a8c`) | SY v2 (`61345b7`) / Worst Store | v2 − v1 | Mean Δ (v2−R1) [BCa 95% CI] | Worst Rep Δ | Holm `α=0.025` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `calm` | `3,560.24` / `-579.65` | `12,985.03` | `13,160.07` / `1,393.10` | **`+175.04`** | `+9,599.82` `[+9,158.06, +10,041.73]` | `+6,650.46` | **True** |
| `monsoon_double_whammy` | `1,078.98` / `-1,441.38` | `2,265.68` | `3,154.01` / `-860.42` | **`+888.32`** | `+2,075.03` `[+1,804.08, +2,377.31]` | `+684.56` | **True** |
| `persistent_phantom` | `-8,380.18` / `-5,012.34` | `6,555.27` | `6,759.77` / **`-802.11`** | **`+204.50`** | `+15,139.96` `[+14,331.90, +15,952.75]` | `+11,271.22` | **True** |
| `mw_rationing` | `-632.76` / `-1,349.67` | **`-742.21`** | **`-113.39`** / `-1,176.35` | **`+628.82`** | **`+519.37`** `[+402.89, +711.92]` | **`-95.85`** | **True** *(flipped!)* |
| `markdown_cannibalization` | `5,066.68` / `-249.09` | `12,142.10` | `12,371.36` / `1,041.57` | **`+229.26`** | `+7,304.68` `[+6,954.19, +7,629.75]` | `+4,976.70` | **True** |
| `chiller_cap` | `-6,971.88` / `-2,509.18` | `-2,862.02` | `-2,445.88` / `-1,604.33` | **`+416.14`** | `+4,526.00` `[+4,273.10, +4,816.89]` | `+2,823.85` | **True** |

**v2 leave-one-out ablations (`Δ = SY v2 − variant`; `*` = Holm `α=0.025` helped):**

| Preset | `no_signal` | `no_evsi` | `no_markdown` | `no_network_alloc` | `with_rebalance` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `calm` | `+5,273.13`* | `+479.49`* | `+1,880.38`* | `0.00` | `+215.02`* *(hurts ON)* |
| `monsoon_double_whammy` | `+1,524.68`* | `+89.82`* | `+97.93` *(was `-539.54`)* | `0.00` | `+88.89`* *(hurts ON)* |
| `persistent_phantom` | `+7,536.02`* | `+3,415.89`* | `+3,300.72`* | `0.00` | `+204.37` *(hurts ON)* |
| `mw_rationing` | `+661.11`* | `-13.38` | **`-202.01`** *(was `-630.28`)* | `0.00` | `+40.53`* *(hurts ON)* |
| `markdown_cannibalization` | `+6,859.96`* | `-12.74` | `0.00` (guarded) | `0.00` | `+218.44`* *(hurts ON)* |
| `chiller_cap` | `+1,814.95`* | **`-203.65`** | `-2.90` *(was `-423.94`)* | `+3,352.80`* | `+8.66` *(hurts ON)* |

`with_rebalance` hurt **6/6** presets when re-enabled (4/6 Holm-significant); `no_network_alloc` is now `0.00` on 5/6 unconstrained presets while keeping `+3,352.80`* on `chiller_cap`. Remaining weak spots: `mw_rationing` `worst_rep_Δ = -95.85` & `no_markdown = -202.01`, `chiller_cap` `no_evsi = -203.65`, `persistent_phantom` worst store dipped `-579.35 -> -802.11`.

## 3. Local & Live Browser Verification

- `9384a8c` browser check (`http://127.0.0.1:8000`): above-the-fold `"Where this fails"` strip visible (minor clip at `862px`); Tabs 1–3 intact; Tab 4 `CARDBOARD SIMULATION`, `Conserved: YES`, `Spoilage %` fixed to `2.1%`–`14.9%`, signed Deltas, Proof Pack HTTP `200` (`2,997B`), `0` console / HTTP `>=400` errors. *(Note: UI default toggle `abl-lat` unchecked updated in `61345b7`, not re-screenshotted yet.)*

## 4. Session Reality Score (`0–4`, min row = truth — do NOT sum)

| Row | Score (`0–4`) | Rationale |
| --- | :---: | --- |
| `FRN-50K train.parquet` | `2` | Both `history_only` & `promo_known_hypothetical` ran cleanly; `H1` **FALLS** (`+0.48%` on `B1`, Holm `False`) |
| `FRN-50K eval.parquet` (`prereg v3`) | **`0`** | Untouched — holdout preserved because `H1` missed `>=3%` on `train.parquet` |
| External real panels (`Favorita` / `M5` / `VN2`) | **`0`** | Untouched — `SKIPPED_NO_CREDENTIALS` |
| `synapse_darkstore` (`CARDBOARD` 30-rep) | `2` | Conserved, 6/6 simplified wins over R1 (Holm True), synthetic only |
| `web_shadow` pilot UI | `2` | Live browser smoke green (`9384a8c`); `0` real retailer CSVs / counted shelves |
| **Overall (= `min` across rows)** | **`0`** | Honest early **`NO`** on `H1` before burning `eval.parquet`; blocked on real data & pilot |

## 5. Mandatory 1-Line Notion Lesson

- **Lesson:** Notion's rule to *"write the 'no' first, ablate each lever, and report the worst beside the mean"* paid off twice — subtraction raised **6/6** dark-store presets (`mw_rationing` `-109.45 -> +519.37`) and real `FRN-50K` `train.parquet` falsified `H1` (`+0.48%`, Holm `False`) *before* we burned the pristine `eval.parquet` shot — while its emphasis on aggregate R² cues (`F-138`: `46.6%` store-day) missed that SKU-level noise and censoring leave `$819/day` unreachable by known promo flags alone.

Refs: [`frn_eval_prereg_v3.md`](frn_eval_prereg_v3.md) · [`replenishment_v2_results.md`](replenishment_v2_results.md) · [`darkstore_licenses.md`](darkstore_licenses.md) · [`shadow_audit_pilot.md`](shadow_audit_pilot.md)
