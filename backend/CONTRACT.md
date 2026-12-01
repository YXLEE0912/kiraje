# KiraJe API Contract

Owner: Person A. Source of truth for shapes: [`app/schemas.py`](app/schemas.py) (JSON is camelCase, matching `src/types/finance.ts`). DB: [`app/models.py`](app/models.py).
Rules: additive only vs. the frontend types · all money maths in Python (`total = Σ quantity × unitPrice`) · customer alias only · uploads deleted after extraction.
Unset optional fields are returned explicitly as `null` (routers do not use `response_model_exclude_none`).

## Frontend changes needed

Differences from the current mocks. Everything not listed here is unchanged.

| # | Change | Why |
|---|---|---|
| 1 | **Ids are server-issued.** `saveOrderDraft` / `saveCsvBatchDraft` / `saveReceiptDraft` no longer build `TX-…` ids or `Transaction`s; they `POST /api/transactions` and use the returned records. Receipt ids (`#R-005`) are server-issued too, so `buildReceiptDraft(nextReceiptNumber, …)` loses that arg. | Decision 4 |
| 2 | **`phone` is removed** from `Transaction`. `WhatsAppModal` must build `https://wa.me/?text=<message>` with no number (user picks the contact). | Decision 7 |
| 3 | **`proofImage` is `null` on saved transactions.** It still appears on `OrderDraft` for the confirmation card. The ledger audit trail can't show the original screenshot after save. | Decision 8 |
| 4 | **`receiptImage` / `ReceiptDraft.imageUrl` is a compressed thumbnail** (data URL), not the original upload. | Decision 8 |
| 5 | **Export is weekly only.** Monthly/annual P&L report and `historicalYtd` are not served: `ExportReportModal` annual mode must be removed or kept on local data. `generateCashBookCsv` → `GET /api/export/csv`; print-to-PDF → `GET /api/export/pdf?period=weekly`. | Decision 2 |
| 6 | **Bootstrap has no `chatMessages`** (chat is client-side; seed it locally). It adds `pantryMeta` and `summary`. `pantryMeta` / `shoppingList` keep the key `inPantry` (no rename on the wire); `required` / `deficit` may now be fractional numbers (units can be `g`, `ml`, `pcs`). | Decision 5 |
| 7 | **Dashboard / prep / margins come from `GET /api/summary`**, not `computeDashboardSummary` / `computePrepAndShoppingList` / `computeSkuMargins`. Refetch after every save or PATCH. | Maths in Python |
| 8 | **Mark paid / undo / resolve are one `PATCH /api/transactions/{tx_id}`** with a partial body (see below). Undo sends the previous values; server clears `paidAt` if not fully paid. | Decision 6 |
| 9 | **`inputSource` gains `whatsapp_bot` and `manual`** (wire values stay lower-case). Any `switch` on it needs a default. | Decision 1 |
| 10 | **New optional fields** (additive; ignore if unused): `OrderLineItem.lineTotal`; `OrderDraft`/`CsvBatchOrderRow`/`ReceiptDraft` `total`, `needsReview`, `reviewReasons[]`; `OrderDraft.cuePhrase`, `pickupDate`, `mathVerified`; `Transaction.pickupDate`, `reviewReasons[]`, `mathVerified`, `createdAt`, `paidAt`; `SellerProfile.reportPeriodWeekly`. `reviewReason` (single string) is kept = first of `reviewReasons`. | Decision 3 |
| 11 | **`POST /api/ingest/whatsapp` returns 422 `{"detail":"no_items_found"}`** where `parseWhatsAppOrder` returned `null`. | see Q3 |
| 12 | **`pendingDays`, `month`, `date` are derived server-side** from `createdAt` / `occurredOn`. | — |
| 13 | **Unset optional fields arrive as `null`, not absent** (e.g. `pickupSlot`, `proofImage`, `paidAt`). The TS types use `?: string`, so widen them to `string \| null` or treat `null` like `undefined` (`??`, not `=== undefined`). | JSON contract |

