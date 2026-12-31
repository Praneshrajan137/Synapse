# Replenishment v2 — Scientific Results Ledger

**Honesty label:** Every figure below is from **simulated replay** (exploratory `train.parquet` or labeled **SYNTHETIC** tests) — **not** the locked `eval.parquet` holdout and **not** realized retailer savings.

## 1. Dec 24 CI Run `51630813334` (`4e9f544`, old censoring, `M=64` MC)

- **Artifact status:** Primary JSON/summary for CI `51630813334` (`4e9f544`, `M=64` MC) is **not present in this workspace** — referenced from prior audit only (no per-arm numbers invented here).
- **Known defect on that baseline:** Old `censoring.py` exhibited **`-0.073` censoring bias** (reproduced locally on `seed=7` at `-0.0733`; `seed=20261223` `-0.0547` full / `-0.0797` eval-only), caused by leaving early-stockout days (`mass < MIN_PROFILE_MASS = 0.25`) at zero imputed units plus crossing-hour truncation.
- *Separate Dec 23 artifact on disk (do not conflate with `51630813334`):* `session2_20261223T172502Z_3d48877` (`6d18054`, `M=16`, `705.78s`, `exposure_profile`, `pack=1`): `A=287.939`, `B1=215.968`, `B-Opt=222.347`, `C-Residual` mean `210.485 ± 1.162`, `O-Oracle=70.624` raw.

## 2. Dec 31 CI Run `52948404237` (`d7fb31d`, causal 2-stage censoring, `--use-analytic`)

Source: `artifacts/ci_52948404237_frn/session2_20261231T103125Z_2eaf250/{summary.md,store_metrics.csv}` (`train.parquet`, `64` stores, `exposure_profile`, `case_pack=1`, `PRIMARY` weights `margin=0.38, beyond=0.0, carrying=0.25`, `seed=20261223`, runner **`594.76s`** / CI wall `10m35s` incl. setup, peak RSS **`3,859.4 MiB`**; censoring bias fixed to `-0.0174` on `seed=20261223` / `-0.0227` on `seed=7`, caveat **`+0.0501`** under synthetic `false_flag_rate=0.05`).

| Arm | Drain | Raw | Zero-Salv | Fill (store / pool) | Waste% | Latency (ms/store) | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `B-Opt` | **1,265.541** | 1,110.977 | 1,304.998 | 0.814 / 0.811 | 2.57% | **4,343.6** | `4,344 ms` (~465× `B1`) |
| `B1` | 1,272.633 | **1,105.555** | 1,316.084 | 0.816 / 0.813 | 2.62% | **9.3** | causal LGBM |
| `C-Null` | 1,272.633 | 1,105.555 | 1,316.084 | 0.816 / 0.813 | 2.62% | 9.2 | `PackRnd/AlphaBnd 0.0%` |
| `A` | 1,319.719 | 1,161.613 | 1,393.609 | 0.837 / 0.839 | 5.25% | 8.9 | static I2 |
| `CBS` | 1,701.348 | 1,543.054 | 1,614.780 | 0.753 / 0.746 | 4.60% | 9.4 | **untuned / `b2_h`** |
| `BSP-low-EW` | 1,800.387 | 1,648.707 | 1,700.322 | 0.726 / 0.717 | 4.12% | 13.2 | **untuned / `b2_h`** |
| `DualBal` | 2,097.469 | 1,956.734 | 1,989.478 | 0.642 / 0.634 | 2.65% | 12.9 | **untuned / `b2_h`** |
| `Emp-NV` | 2,309.901 | 2,160.987 | 2,182.377 | 0.596 / 0.585 | 2.05% | 58.6 | **untuned / `b2_h`** |
| `O-Oracle` | `NaN` (bug) | **293.451** | 501.926 | 0.956 / 0.959 | 1.08% | 9.6 | `n_dr=0` -> parsed `0.00` |

