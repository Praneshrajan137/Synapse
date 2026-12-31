# Replenishment v2 — Verified CSV Export Schemas (Post-Stocky Shopify & Square)

**Access / verification date:** `2026-12-31`  
**Scope:** Native merchant CSV exports accepted by `synapse_replenishment/csv_ingest.py` for the 90-Day Shadow Audit. No non-native columns (`available_at`, `declared_x_max`, or lot/batch expiry timestamps) are ever required.

## 1. Shopify Post-Stocky Status & Native Export Schemas

- **Stocky retirement verification:** Shopify delisted Stocky from the App Store on **2026-02-02** and fully retired Stocky and its APIs on **2026-08-31**, providing read-only historical export access for *at least 90 days* post-shutdown (through late November 2026; closed/read-only-expired as of 2026-12-31). Merchants now manage inventory and exports natively inside **Shopify Admin** and **Shopify POS**.
  - Primary URL: `https://help.shopify.com/en/manual/products/inventory/transitioning-from-stocky` *(verified via web search on `help.shopify.com`, 2026-12-31; direct HTTP HEAD returned 403).*
- **Inventory CSV ("All states" format, recommended):**
  - Primary URL: `https://help.shopify.com/en/manual/products/inventory/getting-started-with-inventory/inventory-csv` *(verified via web search on `help.shopify.com`, 2026-12-31; direct HTTP HEAD returned 403).*
  - Exact headers: `Handle`, `Title`, `Option 1 Name`, `Option 1 Value`, `Option 2 Name`, `Option 2 Value`, `Option 3 Name`, `Option 3 Value`, `SKU`, `HS Code`, `COO (Country of Origin)`, `Location`, `Bin name`, `Incoming`, `Unavailable`, `Committed`, `Available`, `On hand (current)`, `On hand (new)`.
  - Mapped fields: `SKU -> sku`, `Location -> store`, `On hand (current)` (fallback `Available`) `-> on_hand`. Read-only snapshot; no sales/cost/shelf-life columns.
  - Simpler **Available** format (`Handle`, `Title`, `<Location 1>`, `<Location 2>`, ...) is also referenced in the same doc.
- **Orders CSV export:**
  - Primary URL: `https://help.shopify.com/en/manual/orders/export-orders` *(verified via web search on `help.shopify.com`, 2026-12-31; direct HTTP HEAD returned 403).*
  - Exact headers used: `Created at`, `Lineitem sku`, `Lineitem quantity`, `Lineitem price`, `Fulfillment Status`, `Lineitem fulfillment status`, `Location` *(optional)*.
  - Multi-item orders leave order-level fields (such as `Created at` and `Location`) blank on continuation rows; `csv_ingest.py` forward-fills them before daily aggregation.
  - Enriched/joined Shopify CSVs combining Orders + Inventory headers (`On hand (current)`, `Available`, `SKU`) are detected as `shopify_orders_inventory`.

## 2. Square Inventory & Sales Export Schemas

- **Item Library CSV / XLSX export (`Actions > Export Library`):**
  - Primary URL: `https://squareup.com/help/us/en/article/5153-import-items-online` *(verified HTTP 200 directly + web search on `squareup.com/help`, 2026-12-31).*
  - Exact headers: `Token`, `Item Name`, `Variation Name`, `Unit and Precision`, `SKU`, `Description`, `Category`, `GTIN`, `Price`, `Sellable`, `Stockable`, `Option Name 1`, `Option Value 1`, `Default Unit Cost`, `Default Vendor Name`, `Default Vendor Code`, `Current Quantity [Location Name]`, `New Quantity [Location Name]`.
  - Mapped fields: `SKU -> sku`, `Price -> price`, `Default Unit Cost -> cost`, and each `Current Quantity <Location>` column unpivoted to `(store=<Location>, on_hand=<qty>)`. (`Current Quantity` is reference-only on Square re-import.)
- **Item Detail CSV (`Payments & Invoices > Transactions > Export > Item Detail CSV`) & Item Sales Summary (`Reports > Item Sales`):**
  - Primary help hub: `https://squareup.com/help/us/en` *(verified HTTP 200 directly; exact column headers verified via web search on `squareup.com/help`, 2026-12-31).*
  - **Item Detail CSV** exact headers: `Date`, `Time`, `Time Zone`, `Category`, `Item`, `Qty`, `Price Point Name`, `SKU`, `Modifiers Applied`, `Gross Sales`, `Discounts`, `Net Sales`, `Tax`, `Transaction ID`, `Payment ID`, `Device Name`, `Notes`, `Location`, `Employee`.
  - **Item Sales Summary CSV** exact headers: `Item Name`, `Item Variation`, `SKU`, `Category`, `Items Sold`, `Gross Sales`, `Items Refunded`, `Refunds`, `Discounts & Comps`, `Net Sales`, `Tax`, `Unit`.
  - Mapped fields: `Date -> date`, `SKU -> sku`, `Location -> store`, `Qty` / `Items Sold` `-> sales`, `Gross Sales / max(sales, 1) -> price`.

## 3. Generic Fresh-Retail Schema & Sample Exports

- **Generic CSV (`generic`):** `date, sku, store, sales, on_hand` plus optional `price, cost, shelf_life_days, case_pack, stockout_flag, promo`.
- **Degraded-mode honesty:** Missing `cost` defaults to `0.60 * price` (40% assumed margin); missing `price` defaults to `$5.00`; missing `shelf_life_days` defaults to `3` days; missing `case_pack` defaults to `1`; missing `on_hand` defaults to `0`. Every assumption emits a plain-English warning in `IngestResult.warnings`.
- **Synthetic sample files (`data/sample_exports/`):** `generic_fresh_sample.csv`, `shopify_shaped_sample.csv`, and `square_shaped_sample.csv` are **100% synthetic, anonymized retail series** created deterministically for local smoke testing and demos — never merchant data or sealed benchmark truth.

## 4. Standalone Install & Run

```sh
python -m pip install -r api/requirements-shadow.txt
python -m uvicorn api.shadow_audit:app --reload
```

