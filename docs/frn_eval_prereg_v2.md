# FRN `eval.parquet` Pre-Registration Manifest (v2)

> **Status:** DRAFT — Pending human review BEFORE executing the single holdout shot.  
> **Canonical JSON:** [`synapse_replenishment/configs/frn_eval_prereg_v2.json`](../synapse_replenishment/configs/frn_eval_prereg_v2.json)  
> **Canonical SHA-256 (`canonical_sha256`):** `0c6d1b2094282843c779c3d832b5fd20dfbb4f3898e67c97d49c2be961c3ea1c`

## 1. Frozen Dataset, Cohort & Objective

| Field | Locked Value |
| --- | --- |
| Dataset / Rev | `Dingdong-Inc/FreshRetailNet-50K` (CC BY 4.0), rev `c374e85975c82816c495acfa904cc55ab14a47d3` |
| Holdout File | `eval.parquet` (SHA-256 `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e`) — **1 shot allowed** |
| Censoring Recovery | `exposure_profile` (causal 2-stage, `PRIOR_SHRINKAGE_MASS=0.10`; weather columns never read) |
| Cohort / Seed | `max_stores=64`, `max_series=1000`, `seed=20261223`, `train_days=54`, `fit_start_day=14`, `val_days=14`, `min_train_mean_units=1.0`, `min_train_instock_days=10` |
| Case Pack | Primary: `case_pack=1`. Optional secondary: `case_pack=6` (**counts as a separate holdout read — do not tune between packs**) |
| Weights | `PRIMARY`: `margin=0.38`, `beyond=0.0`, `carrying=0.25` (critical fractile `tau=0.38`) |
| B-Opt Config | `M=64`, `correlation_mode=independent_daily`, `max_candidates=0` (full pack grid), `use_analytic=true` |
| Config File | `synapse_replenishment/configs/session2_scale.yaml` (`eval_drain_out=true`; workflow CLI overrides YAML defaults `bopt_use_analytic=false`/`weights_grid=band` via `--use-analytic` and `-f weights_grid=primary`) |

## 2. Exploratory Reference (`train.parquet`, NOT Holdout)

CI run **`52948404237`** (`git d7fb31d`, `64` stores, `exposure_profile`, `case_pack=1`, `PRIMARY` weights; **exploratory only**):

- **`B-Opt`**: `1,265.54` drain (`1,110.98` raw, `1,305.00` zero-salvage, fill `0.814` store-mean)
- **`B1`** (and `C-Null`): `1,272.63` drain (`1,105.56` raw, `1,316.08` zero-salvage, fill `0.816` store-mean)
- **`A` (static I2)**: `1,319.72` drain (`1,161.61` raw, `1,393.61` zero-salvage, fill `0.837` store-mean)
- **`O-Oracle`**: `293.45` raw (`501.93` zero-salvage; `drain_cost=0.00` bug in `52948404237`, fixed in `92f78b9`)
- **Caveat on OR baselines:** `CBS` (`1,701.35`), `BSP-low-EW` (`1,800.39`), `DualBal` (`2,097.47`), and `Emp-NV` (`2,309.90`) were **untuned** on `or_eval_hourly` in `52948404237`; all four were fair-tuned on `val` with `B1`-aligned causal forecasts in `92f78b9` prior to any `eval.parquet` shot.
- **`C-Residual`:** **FROZEN** (archived; not re-enabled unless `>=2%` improvement over the best non-residual arm across required regimes).

## 3. Pre-Registered Hypotheses & Kill/Pass Criteria

- **Primary (`H1`):** On `eval.parquet` (`exposure_profile`, `case_pack=1`, `PRIMARY`), `B-Opt` reduces paired store-level **`drain_cost`** vs static baseline `A`.
- **Secondary (`H2`):** On the same cohort, `B-Opt` reduces paired store-level **`drain_cost`** vs causal LGBM base-stock `B1`.
- **Descriptive (`H3`):** Report `raw_cost`, `zs_cost`, `fill_rate`, and fair-tuned `BSP-low-EW`, `CBS`, `Emp-NV`, `DualBal`, plus `O-Oracle` headroom. Do not re-run `eval.parquet` after inspecting outputs.
- **Decision Rule (strict, fail-closed):**
  - **Inference:** Paired store-level **BCa 95% CI** (`upper < 0` for cost reduction) with **Holm-Bonferroni** step-down at one-sided **`alpha=0.025`**, fail-closed `holm_ok=False` when missing/unverified (`synapse_replenishment/eval_stats.py`).
  - **Primary Metric:** `drain_cost` (common-tail drain-out eliminates terminal stuffing bias).
  - **Secondary Metrics:** `raw_cost` and `fill_rate` (pre-registered guard: `fill_rate` drop **`<= 0.02`**; note `store_metric_verdict` enforces an even stricter default `max_fill_drop=0.01`).
  - **Pass / Fail:** Pass only if BCa 95% CI upper `< 0`, `holm_ok == True`, and `fill_rate` drop guard clears. Otherwise **FAIL / INCONCLUSIVE** — do not claim win or re-shoot `eval.parquet`.

## 4. Known Limitations & Disclosures

1. **Censoring bias:** Under synthetic `false_flag_rate=0.05`, `censoring.py` records `oos_hour_bias=+0.0501`; real `eval.parquet` results depend on `hours_stock_status` label accuracy.
2. **Oracle headroom:** `O-Oracle` (`293.45` raw vs `B-Opt` `1,110.98` raw on `train.parquet`) shows large forecast/information headroom — simulated replay is not realized retailer savings.
3. **Single holdout shot:** One dispatch consumes the pristine holdout for `case_pack=1`. Secondary `case_pack=6` must be explicitly authorized by the owner prior to dispatch.

## 5. Exact Holdout Dispatch Command (DO NOT RUN Until Approved)

```bash
gh workflow run replenishment-scale.yml \
  -f config=synapse_replenishment/configs/session2_scale.yaml \
  -f mode=exposure_profile \
  -f case_pack=1 \
  -f bopt_samples=64 \
  -f weights_grid=primary \
  -f allow_holdout_eval=true \
  -f prereg_manifest=synapse_replenishment/configs/frn_eval_prereg_v2.json \
  -f prereg_sha256=0c6d1b2094282843c779c3d832b5fd20dfbb4f3898e67c97d49c2be961c3ea1c
```