**3 bugs caught by `52948404237` (plus SYNTHETIC VN2 job `artifacts/ci_52948404237_vn2/summary.md`):**
1. **Vacuous `all([])` verdict** (`learned_policy_wins — All 0 C-Residual seeds beat B1 and B-Opt`) -> fixed in `2e1f400` (`eval_stats.py`: explicit `n_s == 0` guard).
2. **Untuned OR baselines + missing `O-Oracle` drain** (`b2_h` static forecast & hardcoded defaults; empty `drain_cost`) -> fixed in `92f78b9` (`session2_eval.py`: `val`-tuned on `B1`-aligned `ev_d` + `_eval_drain`).
3. **VN2 weekly `B-Opt` blow-up** (holding cost ~1,460× too small + zeroed `open_age_hours`: `3,496.47 / 2,143.00 / 1,153.92` on SYNTHETIC VN2) -> fixed in `6493461` (`policies_global.py`).

## 3. Synthetic Fair-Tuned Evidence (`92f78b9` & `6493461`) — **SYNTHETIC ONLY**

- **FRN-shaped synthetic (`92f78b9`, `4×4` SKUs, 72d, `seed=31`, `pack=1`, `PRIMARY`; tuned `B1 = 17.122`, fill `0.954`):** Once tuned on `val` with `ev_d`, **`DualBal` (`30.445 → 14.152`, `-53.5%`, fill `0.901`)**, **`Emp-NV` (`30.492 → 15.241`, `-50.0%`, fill `0.901`)**, and **`CBS` (`22.297 → 16.409`, `-26.4%`, fill `0.862`)** all **beat `B1`**; `BSP-low-EW` improved `24.817 → 17.520` (`-29.4%`, fill `0.946`).
- **VN2 synthetic (`6493461`, `3×2` SKUs, 32w, `eval_weeks=12`, `seed=20261231`):** `B-Opt` dropped **`3,496.47 → 480.05`** (`τ=0.38`, vs `Global-GBDT 465.05`, `Emp-NV 466.21`, `DualBal 497.89`, `A/B1/BSP 567.53`), **`2,143.00 → 337.00`** (`τ=0.50`, vs `Emp-NV 352.00`, `DualBal 360.00`, `Global-GBDT 364.00`, `A/B1/BSP 540.00`), and **`1,153.92 → 223.15`** (`τ=0.65`, vs `DualBal 239.31`, `Emp-NV 254.08`, `Global-GBDT 257.62`, `A/B1/BSP 301.38`). *(Overlapping weekly orders run CRN despite the `B-Opt(analytic)` label.)* Kill gate: **`C-Residual: FREEZE`**.

## 4. Dec 31 CI Run `52954023877` (`961d32d`, fair-tuned OR baselines + fixed `O-Oracle` drain)

Source: `artifacts/ci_52954023877_frn/session2_20261231T111157Z_2eaf250/{summary.md,store_metrics.csv}` (`train.parquet`, `64` stores, `exposure_profile`, `case_pack=1`, `PRIMARY`, runner **`1,107.73s`** / CI wall **`19m18s`**, peak RSS **`4,113.1 MiB`**; verdict **`b1_sufficient_or_inconclusive — No C-Residual seeds ran (drain_cost)`**; VN2 SYNTHETIC smoke passed in **`33s`** with `B-Opt = 480.05 / 337.00 / 223.15`, Holm `True` at all 3 `τ`).

