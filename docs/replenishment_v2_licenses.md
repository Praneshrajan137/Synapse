# Replenishment v2 — Dataset & Foundation Model License Verification

Access date: `2026-12-31`. Checked via primary pages (`search_web` summaries; owner should
re-confirm full click-through terms on DataSource.ai before any commercial use).

## Summary Verdicts

| Asset | Primary URL(s) | License / Terms Summary | Redistribution | Verdict |
| --- | --- | --- | --- | --- |
| **FreshRetailNet-50K** (`Dingdong-Inc/FreshRetailNet-50K`) | [HF dataset](https://huggingface.co/datasets/Dingdong-Inc/FreshRetailNet-50K) | **CC BY 4.0** ([creativecommons.org/licenses/by/4.0/](https://creativecommons.org/licenses/by/4.0/)). Companion author code is separate MIT. Attribution required; already pinned by SHA-256 in `synapse_replenishment/manifest.py`. | Allowed with attribution (we still download at runtime, zero raw rows in git). | **GREEN** |
| **VN2 Inventory Planning Challenge** (DataSource.ai / SupChains, late 2025) | [DataSource.ai description](https://www.datasource.ai/en/home/data-science-competitions-for-startups/vn2-inventory-planning-challenge/description), [notebook](https://www.datasource.ai/en/home/data-science-competitions-for-startups/vn2-inventory-planning-challenge/notebook), [SupChains portal](https://supchains.com/vn2-inventory-competition/) | **No OSI / Creative Commons dataset license published.** DataSource.ai competition terms restrict winner code distribution outside organizers (except academic/research), grant sponsors rights to winning insights, prohibit closed-source/proprietary models during the challenge, and require citation to the DataSource.ai page. Direct CSV download requires DataSource.ai account login. | **NOT permitted.** Do **not** bundle or commit raw CSVs; load only from user-supplied local path or authenticated mirror + SHA-256. | **AMBER** |
| **Chronos-3** (`amazon/chronos-3-tiny` and family, Amazon Science) | [GitHub repo](https://github.com/amazon-science/chronos-forecasting), [HF model](https://huggingface.co/amazon/chronos-3-tiny), [Amazon Science](https://www.amazon.science) | **Apache-2.0** (both repo and Hugging Face weights). Announced 2026-12-04; weights released 2026-12-06. Sizes: `tiny` (~24.7M–25M params, ~49.5 MB safetensors, CPU/edge), `mini` (~46M), `small` (~156M), `base` (~473M), `large` (~1.5B–2B). | Allowed under Apache-2.0 (attribution + NOTICE). | **GREEN** (optional Colab stretch only) |

## Verified VN2 Schema & Cost Parameters

- **Entities:** **599 store-product combinations** (297 products across 67 stores, anonymous retailer).
- **History:** **157 weeks** of historical sales (April 2021 to April 2024), stock availability flags, and product hierarchy.
- **Mechanics:** **2-week lead time**, **6 consecutive weekly order rounds**, lost sales (no backorders).
- **Official CSV names:** `Week 0 - 2024-04-08 - Sales.csv`, `Week 0 - 2024-04-08 - Initial State.csv`, `Week 0 - In Stock.csv` (indexed by `Store`, `Product`, 599 rows).
- **Native costs:** holding `0.2 EUR`/unit/week-end, lost sale `1.0 EUR`/unmet unit (`tau = 1.0 / (1.0 + 0.2) = 0.8333`). Our benchmark additionally sweeps `tau in {0.38, 0.50, 0.65}` to probe cross-regime generalization.
- **Gap / blocker:** No unauthenticated public VN2 download URL or official checksum exists as of `2026-12-31`. Community GitHub repos (`MatiasAlvo/vn2`, `senoni-research/vn2inventory`) ship code only and exclude raw CSVs. CI/Colab therefore require operator-supplied `VN2_DATA_URL` + `VN2_SHA256` or local `VN2_DATA_DIR`, and never misreport synthetic smoke runs as real VN2 results.

## Lean CI Workflow Budget (`.github/workflows/replenishment-scale.yml`)

Replaced the 4-leg matrix (`timeout-minutes: 150` x 4 = `10.0 runner-hr` cap; `40.0 vCPU-hr` worst-case on 4-vCPU public runners) with two lean `workflow_dispatch` jobs:

| Job | Timeout Cap | Runner-Hours | Worst-Case vCPU-Hours (2-vCPU / 4-vCPU) |
| --- | --- | --- | --- |
| `vn2` (no PyTorch) | 10 min | 0.17 | 0.33 / 0.67 |
| `frn-eval` (1 pre-reg shot, `--use-analytic`) | 20 min | 0.33 | 0.67 / 1.33 |
| **Total cap** | **20 min max wall (30 runner-min)** | **0.50 (`<= 2.0`)** | **1.00 / 2.00 (`<= 2.0`)** |

Strictly `<= 2.0` vCPU-hr even in the simultaneous worst case on 4-vCPU public runners (`frn-eval` enables `--use-analytic`, ~11.4x faster per call). If a full 64-store FRN shot exceeds 20 min, run it on free Colab CPU via `notebooks/replenishment_v2_scale.ipynb`. Chronos-3-Tiny is **not** installed in CI or locally; it is strictly behind `ENABLE_CHRONOS3_TINY = False` in `notebooks/replenishment_v2_scale.ipynb`.
