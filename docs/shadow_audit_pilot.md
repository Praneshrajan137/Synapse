# 90-Day Shadow Audit — Live Store-Owner Pilot Kit

Put `http://127.0.0.1:8000` in front of **1–3 real café, bakery, or grocery owners today** with native POS CSV exports — no batch/expiry timestamps, `available_at`, or ERP integration required.

## 1. One-Minute Local Launch

```sh
python -m pip install -r api/requirements-shadow.txt
python -m uvicorn api.shadow_audit:app --reload
```

Open **`http://127.0.0.1:8000`** (use `.venv\Scripts\python.exe -m ...` on Windows if running from a venv). Three **100% synthetic** samples load automatically for rehearsal: `generic_fresh_sample.csv`, `shopify_shaped_sample.csv`, and `square_shaped_sample.csv`. Edits append locally to `artifacts/shadow_audit/overrides.csv` (override with `SHADOW_AUDIT_LOG_PATH`).

## 2. Exact Native CSV Export Instructions

Source of truth: [`docs/replenishment_v2_csv_schemas.md`](replenishment_v2_csv_schemas.md) (verified `2026-12-31`). Ask for the last 60–90 days of exports — never modify columns manually unless headers differ (use **Optional custom column mapping JSON** in the UI).

- **Shopify (post-Stocky):** Stocky was delisted `2026-02-02` and retired `2026-08-31` (read-only export window closed late Nov 2026). Export natively from **Shopify Admin**:
  - **Inventory CSV ("All states", recommended):** `SKU`, `Location`, `On hand (current)` (fallback `Available`), `Incoming`, `Unavailable`, `Committed`, `On hand (new)`. Snapshot only — no sales, cost, or shelf life.
  - **Orders CSV:** `Created at`, `Lineitem sku`, `Lineitem quantity`, `Lineitem price`, `Fulfillment Status`, `Lineitem fulfillment status`, optional `Location` (continuation rows forward-filled automatically).
  - A joined Orders + Inventory CSV is auto-detected as `shopify_orders_inventory`.
- **Square:**
  - **Item Library CSV / XLSX** (`Actions > Export Library`): `SKU`, `Price`, `Default Unit Cost`, `Current Quantity [Location Name]` (unpivoted to `store`, `on_hand`).
  - **Item Detail CSV** (`Payments & Invoices > Transactions > Export > Item Detail CSV`): `Date`, `SKU`, `Qty`, `Gross Sales`, `Location`.
  - **Item Sales Summary CSV** (`Reports > Item Sales`): `SKU`, `Items Sold`, `Gross Sales`.
- **Generic CSV (`generic`):** Required `date, sku, store, sales, on_hand`; optional `price, cost, shelf_life_days, case_pack, stockout_flag, promo`.

> **Degraded-mode defaults (shown openly as warnings):** Missing `cost` defaults to `0.60 * price`; `price` to `$5.00`; `shelf_life_days` to `3` days; `case_pack` to `1`; `on_hand` to `0`. Square sales-only exports omit `on_hand`, so Tab 3 displays an **`Order card assumes 0 on_hand`** warning — verify shelves before ordering.

## 3. Ten-Minute Live Store-Owner Walkthrough

| Time | Screen / Action | What to Say & Do |
| --- | --- | --- |
| `0:00–1:30` | Top controls | Upload their CSV (`<=10 MB`) and set **Lead Time (d)** (`1–14`). Read the **`Schema:`** badge and yellow warning bullets aloud so defaults stay transparent. |
| `1:30–4:30` | **Tab 1: Phantom-Stock Audit Today** | Point to **Flagged SKUs** and **Est. $ at Risk / Day**. Pick the top 1–3 items with positive **On Hand** and a long **Zero Streak** (low **Survival Prob**). **Walk to the shelf**, count physical units, enter **Counted Correction**, click **Save** (confirm **Overrides Logged** increments). |
| `4:30–7:00` | **Tab 2: 90-Day $ Shadow Diff** | Compare **Current Rule (Static 1.2×)** vs **FIFO Cost-Aware Engine (Auto)** (`margin/(margin+cost)` per SKU): **Waste**, **Lost Sales**, **Net Savings**, and **95% Bootstrap CI** (90d files show `89 (day 1 warms up)`; `<7` days is directional only). Drag **Service vs. Waste Tradeoff (τ)** (`0.05–0.95`) live, then click **Use SKU Margin/Cost**. |
| `7:00–10:00` | **Tab 3: Tomorrow's 1-Click Order Card** | Stress it is **advisory only — no live PO issued**. Check **PHANTOM** and **COUNTED** badges (Tab 1 shelf counts auto-update **Order Qty** live and persist via `GET /api/overrides`), review **Notes / Why It Differs**, adjust any **Order Qty**, click **Save Overrides**, and click **Download PO CSV** (`order_card.csv`). |

## 4. Three Short, Non-Spammy Outreach Templates

**1. Local café / bakery DM (Instagram or WhatsApp)**
> Hey [Name] — I'm building a free, local-only CSV tool for independent cafés/bakeries to catch "phantom stock" (POS says you have units on hand, shelf is actually empty) and compare waste vs. stockouts over the last 90 days. No POS login or integration needed — just your Square/Shopify CSV export on my laptop for 10 min, then you keep the count list and order sheet. Open to trying it on Tuesday or Wednesday morning? Totally fine if not.

**2. LinkedIn retail ops post or DM**
> Looking for 2–3 independent grocery, bakery, or specialty-food operators willing to pressure-test a 10-minute CSV Shadow Audit (runs locally, read-only, native Square or post-Stocky Shopify exports). It flags likely phantom-stock SKUs to walk today, replays your last 90 days against a simple 1.2× rule, and generates an editable advisory PO CSV. Zero pitch or commitment — I just want to find out if the shelf flags match reality. DM me if you'd like to run a file together.

**3. Email to a friend / mentor who runs a shop**
> **Subject:** Quick 10-min favor — testing a grocery/bakery CSV stock check  
> Hey [Name], I'm testing whether a simple CSV audit actually catches wasted/missing stock in a real shop before building anything bigger. If you export your last 90 days from Square or Shopify, we can spend 10 minutes walking 2–3 flagged items on the shelf and looking at tomorrow's suggested order sheet (stays local on my machine, nothing auto-ordered). Would you have 10 minutes this week?

## 5. Day-14 Reality Gate / Kill Rubric

- **Real pull (keep iterating):** `>=1` **real store CSV** uploaded + `>=1` **physical shelf-count audit** logged in `overrides.csv` + owner willing to **re-check in 7 days**.
- **Strong pull (double down):** `2–3` shops complete audits and `>=1` asks to pull the PO CSV weekly.
- **Kill / pivot trigger:** **`0` real store CSVs uploaded within 14 days** -> **stop UI coding immediately** and pivot the vertical or problem statement. Synthetic demos and friend "looks cool" replies do **not** count.
