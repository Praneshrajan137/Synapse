# 1-Page Pilot Wedge Kit — Local CSV Shadow Audit

**What We Stop Building Now:** Zero further synthetic simulator tweaks, new policy math, or UI chrome until at least 1 real shop exports a POS CSV and walks the shelf.

## 1. Evidence & Truth Table (No Fake ROI)

| Source / Study | Label | Exact Finding | Implication for Pilot |
| --- | --- | --- | --- |
| `FRN-50K` `train.parquet` (`CI 52954023877`, 64 stores, 16d) | `REAL` replay | `B1` `1,105.56` raw / `1,272.63` drain vs `O-Oracle` `293.45` / `447.22` (`Δ +$812.10/d` raw: **`89.1%` lost `+$723.90/d`**, `10.9%` waste `+$88.39/d`, holding `-$0.18/d`); `B1` orders **`-30,849`** fewer units at `CR=0.38`. Worst store drain: `B1 #151 (62.90)` vs `A #91 (58.59)` | Gap is dominated by uncertain demand & conservative `CR=0.38` under-ordering, not bad LP math. |
| `FRN-50K` NB Bayes Bound (`frn_gap_anatomy.py`, `φ=0.0694`) | Analytical bound | Single-cycle 1d NB: **`$1,604–$2,178/d`** (`k_eff=10..1000`, `145–197%` of `B1` raw) and **`$2,091–$4,409/d`** (`μ=2..20`), vs Poisson `k_eff=200` `$688/d`. Multi-day FIFO carryover keeps `B1` lower than 1d expiry. | `O-Oracle` cheats with exact future hourly demand; Bayes-optimal still pays irreducible noise cost. |
| `FRN-50K` `H1` promo ablation (`CI 52996039741`, 0 `torch`) | `REAL` replay | Known promo flags gave `B1 +0.48%` (`+0.09 [-0.18, +0.37]`, Holm **False**); `eval.parquet` (`SHA 7ea57b78...131af`) **preserved / unrun**. | Do not sell "AI promo uplift" before real data earns it. |
| *Brammibal's Donuts* ([`green-ai-hub.de`](https://www.green-ai-hub.de/pilotprojekte/pilotprojekt-brammibals-donuts-foodtracks)) | External primary | **`17%` baseline waste (`438,508 / 2.58M` donuts)** — validates MIT affine upper bound **`<= 19.28%`**. On drifting `test.csv`, simple `ewma_causal` (`0.3140`) beat LGBM (`0.3220`) & `ORACLE` (`0.3176`); weather added **`0.0044`**. | Simple causal tracking + waste checks beat heavy ML under drift. |
| DeHoratius & Raman (2008) / Kang & Gershwin (2005) | Peer-reviewed | **`65%`** of store-SKU inventory records inaccurate (`~35%` abs error magnitude); global retail record accuracy **`~51%`**. | Phantom stock is real and beats tiny ordering-math tweaks. |
| `FreshRetailNet-50K` (`arXiv:2505.16319`) | Peer-reviewed | Stockout censoring causes **`7.37%`** systematic demand underestimation bias. | Recovering/flagging stockouts beats naive averages. |
| *Shelf Engine → Crisp* (Mar 27, 2025) | Market lesson | Capital-heavy buybacks rolled into shared real-data infrastructure. | Ship lightweight, local, read-only CSV audits first. |

## 2. Three Copy-Paste Outreach Messages

**1. Post-Stocky Shopify merchant** *(Stocky delisted 2026-02-02, retired 2026-08-31)*
> Hi [Name] — since Stocky shut down on Aug 31, I built a free, local-only CSV audit for Shopify merchants missing reorder + phantom-stock checks. Export your native Shopify Inventory/Orders CSV, we run it on your laptop (no app install, no API token, nothing uploaded), walk 2–3 flagged SKUs on the shelf, and export an editable tomorrow PO sheet. Open to a 10-min test this week?

**2. Bengaluru organic grocer** *(e.g. [The Organic World](https://theorganicworld.com), [Organic Mandya](https://organicmandya.com), [Sarvaani](https://sarvaani.in))*
> Hi [Name] — I'm testing a free, read-only CSV stock check with Bengaluru organic grocers (Indiranagar / Koramangala). From your last 60–90 days of POS CSV exports, it flags likely "phantom stock" SKUs (system shows units, shelf is empty) and replays fresh-produce waste vs stockouts locally — zero ERP switch, zero data leaves the laptop. Could we try it on 3 produce/dairy SKUs for 10 min?

**3. Bengaluru artisan bakery-café** *(e.g. [Suchali's Artisan Bakehouse](https://suchalisartisanbakehouse.com))*
> Hi [Name] — I'm validating a lightweight local CSV audit for Bengaluru artisan bakeries: upload 60–90 days of POS exports, see which short-shelf-life items look over-ordered vs silently stocked out, and adjust tomorrow's bake/order sheet in 60 seconds. Free, no POS integration, runs offline on your machine. Would you have 10 min on a quiet morning to tell me if the flags match your counter?

## 3. Pre-Registered 3-Metric Pilot Go/No-Go (Locked Before First Real CSV)

| # | Metric (measured on real shop CSV + physical walk) | Go threshold | No-Go / Stop |
| :---: | --- | --- | --- |
| 1 | Real shop CSVs audited with physical shelf counts logged in `overrides.csv` | `>= 2` shops (min `1` to keep iterating) | `0` shops by stop date |
| 2 | Phantom precision on top-5 flagged SKUs walked physically | `>= 40%` (`>= 2/5` off by `>= 20%` or empty) | `< 20%` across first 2 shops |
| 3 | Repeat pull: owner exports the advisory PO CSV and agrees to 7-day re-check | `>= 1` owner uses or requests weekly rerun | `0` repeat requests |

**Stop date:** **`2027-01-21`** — if Metric 1 = `0` by this date, halt coding immediately and pivot the vertical or problem.

## 4. 60-Second Tab 1–4 Walkthrough

1. **`0:00–0:15` Top bar + Tab 1 (Phantom Audit):** Upload native Shopify/Square/Generic CSV; read schema + yellow warnings aloud (negative returns/z-score flags, defaults). Pick top 1–2 flagged SKUs to physically count and click **Save**.
2. **`0:15–0:35` Tab 2 (90-Day Shadow Diff):** Compare `1.2×` rule vs auto SKU-margin FIFO (`margin/(margin+cost)`) — check waste, lost sales, and 95% bootstrap CI (`<7d` is directional only).
3. **`0:35–0:50` Tab 3 (Order Card):** Confirm Tab 1 shelf count updated `Order Qty` live, tweak any row, click **Download PO CSV** (advisory only — no live PO sent).
4. **`0:50–1:00` Tab 4 (Dark-Store Sandbox, optional):** Only if they have no CSV yet — clearly labeled **CARDBOARD SIMULATION**; show `"Where this fails"` strip and 10-min Proof Pack JSON.

**Exit / undo guarantee:** Read-only local tool — delete the CSV + `artifacts/shadow_audit/overrides.csv` (or close the browser tab) to wipe 100% of state in one second; zero POS writes, zero cloud uploads, zero auto-orders.
