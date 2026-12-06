# KiraJe API Contract — v2.2 (fulfillment lifecycle)

Owner: Person A. Source of truth for shapes: [`app/schemas.py`](app/schemas.py) (JSON is camelCase, matching `src/types/finance.ts`). DB: [`app/models.py`](app/models.py).
Rules: additive only vs. the frontend types · all money maths in Python (`total = Σ quantity × unitPrice`) · customer alias only · uploads deleted after extraction.
Unset optional fields are returned explicitly as `null` (routers do not use `response_model_exclude_none`).

## Changelog

**v2.2 — fulfilment lifecycle (Prep vs Restock).** Each sale has TWO independent
statuses: `paymentStatus` (paid/partial/unpaid) and `fulfillmentStatus`
(`"pending"` | `"completed"`). Expenses return `fulfillmentStatus: null`.

- **Prep List (`summary.prep`, un-deprecated):** `bakeQueue` = items summed
  across ALL sales with `fulfillmentStatus "pending"`, regardless of payment
  status; `activeOrdersCount` = count of those orders. Item shape (v1):
  `{skuId, name, quantity, slots[]}`. `shoppingList`/`shoppingAlertsCount` stay
  empty (restock = `inventory.lowStock[]`, unchanged: `stockQty <= reorderAt`).
- **Stock moves only on fulfilment, not save.** Order saves no longer decrement
  stock (v2.1 rule removed). Stock is deducted when an order becomes
  `completed` and restored on revert or delete of a completed order. All moves
  are exact resyncs (`opening + receipts − completed sales`), so repeated
  PATCHes / edits can never double-deduct. A create payload may send
  `fulfillmentStatus: "completed"` (walk-in already fulfilled) — stock is
  deducted at save.
- **Migration (v2.1 DBs):** `init_db()` adds `transactions.fulfillment_status`
  and backfills existing SALES to `"completed"` without touching stock numbers
  (their stock was already deducted at save time). Expenses stay `null`.
- **PATCH gains `fulfillmentStatus`** (sales only; `422` on expenses). No-op
  (no audit row) when unchanged. **The frontend refetches `GET /api/summary`
  after every PATCH/DELETE** — responses do not embed summary data.

**v2.1 — seller edits (PATCH /api/transactions/{tx_id}).** Order items / receipt
lines can be edited after saving. Python recomputes every `lineTotal` / `amount` /
total (client totals ignored); payment status re-derived unless explicitly sent;
stock resynced exactly from opening + receipt history − sold; trust checks re-run
(fixed flags disappear); every edit appended to `transaction_audit` and surfaced
as `Transaction.audit[]`. `stock_items` gains `opening_qty` / `opening_cost`
(DB recreate needed). Order saves also decremented stock at save time (superseded
by v2.2: stock now moves on fulfilment). New PATCH fields: `items`, `customer`, `pickupDate` (orders),
`supplier`, `receiptNo`, `date`, `category`, `printedTotal`, `lines` (receipts).

