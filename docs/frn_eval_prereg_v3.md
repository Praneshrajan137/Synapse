# FRN `eval.parquet` Pre-Registration Manifest (v3)

> **Status:** DRAFT — Pending human review BEFORE executing the single holdout shot. **Do NOT dispatch `eval.parquet`.**  
> **Supersedes:** [`frn_eval_prereg_v2.md`](frn_eval_prereg_v2.md) (superseded **before** dispatch; `eval.parquet` has never been run).  
> **Canonical JSON:** [`synapse_replenishment/configs/frn_eval_prereg_v3.json`](../synapse_replenishment/configs/frn_eval_prereg_v3.json)  
> **Canonical SHA-256 (`canonical_sha256`):** `7ea57b78db29e2ed66a361735bd2152701a3bae5e4a38994e7187f3d79e131af`

## 1. Frozen Dataset, Cohort & Fairness Locks

| Field | Locked Value |
| --- | --- |
| Dataset / Rev | `Dingdong-Inc/FreshRetailNet-50K` (CC BY 4.0), rev `c374e85975c82816c495acfa904cc55ab14a47d3` |
| Holdout File | `eval.parquet` (SHA-256 `1b118840664280c6b88bffc84c80ee1f54c05d911e354b7599e5da10995e960e`) — **1 shot allowed** |
| Censoring Recovery | `exposure_profile` (causal 2-stage, `PRIOR_SHRINKAGE_MASS=0.10`; MNAR flag inactive when recovery clears OOS) |
| Cohort / Seed | `max_stores=64`, `max_series=1000`, `seed=20261223`, `train_days=54`, `fit_start_day=14`, `val_days=14` |
| Case Pack / Weights | Primary `case_pack=1` (secondary `6` = separate read); `PRIMARY` (`margin=0.38`, `beyond=0.0`, `carrying=0.25`) |
| B-Opt Config | `M=64`, `correlation_mode=independent_daily`, `max_candidates=0`, `use_analytic=true` |
| Covariate Modes | Control: `history_only` · Signal: `promo_known_hypothetical` · Ablation: `weather_lag1_ablation` (lag-1 only) |
| OR Baseline Fairness | **All 4** OR arms (`BSP-low-EW`, `CBS`, `Emp-NV`, `DualBal`) tuned with `tier_by=shelf_life_hours`; `CBS` tunes `cap_factor` over `(1.15, 1.25, 1.40, 1.60)` |

## 2. Why `v3` Supersedes `v2` (Exploratory Evidence Only)

1. **Dropped signal (`F-138`, `docs/truth/log/session-08.md:3562-3583`):** `v2` hardcoded `covariate_mode="history_only"`, discarding `discount`, `holiday_flag`, and `activity_flag`. Post-run `F-138` showed discounts + holidays explain **46.6%** (1d) / **40.6%** (2d) variance (**41.8%** unseen shops; worth `-17.6` to `-37.2`/store-day), while realized weather moved 1d only `46.6% -> 46.9%` (`+0.3pp`) and hurt 2d `40.6% -> 39.4%`.
2. **OR baseline fairness bug:** Prior to `v3`, `CBS` (`cap_factor=1.25` hardcoded), `Emp-NV`, and `DualBal` were tuned with `tier_by=None` (one scalar across 17–119h shelf lives), unlike `A`, `B1`, and `BSP-low-EW`.
3. **Realized weather stays hard-blocked:** `precpt`, `avg_temperature`, `avg_humidity`, and `avg_wind_level` continue raising `CausalLeakageError` in **all** modes including `weather_lag1_ablation`.

## 3. Pre-Registered Hypotheses & Kill/Pass Criteria

- **`H1` (Primary — Signal vs Control):** On `eval.parquet` (`exposure_profile`, `case_pack=1`, `PRIMARY`), `promo_known_hypothetical` reduces paired store-level **`drain_cost`** by **`>= 3%`** vs `history_only` control (BCa 95% CI upper `< 0`, Holm step-down `alpha=0.025` one-sided, fail-closed `holm_ok`, `fill_rate` drop `<= 0.02`; code default `0.01`).
- **`H2` (Secondary — Fair-Tuned Row 1+ OR Baselines):** Evaluate fair-tuned `BSP-low-EW`, `CBS`, `Emp-NV`, and `DualBal` (all `tier_by=shelf_life_hours`, `CBS` `cap_factor` tuned) alongside `A`, `B1`, `B-Opt`, and `O-Oracle` headroom. `C-Residual` stays frozen unless `>= 2%` over the best non-residual arm.
- **`H3` (Ablation — Causal Weather Lag-1):** Compare `weather_lag1_ablation` (strictly lagged `precpt_lag1`/`temp_lag1` only; absent from FRN `manifest.py` cohort unless explicitly provided) vs `promo_known_hypothetical`. Expected result: **small/null lift**, consistent with `F-138`.

## 4. Draft Dispatch Command (DO NOT RUN Until Approved)

```bash
gh workflow run replenishment-scale.yml \
  -f config=synapse_replenishment/configs/session2_scale.yaml \
  -f covariate_mode=promo_known_hypothetical \
  -f mode=exposure_profile -f case_pack=1 -f bopt_samples=64 -f weights_grid=primary \
  -f allow_holdout_eval=true \
  -f prereg_manifest=synapse_replenishment/configs/frn_eval_prereg_v3.json \
  -f prereg_sha256=7ea57b78db29e2ed66a361735bd2152701a3bae5e4a38994e7187f3d79e131af
```