| Arm | Drain | Raw | Zero-Salv | Fill (store) | Waste Units | Latency (ms/store) | Paired vs `A` (Drain, 95% CI) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `O-Oracle` | **447.222** | **293.451** | 501.926 | 0.956 | 2,179 | 15.6 | `+872.50` `[+735.71, +1018.08]` |
| `B-Opt` | **1,265.541** | 1,110.977 | **1,304.998** | 0.814 | **4,364** | 7,495.7 | `+54.18` `[-2.65, +113.10]` |
| `B1` (`C-Null` exact) | 1,272.633 | **1,105.555** | 1,316.084 | 0.816 | 4,460 | **15.2** | `+47.09` `[-12.95, +107.23]` |
| `BSP-low-EW` (tuned) | 1,274.892 | 1,105.929 | 1,321.379 | **0.817** | 4,601 | **26.5** | `+44.83` `[-16.56, +102.90]` |
| `A` (static I2) | 1,319.719 | 1,161.613 | 1,393.609 | 0.837 | 9,221 | 14.9 | baseline |
| `CBS` (tuned) | 1,633.225 | 1,468.030 | 1,566.843 | 0.783 | 8,925 | 15.6 | `-313.51` `[-421.91, -217.09]` |
| `DualBal` (tuned) | 1,705.556 | 1,545.517 | 1,615.383 | 0.761 | 7,969 | 23.7 | `-385.84` `[-513.75, -283.71]` |
| `Emp-NV` (tuned) | 1,736.088 | 1,577.025 | 1,639.451 | 0.752 | 7,776 | 67.2 | `-416.37` `[-530.56, -304.39]` |

- **Key scientific finding:** Fair-tuning `BSP-low-EW` dropped it **`1,800.39 → 1,274.89` (`-29.2%`)** — tying `B1` within **`0.18%`** and `B-Opt` within **`0.73%`** at **`283×`** lower latency than `B-Opt` (`7,496 ms`). All three cut physical waste **in half** vs `A` (`9,221 → 4,364–4,601`), yet all three 95% CIs vs `A` cross zero on `drain_cost`, while `O-Oracle` sits **`$818.32/day`** lower (`447.22` vs `1,265.54`). Ordering math is saturated; real gains live in forecast/demand signals + phantom-stock audits.

- **`eval.parquet` holdout lock:** **NOT dispatched.** Canonical manifest [`frn_eval_prereg_v2.json`](../synapse_replenishment/configs/frn_eval_prereg_v2.json) SHA-256 **`0c6d1b2094282843c779c3d832b5fd20dfbb4f3898e67c97d49c2be961c3ea1c`** (`1` shot `case_pack=1`; `case_pack=6` separate auth). Pass requires BCa 95% CI upper `< 0`, Holm-Bonferroni `alpha=0.025` (`holm_ok==True`, fail-closed), `fill_rate` drop `<=0.02` (code default `0.01`). See [`docs/frn_eval_prereg_v2.md`](frn_eval_prereg_v2.md).
- **`C-Residual` status:** **FROZEN** & archived (`archive/replenishment_benchmarks/`); re-enable only on `>=2%` win over the best non-residual arm across required regimes.

## 5. Code & Wedge Scorecard

- **LOC ratchet:** `synapse_replenishment/**/*.py` **`20,796 → 9,988L` (`-10,808L`, `-52.0%`)**, all new/split modules `<=600L` (`b_opt.py 414`, `b_opt_math.py 335`, `run_session2.py 520`, `session2_eval.py 480`, `censoring.py 500`, `phantom.py 343`, `policies_global.py 283`, `csv_ingest.py 400`).
- **Original 5/5 bugs fixed red→green:** OR arms wired in `base_arm_factories`; `Emp-NV` holding cost; `holm_ok` fails closed; `clip_rate` split (`pack_rounded_rate` / `alpha_bound_rate`); CLI `BooleanOptionalAction` default `None`.
- **Licenses & CI budget ([`docs/replenishment_v2_licenses.md`](replenishment_v2_licenses.md)):** FRN-50K **`GREEN`** (CC BY 4.0); VN2 **`AMBER`** (no OSI/CC license, DataSource.ai auth gate, zero raw CSVs committed); Chronos-3 **`GREEN`** (Apache-2.0, optional Colab stretch behind `ENABLE_CHRONOS3_TINY = False`). Workflow `replenishment-scale.yml` capped at `10 + 20 = 30 runner-min` (`0.50 runner-hr`; `1.00` 2-vCPU / `2.00` 4-vCPU-hr max).
