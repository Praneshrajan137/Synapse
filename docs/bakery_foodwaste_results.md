# MIT Bakery Food-Waste Audit — `Reduce-Foodwaste-Dataset`

**Truth boundary:** **`REAL`** scaled store-day quantities (`is_scaled_units: true`, `currency_claimed: null`; **no fake €/$**) · **`PARAMETERIZED`** Newsvendor critical fractiles `CR ∈ {0.50, 0.65, 0.75, 0.85}` (`c_u=CR, c_o=1-CR`) · **`MISSING`** SKU IDs, prices, costs, promos, shelf counts, and `test.csv` `ordered`/`unsold`. Source: [`Green-AI-Hub-Mittelstand/Reduce-Foodwaste-Dataset`](https://github.com/Green-AI-Hub-Mittelstand/Reduce-Foodwaste-Dataset) (`MIT`, runtime-fetched to gitignored `artifacts/`). Run digest: `4d8bff4cd0f3179445f96179f7f659b86bdf9eb70601fdc12cfcb5b17323b749`.

**Where this fails first:** (1) `test.csv`+`truth.csv` omit `ordered`/`unsold` (no human incumbent on test); (2) `sales`/`unsold`/`ordered` are independently globally z-scored (`train+test sales` `n=6,717`, `mean=1.35e-16`, `std=1.0000` — minor preprocessing leak & unknown zero origin, so `%` WAPE/waste are not uniquely identifiable); (3) on `train-val`, `incumbent_ordered=sales+unsold>=sales` yields `lost=0.0` by identity on censored observed sales; (4) `ORACLE` uses hindsight day-`d` weather; (5) store-aggregate CSV triggers silent zero-clipping in `csv_ingest._num` *(resolved in `74e92e5`: loud warnings on negative `sales`/`on_hand`, `>15%` pre-scaled flag, and single-SKU aggregate)*.

## 1. Data & Conservation Audit (`ordered == sales + unsold`)

| File / Check | Count / Range / Value | SHA-256 / Detail |
| --- | --- | --- |
| `train.csv` | `5,142` rows, `9` stores, `2021-08-02 -> 2023-11-30` (`3,226` non-null `ord/uns` from `2022-07-05`) | `1038b1f2...1d99efc` · neg: `sales 47.9%`, `unsold 56.1%`, `ordered 49.8%` |
| `test.csv` + `truth.csv` | `1,575` rows, `27` weeks, `2023-12-01 -> 2024-05-31` (`row_id` 1:1 exact, `0` dups) | `test`: `ce4a387c...da048` · `truth`: `7e992a18...6de4e3` · `LICENSE`: `fc2f7d81...78286a` |
| Raw `ordered - (sales + unsold)` | `exact_zero=0.0%`, `within_1e-3=0.09%`, `MAE=0.5909`, `max=5.1756`, `bias=+0.1716` | Non-zero **only** due to independent global z-scoring |
| Affine `z_O = a·z_S + b·z_U + c` | `a=1.027084`, `b=0.280719`, `c=+0.209262`, **`R²=1.000000`**, `MAE=3.40e-16`, `max=3.55e-15` | Exact mass conservation holds across all `3,226` rows & 9 stores |
| Sellout censoring & waste | `unsold_min=-1.289811`: **`0.84%`** (`27/3,226`, 8/9 stores); naive `unsold<=0` flags `56.1%` | Mean unsold `0.3655 σ_S`; min-shifted upper bound **`<= 19.28%`** (`S_min>0`) |

## 2. Locked Out-of-Sample `test.csv` + `truth.csv` (`n=1,575`, 27 Weekly Blocks, Buffers Calibrated on `train-val` Only)

Strictly causal 1-step-ahead daily replenishment (`sales`/weather `< d`; `2/1,575` unseen `test.csv` `is_school_holiday` levels `day_before`/`day_after` map to `-1`). `ORACLE` quarantined as non-causal hindsight ceiling. Stats: `synapse_kernel.proof.analysis` 7-day block BCa 95% CI, Holm `α=0.025` one-sided vs `seasonal_dow_mean` (gain `= rival − arm`, `>0` wins).

| Arm (Row-1 Rival First) | MAE | RMSE | Bias | `WAPE\|z\|` / `WPE\|z\|` | `CR=0.50` Cost | `CR=0.65` Cost | `CR=0.75` Cost (`Δ [95% BCa]`, Holm) | `CR=0.85` Cost | `CR=0.75` Worst Store / Worst Week |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| `seasonal_dow_mean` *(Row-1)* | `0.8542` | `1.1118` | `+0.1696` | `1.051` / `+0.209` | `0.4214` | `0.4286` | `0.4195` *(rival)* | `0.3943` | — |
| **`ewma_causal`** *(no ML)* | **`0.6908`** | **`0.9044`** | **`-0.0054`** | **`0.850` / `-0.007`** | `0.3457` | **`0.3351`** | **`0.3140`** (`+0.1054 [+0.0884,+0.1258]`, **T**) | **`0.2726`** | `store_1:-0.0361` / **`w24:+0.0061`** |
| `lgbm_history_only` | `0.7140` | `0.9283` | `+0.0658` | `0.879` / `+0.081` | `0.3531` | `0.3496` | `0.3312` (`+0.0883 [+0.0657,+0.1097]`, **T**) | `0.2922` | `store_8:-0.0486` / `w24:-0.0538` |
| `lgbm_calendar_only` | `0.7097` | `0.9136` | `+0.0843` | `0.873` / `+0.104` | `0.3505` | `0.3435` | `0.3225` (`+0.0970 [+0.0765,+0.1197]`, **T**) | `0.2848` | `store_4:-0.0479` / `w24:-0.0145` |
| `lgbm_calendar_weather_lag1` | `0.7062` | `0.9107` | `+0.0729` | `0.869` / `+0.090` | `0.3496` | `0.3421` | `0.3220` (`+0.0974 [+0.0769,+0.1203]`, **T**) | `0.2847` | `store_4:-0.0400` / `w24:-0.0115` |
| `lgbm_calendar_censored_aware` | `0.7130` | `0.9211` | `+0.0833` | `0.878` / `+0.103` | `0.3521` | `0.3463` | `0.3248` (`+0.0947 [+0.0730,+0.1168]`, **T**) | `0.2849` | `store_4:-0.0460` / `w24:-0.0166` |
| `lgbm_..._ORACLE` *(non-causal)* | `0.6977` | `0.9054` | `+0.0918` | `0.859` / `+0.113` | `0.3444` | `0.3376` | `0.3176` (`+0.1019 [+0.0821,+0.1235]`, **T**) | `0.2812` | `store_4:-0.0275` / `w24:+0.0073` |

**`train-val` paired vs real human `incumbent_ordered` (`n=1,661`, `31` weeks; buffers from inner `pre` split):** `incumbent_ordered` has `MAE=0.3052`, `bias=+0.3052`, `waste=507.0 σ_S`, **`lost=0.0` (censored!)**. At **`CR=0.50`**, every causal arm beats it (`incumbent=0.1526` vs `lgbm_weather_lag1=0.1092`, `+0.0434 [+0.0254,+0.0585]`, **Holm T**, `ws=store_7:+0.0165`, `ww=w11:-0.0410`; `ewma_causal=0.1219`, **Holm T**). At **`CR=0.65`**, `lgbm_weather_lag1=0.1013` and `lgbm_calendar_only=0.1051` edge out `incumbent=0.1068` (CIs cross `0`). At `CR=0.75/0.85`, `incumbent` (`0.0763/0.0458`) appears ahead solely because `lost=0.0` is forced by observed `sales <= ordered`. Without the `-0.493σ` train→test winter drift (`train mean +0.116 -> test -0.377`), `lgbm_weather_lag1` (`MAE=0.2290`) beats `ewma_causal` (`0.2440`) and `ORACLE` (`0.2401`).

**Gap decomposition (`test.csv`, `CR=0.75`, scaled cost/store-day):** `seasonal_dow_mean` `0.4195` → **`ewma_causal`** `0.3140` (`-0.1054`, level-shift tracking; beats `lgbm_weather_lag1` `0.3220` by `0.0080` and even `ORACLE_WEATHER` `0.3176` by `0.0036`!) → within LGBM, realized day-`d` weather adds only `-0.0044` (`0.3220 -> 0.3176`) → `O-Oracle` `0.0000` (`0.3140` residual noise). Censored uplift (only `0.84%` sellouts) slightly hurt (`0.3225 -> 0.3248`).

## 3. Tab 1–3 CSV Wedge Dry-Run (`--export-shadow-csv`)

`bakery_shadow_export.csv` (`5,142` rows, `sku="PASTRY_TOTAL"`, `on_hand=ordered`) -> `csv_ingest.ingest_csv`: schema **`generic`**, `missing_fields=[case_pack, cost, price, promo, shelf_life_days, stockout_flag]`, 3 default-value warnings (`$5.00` price, `60%` cost, `3d` shelf life; **no** store-aggregate warning emitted), **silent clip defect:** `2,465` negative `sales` and `1,605` negative `on_hand` values clipped to `0.0` by `_num` -> `rank_phantom_anomalies` returned **`0` candidates** (because clipped `on_hand=0.0` suppresses positive-stock checks).

## 4. Session Score (`0–4`, `min` Row = Truth — Do NOT Sum) & Notion Lesson

| Row | Score | Basis |
| --- | :---: | --- |
| Data & conservation truth | `3` | Real MIT data, exact affine conservation `R²=1.0`, z-score leak & `0.84%` sellout floor surfaced |
| Locked test replenishment eval | `2` | 27-week temporal eval, Holm T; `test` lacks `ordered`/`unsold`, `CR` parameterized, `store_1` lags |
| Human `incumbent_ordered` comparison | `2` | Paired on `train-val` (`n=1,661`); censored `lost=0.0` confounds `CR>=0.75` |
| CSV wedge / pilot readiness | `1` | `ingest_csv` clips negative z-scores silently; zero SKU/price/shelf-count data |
| **Overall (`min` across rows)** | **`1`** | Blocked from commercial savings claims by z-scored store aggregates & missing `test` orders |

- **Notion 1-line lesson:** Notion was right that a simple baseline + censoring audit catches illusions (`ewma_causal` beat all LGBM arms **and** `ORACLE` on drifting `test.csv`, while `incumbent_ordered`'s `lost=0.0` exposed right-censoring bias), and missed that z-scored store aggregates hide zero origin (`WAPE%`/`waste%`), `train+test` scaling leaks, and silent `csv_ingest` clipping.
- **External cross-check ([`green-ai-hub.de`](https://www.green-ai-hub.de/pilotprojekte/pilotprojekt-brammibals-donuts-foodtracks)):** *Brammibal's Donuts* reported **`17%` baseline waste (`438,508 / 2.58M` donuts)** — independently validating our affine-recovered upper bound **`<= 19.28%`** (`+2.3 pp` margin) without ever seeing raw counts.
- **Market lesson (*Shelf Engine → Crisp*, Mar 27, 2025):** Capital-heavy perishable buybacks were rolled into shared real-data infrastructure rather than standalone black-box ordering.