**v2 — reseller model.** The seller buys FINISHED cookies from a supplier and resells
them; no recipes, ingredients, pantry or bake queue. Two-level model: **StockItem**
(what the seller buys — by SIZE, since the supplier invoice bills "Small RM8 /
Medium RM18 / Large RM27 / Soft cookies RM4 / Dubai chewy RM8") and **Product /
CatalogSku** (what customers order — by flavour, `stockItemId` pointing at the stock
item). Margin per product = `unitPrice − stockItem.estimatedCost`.

- `stock_items` table replaces `recipes` / `recipe_ingredients` / `ingredients` (models removed; live DB needs a one-time `scripts/reset_db.py --recreate --confirm`, see DEPLOY.md).
- `BootstrapResponse` adds `stockItems[]`; `pantryMeta` is **deprecated**: always `{}` for one version.
- `SummaryResponse.prep` is **deprecated**: keeps the v1 shape with empty contents (`{"activeOrdersCount": 0, "bakeQueue": [], "shoppingList": [], "shoppingAlertsCount": 0}`); the new `inventory` block replaces it (`stockItems[]`, `lowStock[]`, `totalStockValue`).
- `InventorySummary.bakeQueue` / `shoppingList` are **deprecated**: always `[]`.
- `ReceiptLineItem` adds `stockItemId` (nullable), `quantity`, `unitPrice`; `ReceiptDraft` adds `receiptNo` (nullable).
- `ExpenseCategory` gains `"Inventory"` — the default for supplier receipts.
- `CatalogSku` / `SkuMargin` add `stockItemId`; `ingredients` is **deprecated** (always `{}`).

- **New read endpoints (owner B):** `GET /api/orders` and `GET /api/receipts` — filtered, paginated ledger reads returning full `Transaction` objects (sales / receipt-backed expenses respectively). No frontend mocks are replaced; they are new sources for the Ledger tab.
- **Receipt hardening (additive):** `ReceiptDraft.suggestedDate` — when the parsed date is >1 year in the past/future it is kept and flagged `"check date: <date> looks unlikely"`, with `suggestedDate` (same day/month, current year) set when that lands within the last 12 months. `ReceiptDraft.computedTotal` — the Python line sum, returned only when it differs from the printed total, so the UI can offer "use RM<sum>?". Fuzzy stock matching: a rawName with no exact name/alias match but difflib ratio >= 0.75 gets the `stockItemId` plus review reason `"matched '<rawName>' to <name>, please confirm"`; below 0.75 stays `null` + `"unknown item: <rawName>"`.

**v1 — initial contract** (WhatsApp/CSV/receipt ingest, server-issued ids, weekly export).

## Frontend changes needed

Differences from the current mocks. Everything not listed here is unchanged.

| # | Change | Why |
|---|---|---|
| 1 | **Ids are server-issued.** `saveOrderDraft` / `saveCsvBatchDraft` / `saveReceiptDraft` no longer build `TX-…` ids or `Transaction`s; they `POST /api/transactions` and use the returned records. Receipt ids (`#R-005`) are server-issued too, so `buildReceiptDraft(nextReceiptNumber, …)` loses that arg. | Decision 4 |
| 2 | **`phone` is removed** from `Transaction`. `WhatsAppModal` must build `https://wa.me/?text=<message>` with no number (user picks the contact). | Decision 7 |
| 3 | **`proofImage` is `null` on saved transactions.** It still appears on `OrderDraft` for the confirmation card. The ledger audit trail can't show the original screenshot after save. | Decision 8 |
| 4 | **`receiptImage` / `ReceiptDraft.imageUrl` is a compressed thumbnail** (data URL), not the original upload. | Decision 8 |
| 5 | **Export is weekly only.** Monthly/annual P&L report and `historicalYtd` are not served: `ExportReportModal` annual mode must be removed or kept on local data. `generateCashBookCsv` → `GET /api/export/csv`; print-to-PDF → `GET /api/export/pdf?period=weekly`. | Decision 2 |
| 6 | **Bootstrap has no `chatMessages`** (chat is client-side; seed it locally). It adds `stockItems` and `summary`. | v2 |
| 7 | **Dashboard / inventory / margins come from `GET /api/summary`**, not `computeDashboardSummary` / `computePrepAndShoppingList` / `computeSkuMargins`. Refetch after every save or PATCH. The **`inventory` block replaces `prep`** (bake queue / shopping list): read `stockItems[]`, `lowStock[]`, `totalStockValue`. | Maths in Python · v2 |
| 8 | **Mark paid / undo / resolve are one `PATCH /api/transactions/{tx_id}`** with a partial body (see below). Undo sends the previous values; server clears `paidAt` if not fully paid. | Decision 6 |
| 9 | **`inputSource` gains `whatsapp_bot` and `manual`** (wire values stay lower-case). Any `switch` on it needs a default. | Decision 1 |
| 10 | **New optional fields** (additive; ignore if unused): `OrderLineItem.lineTotal`; `OrderDraft`/`CsvBatchOrderRow`/`ReceiptDraft` `total`, `needsReview`, `reviewReasons[]`; `OrderDraft.cuePhrase`, `pickupDate`, `mathVerified`; `Transaction.pickupDate`, `reviewReasons[]`, `mathVerified`, `createdAt`, `paidAt`; `SellerProfile.reportPeriodWeekly`; (v2) `ReceiptLineItem.stockItemId`/`quantity`/`unitPrice`, `ReceiptDraft.receiptNo`, `CatalogSku.stockItemId`. `reviewReason` (single string) is kept = first of `reviewReasons`. | Decision 3 · v2 |
| 11 | **`POST /api/ingest/whatsapp` returns 422 `{"detail":"no_items_found"}`** where `parseWhatsAppOrder` returned `null`. | see Q3 |
| 12 | **`pendingDays`, `month`, `date` are derived server-side** from `createdAt` / `occurredOn`. | — |
| 13 | **Unset optional fields arrive as `null`, not absent** (e.g. `pickupSlot`, `proofImage`, `paidAt`). The TS types use `?: string`, so widen them to `string \| null` or treat `null` like `undefined` (`??`, not `=== undefined`). | JSON contract |
| 14 | **Deprecated-but-present for one version (v2), all keeping their v1 shape with empty contents** (current frontend must not crash): `pantryMeta` = `{}` (v1 was a map — empty map is valid v1), `summary.prep` = v1 object with empty lists (`activeOrdersCount: 0, bakeQueue: [], shoppingList: [], shoppingAlertsCount: 0`), `inventory.bakeQueue` = `[]`, `inventory.shoppingList` = `[]`, `CatalogSku.ingredients` = `{}`. Drop them from the UI; they disappear in v3. Products now carry `stockItemId`; margins come from the stock item's `estimatedCost`, not recipes. | v2 |

## Stock rules (Person B implements in `calc.py` / the transactions router)

- **Receipt saved** → for every line WITH a `stockItemId`: `stockQty += quantity` and
  `estimatedCost` becomes the weighted average
  (`(oldQty × oldCost + lineQty × lineUnitPrice) / (oldQty + lineQty)`).
  Lines **without** a `stockItemId` change no stock, and the receipt stays in
  `needsReview` with an "unknown stock item" reason.
- **Order saved (pending)** → no stock change (v2.2). Saved **as `completed`**
  → the product's stock item gets `stockQty -= quantity` at save.
- **Fulfilment flip** (`PATCH fulfillmentStatus`): pending → completed deducts,
  completed → pending restores; exact resync, idempotent (no move on a no-op).
- **Delete** restores the amounts of a **completed** sale only (pending sales
  never took stock).
- **Stock below 0 is allowed** (not clamped) but adds a review reason on the affected
  transaction.
- **Low stock** when `stockQty <= reorderAt` (summary `lowStock[]`).

## Endpoints

| Method | Path | Owner | Replaces (`api.js`) |
|---|---|---|---|
| GET | `/api/orders` | B | — (new: filtered ledger reads) |
| GET | `/api/receipts` | B | — (new: filtered ledger reads) |
| GET | `/api/bootstrap` | B | `getInitialState` |
| GET | `/api/summary` | B | `computeDashboardSummary`, `computePrepAndShoppingList`, `computeSkuMargins` |
| POST | `/api/ingest/whatsapp` | A | `parseWhatsAppOrder` |
| POST | `/api/ingest/receipt` | A | `buildReceiptDraft` |
| POST | `/api/ingest/csv` | B | `parseOrderCsv` |
| POST | `/api/transactions` | B | context `saveOrderDraft` / `saveCsvBatchDraft` / `saveReceiptDraft` |
| PATCH | `/api/transactions/{tx_id}` | B | context `markOrderPaid` / `undoLastMarkPaid` / `resolveReviewFlag` |
| POST | `/api/assistant/query` | A | `askBusinessAssistant` |
| GET | `/api/export/csv` | B | `generateCashBookCsv` |
| GET | `/api/export/pdf?period=weekly` | B | browser print in `ExportReportModal` |
| POST | `/api/whatsapp/bot` | A | — (new) |

### GET /api/orders
Sale transactions, newest first. Query params (all optional): `month` (`YYYY-MM`, e.g. `2026-12`), `payment_status` (`paid|partial|unpaid`), `needs_review` (bool), `limit` (1–500, default 100), `offset` (≥0). Response: `Transaction[]`:
```json
[{
  "id": "TX-2026-1201", "month": "2026-12", "date": "1 Dec 2026", "type": "sale", "counterparty": "Customer B",
  "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "unitPrice": 23.0, "lineTotal": 46.0}],
  "itemSummary": "Chocolate Chip [Medium] × 2", "totalAmount": 46.0, "paidAmount": 0.0, "paymentStatus": "unpaid",
  "fulfillmentStatus": "pending", "pendingDays": 1, "needsReview": false, "inputSource": "whatsapp_text", "inputMethodLabel": "WhatsApp Text Parse"
}]
```
Remaining fields as in `Transaction` (unset optionals are `null`). `pendingDays` is `null` for paid sales.

### GET /api/receipts
Expense transactions backed by supplier receipts, newest first. Query params (all optional): `month` (`YYYY-MM`), `category` (`Inventory|Ingredients|Packaging|Utilities`), `limit` (1–500, default 100), `offset` (≥0). Response: `Transaction[]`:
```json
[{
  "id": "TX-2026-1202", "type": "expense", "counterparty": "Supplier Demo", "expenseCategory": "Inventory",
  "receiptId": "#R-001", "totalAmount": 108.0, "paidAmount": 108.0, "paymentStatus": "paid",
  "lineItems": [{"name": "Medium", "stockItemId": "jar-medium", "quantity": 6.0, "unitPrice": 18.0, "amount": 108.0}]
}]
```
`receiptImage` is the stored compressed thumbnail.

### GET /api/bootstrap
Request: none. Response `BootstrapResponse` (`summary` is the `/api/summary` body, abbreviated here):
```json
{
  "transactions": [{
    "id": "TX-2026-1102", "month": "2026-11", "date": "29 Nov 2026", "type": "sale",
    "counterparty": "Customer B", "pickupSlot": "Friday 12PM–3PM", "isUpcomingPickup": true,
    "paymentMethod": "Pending Transfer",
    "items": [
      {"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "unitPrice": 23.0, "lineTotal": 46.0},
      {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 2, "unitPrice": 6.0, "lineTotal": 12.0}
    ],
    "itemSummary": "Chocolate Chip [Medium] × 2, Double Chocolate Soft Cookie × 2",
    "totalAmount": 58.0, "paidAmount": 0.0, "paymentStatus": "unpaid", "fulfillmentStatus": "pending", "pendingDays": 2,
    "needsReview": false, "reviewReasons": [], "mathVerified": true,
    "inputSource": "whatsapp_screenshot", "inputMethodLabel": "WhatsApp Screenshot",
    "rawProofText": "choc chip - medium: 2, DOUBLE CHOCOLATE SOFT COOKIE - 2, total = RM58, jap i bayar",
    "proofImage": null,
    "trustCheckSummary": "2 × RM23.00 + 2 × RM6.00 = RM58.00 ✓ Verified", "duplicateCheckPassed": true,
    "createdAt": "2026-11-29T10:36:00", "paidAt": null
  }],
  "sellerProfile": {"businessName": "Oven & Crumb Home Bakery", "ownerAlias": "Nurul (Home Baker)", "ssmNumber": "SA0612849-M",
    "location": "Shah Alam, Selangor", "duitNowId": "012-345 6789 (TNG eWallet / DuitNow)", "bankName": "Maybank / Touch ’n Go eWallet",
    "reportPeriodMonthly": "November 2026", "reportPeriodAnnual": "FY 2026 (Jan–Nov 2026)", "reportPeriodWeekly": "24–30 Nov 2026"},
  "cookieCatalog": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "baseName": "Chocolate Chip", "size": "Medium",
    "group": "jar", "unitPrice": 23.0, "estimatedCost": 18.0, "stockItemId": "jar-medium", "ingredients": {}}],
  "stockItems": [
    {"stockItemId": "jar-small", "name": "Jar Small", "aliases": ["Small", "S", "Sm"], "estimatedCost": 8.0, "stockQty": 6.0, "reorderAt": 6.0},
    {"stockItemId": "jar-medium", "name": "Jar Medium", "aliases": ["Medium", "M", "Med"], "estimatedCost": 18.0, "stockQty": 2.0, "reorderAt": 4.0},
    {"stockItemId": "jar-large", "name": "Jar Large", "aliases": ["Large", "Big", "L", "B"], "estimatedCost": 27.0, "stockQty": 5.0, "reorderAt": 3.0},
    {"stockItemId": "soft-cookie", "name": "Soft Cookie", "aliases": ["Soft", "Soft Cookie", "SC"], "estimatedCost": 4.0, "stockQty": 20.0, "reorderAt": 10.0},
    {"stockItemId": "dubai-chewy", "name": "Dubai Chewy", "aliases": ["Dubai", "Dubai Chewy"], "estimatedCost": 8.0, "stockQty": 8.0, "reorderAt": 5.0}
  ],
  "pantryMeta": {},
  "summary": {"dashboard": {}, "prep": {"activeOrdersCount": 0, "bakeQueue": [], "shoppingList": [], "shoppingAlertsCount": 0}, "inventory": {}, "margins": []}
}
```
`pantryMeta` is **deprecated** (v2): always `{}`. `cookieCatalog[].ingredients` likewise.

### GET /api/summary
Request: none. Response `SummaryResponse`:
```json
{
  "dashboard": {"moneyCollected": 18.0, "outstanding": 94.0, "recordedExpenses": 389.0, "cashAfterExpenses": -371.0,
    "unpaidOrders": [], "unpaidCount": 2, "needsReviewCount": 1, "salesCount": 3, "expensesCount": 1, "totalCount": 4,
    "expenseBreakdown": [{"category": "Inventory", "amount": 389.0, "pct": 100}, {"category": "Ingredients", "amount": 0.0, "pct": 0},
                           {"category": "Packaging", "amount": 0.0, "pct": 0}, {"category": "Utilities", "amount": 0.0, "pct": 0}]},
  "prep": {"activeOrdersCount": 2, "bakeQueue": [
      {"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "slots": ["Friday 12PM–3PM"]}
    ], "shoppingList": [], "shoppingAlertsCount": 0},  // v2.2: un-deprecated — pending orders, payment ignored; shoppingList stays []
  "inventory": {
    "stockItems": [
      {"stockItemId": "jar-small", "name": "Jar Small", "stockQty": 6.0, "reorderAt": 6.0, "estimatedCost": 8.0, "lowStock": true},
      {"stockItemId": "jar-medium", "name": "Jar Medium", "stockQty": 2.0, "reorderAt": 4.0, "estimatedCost": 18.0, "lowStock": true},
      {"stockItemId": "jar-large", "name": "Jar Large", "stockQty": 5.0, "reorderAt": 3.0, "estimatedCost": 27.0, "lowStock": false}
    ],
    "lowStock": [{"stockItemId": "jar-small", "…": "subset of stockItems where lowStock"}, {"stockItemId": "jar-medium", "…": ""}],
    "totalStockValue": 344.0,
    "bakeQueue": [], "shoppingList": []
  },
  "margins": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "baseName": "Chocolate Chip", "size": "Medium", "group": "jar",
    "unitPrice": 23.0, "estimatedCost": 18.0, "stockItemId": "jar-medium", "grossProfit": 5.0, "marginPct": 22}]
}
```
`prep` is **un-deprecated** (v2.2): `bakeQueue` / `activeOrdersCount` aggregate all PENDING sales (payment status ignored); `shoppingList` / `shoppingAlertsCount` stay empty. `inventory.bakeQueue` / `inventory.shoppingList` are **deprecated**: always `[]`.
`totalStockValue` = `Σ stockQty × estimatedCost`; `lowStock` = `stockQty <= reorderAt`.
Margins use the stock item's `estimatedCost` (weighted-average buy price), not recipes.

### POST /api/ingest/whatsapp
Request: `multipart/form-data`: `rawText` (string, optional) and/or `proofImage` (file, optional); at least one required. Response `OrderDraft` (status `pending`; nothing is saved):
```json
{
  "customer": "Customer B", "pickupSlot": "Friday 12PM–3PM", "pickupDate": "2026-12-04",
  "paymentStatus": "unpaid", "paidAmount": 0.0, "inputSource": "whatsapp_text",
  "rawProofText": "choc chip - medium: 2, DOUBLE CHOCOLATE SOFT COOKIE - 2, total = RM58, jap i bayar",
  "proofImage": null, "cuePhrase": "jap i bayar", "detectedCue": "Detected \"jap i bayar\" → marked Unpaid automatically",
  "items": [
    {"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "unitPrice": 23.0, "lineTotal": 46.0},
    {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 2, "unitPrice": 6.0, "lineTotal": 12.0}
  ],
  "total": 58.0, "needsReview": false, "reviewReasons": [], "mathVerified": true, "status": "pending"
}
```
Errors: `422 {"detail":"no_items_found"}`; `422 {"detail":"no_input"}`; `415 {"detail":"unsupported_file_type"}`; `502/503` on ILMU failure.
`proofImage` is returned only when an image was uploaded (echoed as a data URL); the upload is then deleted.

### POST /api/ingest/receipt
Request: `multipart/form-data`: `image` (file, required), `fileName` (string, optional). Response `ReceiptDraft`:
```json
{
  "receiptId": "#R-005", "receiptNo": "INV-2026-11-0842", "storeName": "Kedai Kek Supplier Demo", "date": "30 Nov 2026",
  "category": "Inventory",
  "imageUrl": "data:image/jpeg;base64,/9j/4AAQ…",
  "lineItems": [
    {"name": "Small", "stockItemId": "jar-small", "quantity": 10, "unitPrice": 8.0, "amount": 80.0},
    {"name": "Medium", "stockItemId": "jar-medium", "quantity": 6, "unitPrice": 18.0, "amount": 108.0},
    {"name": "Large", "stockItemId": "jar-large", "quantity": 3, "unitPrice": 27.0, "amount": 81.0},
    {"name": "Soft cookies", "stockItemId": "soft-cookie", "quantity": 20, "unitPrice": 4.0, "amount": 80.0},
    {"name": "Dubai chewy", "stockItemId": "dubai-chewy", "quantity": 5, "unitPrice": 8.0, "amount": 40.0}
  ],
  "total": 389.0, "needsReview": false, "reviewReasons": [], "mathVerified": true, "status": "pending"
}
```
`imageUrl` is the compressed thumbnail that will be stored as `receipt_thumbnail`.
The supplier bills by size: `lineItems[].stockItemId` is matched against `stock_items`
by the parser (null while unmatched — those lines never change stock and keep the
receipt in `needsReview`). `quantity`/`unitPrice` are the buy quantity and per-unit
price; `amount` is the printed line price and `total = Σ amount` (Python-recomputed).
Optional hardening fields (null unless a check fired): `suggestedDate` (date >1 year
off → kept + flagged, suggestion = same day/month with the current year when that
lands within 12 months), `computedTotal` (the Python `Σ amount`, present only when it
differs from the printed total — offer "use RM<computedTotal>?"). Matching is exact
on name + aliases first, then difflib (ratio >= 0.75) with a
`"matched '<rawName>' to <name>, please confirm"` reason; below 0.75 the line stays
unmatched with `"unknown item: <rawName>"`.
Errors: `422 {"detail":"no_items_found"}`; `415 {"detail":"unsupported_file_type"}`; `502/503` on ILMU failure.

### POST /api/ingest/csv
Request: `multipart/form-data`: `file` (CSV, required). Columns as `SAMPLE_GOOGLE_FORM_CSV`: Timestamp, Customer Alias, Cookie SKUs & Sizes, Pickup Slot, Payment Method, Proof Link. Response `CsvBatchDraft`:
```json
{
  "fileName": "orders.csv",
  "rows": [{
    "id": "csv-row-1", "customer": "Customer G", "pickupSlot": "Friday 12PM–3PM", "paymentMethod": "TNG eWallet",
    "paymentStatus": "paid", "paidAmount": 47.0,
    "items": [
      {"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 1, "unitPrice": 23.0, "lineTotal": 23.0},
      {"skuId": "dubai-chewy", "name": "Dubai Chewy Cookie", "quantity": 2, "unitPrice": 12.0, "lineTotal": 24.0}
    ],
    "rawProofText": "2026-11-30 08:45 | Customer G | … | TNG eWallet", "proofLink": "https://drive.google.com/proof_g.jpg",
    "included": true, "total": 47.0, "needsReview": false, "reviewReasons": []
  }],
  "status": "pending"
}
```

### POST /api/transactions
Request: JSON, discriminated on `kind`. The server recomputes totals and clamps `paidAmount` (`paid` → total, `unpaid` → 0, `partial` → min(total, paidAmount)), builds `itemSummary` / `trustCheckSummary`, issues ids. Only `included` CSV rows are saved. v2.2: an `OrderDraft` / CSV row may carry `fulfillmentStatus` (default `"pending"`); `"completed"` (walk-in already fulfilled) deducts stock at save.
```json
{"kind": "order", "draft": { "...an OrderDraft, possibly edited by the user..." }}
{"kind": "csv_batch", "rows": [ "...CsvBatchOrderRow..." ]}
{"kind": "receipt", "draft": { "...a ReceiptDraft..." }}
```
Response `SaveTransactionsResponse` (`201`):
```json
{"transactions": [{
  "id": "TX-2026-1108", "month": "2026-11", "date": "30 Nov 2026", "type": "sale", "counterparty": "Customer B",
  "pickupSlot": "Friday 12PM–3PM", "isUpcomingPickup": true, "paymentMethod": "Pending Transfer",
  "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "unitPrice": 23.0, "lineTotal": 46.0}],
  "itemSummary": "Chocolate Chip [Medium] × 2", "totalAmount": 46.0, "paidAmount": 0.0, "paymentStatus": "unpaid", "pendingDays": 0,
  "needsReview": false, "reviewReasons": [], "mathVerified": true, "inputSource": "whatsapp_text", "inputMethodLabel": "WhatsApp Text Parse",
  "rawProofText": "choc chip - medium: 2, jap i bayar", "proofImage": null,
  "trustCheckSummary": "2 × RM23.00 = RM46.00 ✓ Verified", "duplicateCheckPassed": true,
  "createdAt": "2026-11-30T10:40:12", "paidAt": null
}]}
```

### PATCH /api/transactions/{tx_id}
Request: `TransactionPatch`, every field optional: `totalAmount`, `paidAmount`, `paymentStatus`, `needsReview`, `reviewReasons`, plus v2 edit fields: `customer`, `pickupDate`, `items[{skuId, quantity, unitPrice}]` (orders) and `supplier`, `receiptNo`, `date`, `category`, `printedTotal`, `lines[{rawName, stockItemId, quantity, unitPrice}]` (receipts), plus v2.2 `fulfillmentStatus` (`"pending" | "completed"`, sales only — `422 {"detail": "fulfillment_status_not_applicable_to_expenses"}` on expenses). Response: the updated `Transaction`. `404` if unknown id; `422` for unknown `skuId`/`stockItemId`, `quantity <= 0`, or an unparseable receipt `date`.
Server rules: `paid` ⇒ `paidAmount = totalAmount`, set `paidAt` = now, clear `needsReview`; `unpaid` ⇒ `paidAmount = 0`, `paidAt = null`; if only amounts are sent, status is derived and `paidAt` is set only when fully paid. **When `items`/`lines` are sent, `totalAmount` is ignored** (Python recomputes), `paidAmount` is kept and clamped to `[0, total]`, and status is re-derived (`paidAmount >= total` → paid, `0 < paidAmount < total` → partial, else unpaid) unless `paymentStatus` is sent explicitly. Trust checks re-run after an edit — a fixed flag disappears; stock is resynced exactly (see below); every edit is appended to `audit[]` (legacy mark-paid/undo patches record no audit rows).
```json
// mark paid
{"paymentStatus": "paid"}
// v2.2: fulfil order (deducts stock; frontend refetches /api/summary after)
{"fulfillmentStatus": "completed"}
// v2.2: revert to prep (restores stock)
{"fulfillmentStatus": "pending"}
// undo mark-paid (client sends the values it held before)
{"paymentStatus": "unpaid", "paidAmount": 0, "needsReview": false, "reviewReasons": []}
// resolve needs-review
{"totalAmount": 58.0, "paidAmount": 20.0, "needsReview": false}
// order edit: Matcha Soft Cookie 3 → 4 (server recomputes total; client totals ignored)
{"items": [{"skuId": "soft-matcha", "quantity": 4, "unitPrice": 6.0}],
 "customer": "Customer D", "pickupDate": "2026-12-10"}
// receipt edit: fix a 2016 misread date AND a crossed-out line's numbers
{"date": "2026-11-13",
 "lines": [{"rawName": "Medium", "stockItemId": "jar-medium", "quantity": 4, "unitPrice": 18.0},
           {"rawName": "Soft cookies", "stockItemId": "soft-cookie", "quantity": 6, "unitPrice": 4.0}]}
```
**Stock/cost on edit:** stock is recomputed exactly per item as
`opening_qty + Σ(all saved receipt lines' quantity) − Σ(COMPLETED order lines' quantity)`
(v2.2: pending orders consume no stock), and `estimated_cost` = weighted average
over `opening_qty @ opening_cost` + all receipt history. This makes a receipt or
order edit exact even after later receipts/orders landed, and a fulfilment flip
(pending ⇄ completed) or a delete is the same exact recount — never an
apply-twice. `stock_items` gains `opening_qty` / `opening_cost` (set by seed; the
live DB needs a one-time recreate). Order saves no longer decrement stock (v2.1
rule removed in v2.2): stock moves only on fulfilment.
**Audit:** `Transaction.audit[]` (additive) lists `{"changedAt", "summary", "field", "oldValue", "newValue"}` oldest-first, e.g. `"Seller updated order: Matcha Soft Cookie 3 → 4"` / `"Seller updated date: 15 Nov 2015 → 13 Nov 2026"`.
Response example (after "mark paid"):
```json
{"id": "TX-2026-1102", "totalAmount": 58.0, "paidAmount": 58.0, "paymentStatus": "paid", "pendingDays": 0,
 "needsReview": false, "trustCheckSummary": "2 × RM23.00 + 2 × RM6.00 = RM58.00 ✓ Verified | Settled in full ✓",
 "paidAt": "2026-11-30T14:02:00", "…": "remaining Transaction fields unchanged"}
```

### POST /api/assistant/query
Stateless. Request JSON `AssistantQuery`; the server reads the ledger itself; every number is computed in Python and handed to the LLM as facts.
```json
{"question": "Siapa belum bayar?", "language": "bm"}
```
Response `AssistantAnswer`:
```json
{"text": "Ada 1 pelanggan belum settle sepenuhnya (Jumlah RM58.00):\n\n• Customer B: RM58.00 (Chocolate Chip [Medium] × 2, Double Chocolate Soft Cookie × 2)",
 "citations": null, "includeDisclaimer": false}
```
Tax/loan questions return `includeDisclaimer: true` and `citations: [{"label": "TEKUN Nasional", "url": "https://www.tekun.gov.my"}]`.
Additive v2 field: `fallbackReason` (`"ilmu_unavailable"` or `null`) — set when ILMU is down/rejected by the number guard and the text is the Python template answer built from the facts. The endpoint never returns 5xx for ILMU trouble; quota/transport errors are logged (no content) like ingest. Every number in the answer is checked against the facts (number guard); a failing answer is discarded in favour of the template. Period detected from the question: today / this week (default, Mon–Sun) / this month.

### GET /api/export/csv
Query: `weekStart` (ISO date, optional; default = current week). Response: `text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="kiraje-week-2026-11-23.csv"`. Same 12 columns as `generateCashBookCsv`, weekly rows only.
```
"Transaction ID","Date","Type","Customer / Supplier","Items / Description","Category","Total (RM)","Paid (RM)","Balance Due (RM)","Status","Receipt ID","Input Method"
"TX-2026-1102","29 Nov 2026","Sale","Customer B","Chocolate Chip [Medium] × 2, …","Cookie Sales","58.00","0.00","58.00","unpaid","","WhatsApp Screenshot"
```

### GET /api/export/pdf?period=weekly
Query: `period` (only `weekly` accepted, else `422`), `weekStart` (optional). Response: `application/pdf` (cash flow, unpaid balances, receipt index for that week).

### POST /api/whatsapp/bot — not specified yet
Placeholder for the WhatsApp bot webhook (`inputSource: "whatsapp_bot"`). Request/response format intentionally not defined; the provider and payload are undecided.

## Open questions for the frontend owner

1. **Annual P&L / `historicalYtd`:** delete the annual mode from `ExportReportModal`, or keep it on local mock data? `reportPeriodMonthly` / `reportPeriodAnnual` are still returned only to avoid breaking reads.
2. **Receipt id:** `buildReceiptDraft(nextReceiptNumber, …)` today uses a client counter. Confirm it can use the server-issued `receiptId` from the draft.
3. **No-match WhatsApp parse:** the mock returned `null`; the contract returns `422 no_items_found`. Does `ChatTab` handle an error, or do you want `200` with `items: []`?
4. **Assistant language:** the UI has EN/BM, but `askBusinessAssistant` also mirrors Chinese. Send `language: "zh"` when the question contains CJK, or only `en`/`bm`?
5. **`duitNowId`** in `SellerProfile` is a free-text payee label that contains the seller's own number. Customer-phone rule doesn't cover it, but confirm it should stay in the DB.
6. **`pickupSlot` vs `pickupDate`:** the frontend only knows slot labels ("Friday 12PM–3PM"). `pickupDate` is new and nullable; will you display it or keep using `pickupSlot`?
7. **`isUpcomingPickup`:** stored as a flag today. Should the server derive it from `pickupDate >= today` once that exists?
8. **Undo window:** the client holds the previous values for 5 s. If the user reloads, undo is lost. Acceptable?
9. **Dates:** `date`/`month` stay display strings (e.g. `"30 Nov 2026"`); prefer ISO plus formatting on the client?
10. **Week definition:** Monday–Sunday assumed for weekly export. Confirm, and whether the UI needs a week picker (`weekStart`).
11. **Bot webhook:** payload, auth and provider are undefined until the team picks one.
12. **Stock editing (v2):** stock moves automatically on receipt/order save (see stock rules). No endpoint edits `stockQty` / `reorderAt` / aliases manually yet — is a `PATCH /api/stock/{stockItemId}` needed for corrections?