## Endpoints

| Method | Path | Owner | Replaces (`api.js`) |
|---|---|---|---|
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

### GET /api/bootstrap
Request: none. Response `BootstrapResponse` (`summary` is the `/api/summary` body, abbreviated here):
```json
{
  "transactions": [{
    "id": "TX-2026-1102", "month": "2026-11", "date": "29 Nov 2026", "type": "sale",
    "counterparty": "Customer B", "pickupSlot": "Friday 12PM–3PM", "isUpcomingPickup": true,
    "paymentMethod": "Pending Transfer",
    "items": [
      {"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 2, "unitPrice": 32.0, "lineTotal": 64.0},
      {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 3, "unitPrice": 6.0, "lineTotal": 18.0}
    ],
    "itemSummary": "Chocolate Chip [Big] × 2, Double Chocolate Soft Cookie × 3",
    "totalAmount": 82.0, "paidAmount": 0.0, "paymentStatus": "unpaid", "pendingDays": 2,
    "needsReview": false, "reviewReasons": [], "mathVerified": true,
    "inputSource": "whatsapp_screenshot", "inputMethodLabel": "WhatsApp Screenshot",
    "rawProofText": "choc chip - big: 2, DOUBLE CHOCOLATE SOFT COOKIE - 3, total = RM82, jap i bayar",
    "proofImage": null,
    "trustCheckSummary": "2 × RM32.00 + 3 × RM6.00 = RM82.00 ✓ Verified", "duplicateCheckPassed": true,
    "createdAt": "2026-11-29T10:36:00", "paidAt": null
  }],
  "sellerProfile": {"businessName": "Oven & Crumb Home Bakery", "ownerAlias": "Nurul (Home Baker)", "ssmNumber": "SA0612849-M",
    "location": "Shah Alam, Selangor", "duitNowId": "012-345 6789 (TNG eWallet / DuitNow)", "bankName": "Maybank / Touch ’n Go eWallet",
    "reportPeriodMonthly": "November 2026", "reportPeriodAnnual": "FY 2026 (Jan–Nov 2026)", "reportPeriodWeekly": "24–30 Nov 2026"},
  "cookieCatalog": [{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "baseName": "Chocolate Chip", "size": "Big",
    "group": "jar", "unitPrice": 32.0, "estimatedCost": 11.5,
    "ingredients": {"butter_g": 140, "flour_g": 185, "dark_choc_g": 150, "brown_sugar_g": 110, "big_tub_pcs": 1}}],
  "pantryMeta": {"butter_g": {"label": "Pure Butter / Buttercup", "unit": "g", "inPantry": 600}},
  "summary": {"dashboard": {}, "prep": {}, "margins": []}
}
```

### GET /api/summary
Request: none. Response `SummaryResponse`:
```json
{
  "dashboard": {"moneyCollected": 15.0, "outstanding": 82.0, "recordedExpenses": 35.5, "cashAfterExpenses": -20.5,
    "unpaidOrders": [], "unpaidCount": 1, "needsReviewCount": 0, "salesCount": 2, "expensesCount": 1, "totalCount": 3,
    "expenseBreakdown": [{"category": "Ingredients", "amount": 35.5, "pct": 100}, {"category": "Packaging", "amount": 0.0, "pct": 0}, {"category": "Utilities", "amount": 0.0, "pct": 0}]},
  "prep": {"activeOrdersCount": 2,
    "bakeQueue": [{"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 3, "slots": ["Friday 12PM–3PM"]}],
    "shoppingList": [{"key": "dark_choc_g", "label": "Beryl’s Dark Chocolate Chips", "unit": "g", "required": 300, "inPantry": 500, "deficit": 0, "needsShopping": false}],
    "shoppingAlertsCount": 0},
  "margins": [{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "baseName": "Chocolate Chip", "size": "Big", "group": "jar",
    "unitPrice": 32.0, "estimatedCost": 11.5, "ingredients": {"butter_g": 140}, "grossProfit": 20.5, "marginPct": 64}]
}
```

**Pantry stock & shopping list.** Stock lives in `ingredients.pantry_qty`, in the ingredient's base `unit` (`g`, `ml` or `pcs`), the same unit as `recipe_ingredients.quantity_per_unit`. It is **entered manually by the seller for now**; it is *not* auto-updated by saved receipts or by baking. Per ingredient, in Python (Person B's `calc.py`): `required_qty = Σ (line quantity × quantity_per_unit)` over upcoming-pickup orders, and `deficit = max(0, required_qty - pantry_qty)`; `needsShopping = deficit > 0`. In JSON these appear as `required`, `inPantry` (= `pantry_qty`), `deficit`. The `ShoppingItem` schema recomputes `deficit`/`needsShopping` from the other two fields. Editing pantry stock has no endpoint yet (see open question 12).

### POST /api/ingest/whatsapp
Request: `multipart/form-data`: `rawText` (string, optional) and/or `proofImage` (file, optional); at least one required. Response `OrderDraft` (status `pending`; nothing is saved):
```json
{
  "customer": "Customer B", "pickupSlot": "Friday 12PM–3PM", "pickupDate": "2026-12-04",
  "paymentStatus": "unpaid", "paidAmount": 0.0, "inputSource": "whatsapp_text",
  "rawProofText": "choc chip - big: 2, DOUBLE CHOCOLATE SOFT COOKIE - 3, total = RM82, jap i bayar",
  "proofImage": null, "cuePhrase": "jap i bayar", "detectedCue": "Detected \"jap i bayar\" → marked Unpaid automatically",
  "items": [
    {"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 2, "unitPrice": 32.0, "lineTotal": 64.0},
    {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 3, "unitPrice": 6.0, "lineTotal": 18.0}
  ],
  "total": 82.0, "needsReview": false, "reviewReasons": [], "mathVerified": true, "status": "pending"
}
```
Errors: `422 {"detail":"no_items_found"}`; `422 {"detail":"empty_input"}`.
`proofImage` is returned only when an image was uploaded (echoed as a data URL); the upload is then deleted.

### POST /api/ingest/receipt
Request: `multipart/form-data`: `image` (file, required), `fileName` (string, optional). Response `ReceiptDraft`:
```json
{
  "receiptId": "#R-005", "storeName": "Kedai Bahan Kek Sri Muda", "date": "30 Nov 2026", "category": "Ingredients",
  "imageUrl": "data:image/jpeg;base64,/9j/4AAQ…",
  "lineItems": [{"name": "Tepung Gandum (2kg)", "amount": 8.5}, {"name": "Buttercup (250g)", "amount": 12.0}, {"name": "Dark Chocolate Chips (100g)", "amount": 15.0}],
  "total": 35.5, "needsReview": false, "reviewReasons": [], "mathVerified": true, "status": "pending"
}
```
`imageUrl` is the compressed thumbnail that will be stored as `receipt_thumbnail`.

### POST /api/ingest/csv
Request: `multipart/form-data`: `file` (CSV, required). Columns as `SAMPLE_GOOGLE_FORM_CSV`: Timestamp, Customer Alias, Cookie SKUs & Sizes, Pickup Slot, Payment Method, Proof Link. Response `CsvBatchDraft`:
```json
{
  "fileName": "orders.csv",
  "rows": [{
    "id": "csv-row-1", "customer": "Customer G", "pickupSlot": "Friday 12PM–3PM", "paymentMethod": "TNG eWallet",
    "paymentStatus": "paid", "paidAmount": 44.0,
    "items": [
      {"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 1, "unitPrice": 32.0, "lineTotal": 32.0},
      {"skuId": "dubai-chewy", "name": "Dubai Chewy Cookie", "quantity": 2, "unitPrice": 6.0, "lineTotal": 12.0}
    ],
    "rawProofText": "2026-11-30 08:45 | Customer G | … | TNG eWallet", "proofLink": "https://drive.google.com/proof_g.jpg",
    "included": true, "total": 44.0, "needsReview": false, "reviewReasons": []
  }],
  "status": "pending"
}
```

### POST /api/transactions
Request: JSON, discriminated on `kind`. The server recomputes totals and clamps `paidAmount` (`paid` → total, `unpaid` → 0, `partial` → min(total, paidAmount)), builds `itemSummary` / `trustCheckSummary`, issues ids. Only `included` CSV rows are saved.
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
  "items": [{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 2, "unitPrice": 32.0, "lineTotal": 64.0}],
  "itemSummary": "Chocolate Chip [Big] × 2", "totalAmount": 64.0, "paidAmount": 0.0, "paymentStatus": "unpaid", "pendingDays": 0,
  "needsReview": false, "reviewReasons": [], "mathVerified": true, "inputSource": "whatsapp_text", "inputMethodLabel": "WhatsApp Text Parse",
  "rawProofText": "choc chip - big: 2, jap i bayar", "proofImage": null,
  "trustCheckSummary": "2 × RM32.00 = RM64.00 ✓ Verified", "duplicateCheckPassed": true,
  "createdAt": "2026-11-30T10:40:12", "paidAt": null
}]}
```

### PATCH /api/transactions/{tx_id}
Request: `TransactionPatch`, every field optional: `totalAmount`, `paidAmount`, `paymentStatus`, `needsReview`, `reviewReasons`. Response: the updated `Transaction`. `404` if unknown id.
Server rules: `paid` ⇒ `paidAmount = totalAmount`, set `paidAt` = now, clear `needsReview`; `unpaid` ⇒ `paidAmount = 0`, `paidAt = null`; if only amounts are sent, status is derived and `paidAt` is set only when fully paid.
```json
// mark paid
{"paymentStatus": "paid"}
// undo mark-paid (client sends the values it held before)
{"paymentStatus": "unpaid", "paidAmount": 0, "needsReview": false, "reviewReasons": []}
// resolve needs-review
{"totalAmount": 82.0, "paidAmount": 40.0, "needsReview": false}
```
Response example (after "mark paid"):
```json
{"id": "TX-2026-1102", "totalAmount": 82.0, "paidAmount": 82.0, "paymentStatus": "paid", "pendingDays": 0,
 "needsReview": false, "trustCheckSummary": "2 × RM32.00 + 3 × RM6.00 = RM82.00 ✓ Verified | Settled in full ✓",
 "paidAt": "2026-11-30T14:02:00", "…": "remaining Transaction fields unchanged"}
```

### POST /api/assistant/query
Stateless. Request JSON `AssistantQuery`; the server reads the ledger itself; every number is computed in Python and handed to the LLM as facts.
```json
{"question": "Siapa belum bayar?", "language": "bm"}
```
Response `AssistantAnswer`:
```json
{"text": "Ada 1 pelanggan belum settle sepenuhnya (Jumlah RM82.00):\n\n• Customer B: RM82.00 (Chocolate Chip [Big] × 2, Double Chocolate Soft Cookie × 3)",
 "citations": null, "includeDisclaimer": false}
```
Tax/loan questions return `includeDisclaimer: true` and `citations: [{"label": "TEKUN Nasional", "url": "https://www.tekun.gov.my"}]`.

### GET /api/export/csv
Query: `weekStart` (ISO date, optional; default = current week). Response: `text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="kiraje-week-2026-11-23.csv"`. Same 12 columns as `generateCashBookCsv`, weekly rows only.
```
"Transaction ID","Date","Type","Customer / Supplier","Items / Description","Category","Total (RM)","Paid (RM)","Balance Due (RM)","Status","Receipt ID","Input Method"
"TX-2026-1102","29 Nov 2026","Sale","Customer B","Chocolate Chip [Big] × 2, …","Cookie Sales","82.00","0.00","82.00","unpaid","","WhatsApp Screenshot"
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
12. **Pantry stock entry:** no endpoint edits `pantry_qty` yet (seed only). Do you need a UI and a `PATCH /api/pantry/{key}` for the seller to update stock?
