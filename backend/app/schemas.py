"""API contract (Pydantic v2). JSON keys are camelCase and match src/types/finance.ts.

Rules: additive only vs. the frontend types; no phone numbers; all money maths done here in
Python (validators overwrite line totals / totals), never by the LLM.
Unset optional fields are returned explicitly as null (no response_model_exclude_none).
"""
from __future__ import annotations

from datetime import date, datetime
import datetime as _dtm
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

PaymentStatus = Literal["paid", "partial", "unpaid"]
# v2.2: sales-only fulfilment lifecycle (Prep List / stock deduction timing).
FulfillmentStatus = Literal["pending", "completed"]
# v2: "Inventory" added (reseller buys finished cookies); default for supplier receipts.
ExpenseCategory = Literal["Ingredients", "Packaging", "Utilities", "Inventory"]
DraftStatus = Literal["pending", "saved", "cancelled"]
# Wire values = frontend's existing lower-case ones; "whatsapp_bot" and "manual" are NEW (additive).
InputSource = Literal[
    "whatsapp_screenshot", "whatsapp_text", "csv_import", "receipt_ocr", "whatsapp_bot", "manual"
]
DraftSource = Literal["whatsapp_screenshot", "whatsapp_text", "csv_import", "whatsapp_bot", "manual"]


class Camel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


def _r(x: float) -> float:
    return round(float(x), 2)


# ---------------------------------------------------------------- line items
class OrderLineItem(Camel):
    sku_id: str
    name: str
    quantity: int = Field(ge=1)
    unit_price: float = Field(ge=0)
    line_total: float | None = None  # NEW; always recomputed = quantity * unitPrice

    @model_validator(mode="after")
    def _calc(self):
        self.line_total = _r(self.quantity * self.unit_price)
        return self


class ReceiptLineItem(Camel):
    name: str
    amount: float = Field(ge=0)
    # v2 (additive): reseller receipt lines
    stock_item_id: str | None = None  # matched to a StockItem by the parser; null = unmatched
    quantity: float | None = None  # units bought (billed by size, e.g. "Medium RM18" -> 1)
    unit_price: float | None = None  # per-unit buy price; Python recomputes amount = qty * unitPrice


# ---------------------------------------------------------------- drafts (ingest responses)
class OrderDraft(Camel):
    customer: str  # alias only
    pickup_slot: str
    payment_status: PaymentStatus
    paid_amount: float = Field(ge=0)
    input_source: DraftSource
    raw_proof_text: str
    proof_image: str | None = None  # echoed back for the confirmation card only; never stored
    detected_cue: str | None = None  # human message e.g. 'Detected "jap i bayar" → Unpaid'
    items: list[OrderLineItem]
    status: DraftStatus = "pending"
    # NEW (additive)
    cue_phrase: str | None = None  # the literal phrase matched, e.g. "jap i bayar"
    pickup_date: date | None = None  # ISO; null when only a slot name was given
    total: float | None = None  # recomputed = sum(lineTotal)
    needs_review: bool = False
    review_reasons: list[str] = []
    math_verified: bool = False
    # v2.2: default pending (order enters the Prep List); "completed" = walk-in
    # already fulfilled — stock is deducted at save time.
    fulfillment_status: FulfillmentStatus = "pending"

    @model_validator(mode="after")
    def _calc(self):
        self.total = _r(sum(i.line_total or 0 for i in self.items))
        self.paid_amount = _r(min(self.paid_amount, self.total))
        return self


class CsvBatchOrderRow(Camel):
    id: str
    customer: str
    pickup_slot: str
    payment_method: str
    payment_status: PaymentStatus
    paid_amount: float = Field(ge=0)
    items: list[OrderLineItem]
    raw_proof_text: str
    proof_link: str | None = None
    included: bool = True
    # NEW
    pickup_date: date | None = None
    total: float | None = None
    needs_review: bool = False
    review_reasons: list[str] = []
    fulfillment_status: FulfillmentStatus = "pending"  # v2.2 (same meaning as OrderDraft's)

    @model_validator(mode="after")
    def _calc(self):
        self.total = _r(sum(i.line_total or 0 for i in self.items))
        self.paid_amount = _r(min(self.paid_amount, self.total))
        return self


class CsvBatchDraft(Camel):
    file_name: str
    rows: list[CsvBatchOrderRow]
    status: DraftStatus = "pending"


class ReceiptDraft(Camel):
    receipt_id: str  # server-issued, e.g. "#R-005"
    store_name: str
    date: str  # display string, as today ("30 Nov 2026")
    category: ExpenseCategory
    image_url: str | None = None  # compressed thumbnail data URL
    line_items: list[ReceiptLineItem]
    status: DraftStatus = "pending"
    # NEW
    total: float | None = None  # recomputed = sum(amount)
    needs_review: bool = False
    review_reasons: list[str] = []
    math_verified: bool = False
    # v2 (additive)
    receipt_no: str | None = None  # supplier invoice number as printed, null if absent
    suggested_date: str | None = None  # date sanity: current-year date when the printed one is >1 year off
    computed_total: float | None = None  # Python line sum, set only when it differs from the printed total

    @model_validator(mode="after")
    def _calc(self):
        self.total = _r(sum(i.amount for i in self.line_items))
        return self


# ---------------------------------------------------------------- ledger
class Transaction(Camel):
    id: str  # server-issued
    month: str  # "2026-11" (derived from occurred_on)
    date: str  # display string (derived)
    type: Literal["sale", "expense"]
    counterparty: str  # customer alias / supplier name
    # phone: REMOVED (privacy)
    pickup_slot: str | None = None
    is_upcoming_pickup: bool | None = None
    payment_method: str | None = None
    items: list[OrderLineItem] | None = None
    item_summary: str
    total_amount: float
    paid_amount: float
    payment_status: PaymentStatus
    # v2.2: sales only — pending (in Prep List, stock not yet deducted) or
    # completed (stock deducted). Always null for expenses.
    fulfillment_status: FulfillmentStatus | None = None
    expense_category: ExpenseCategory | None = None
    pending_days: int | None = None
    needs_review: bool
    review_reason: str | None = None  # kept: first of reviewReasons
    input_source: InputSource
    input_method_label: str
    raw_proof_text: str | None = None
    proof_image: str | None = None  # always null for saved records (uploads are deleted)
    receipt_id: str | None = None
    receipt_image: str | None = None  # = receipt_thumbnail column
    line_items: list[ReceiptLineItem] | None = None
    trust_check_summary: str
    duplicate_check_passed: bool
    # NEW
    pickup_date: date | None = None
    review_reasons: list[str] = []
    math_verified: bool = False
    created_at: datetime | None = None
    paid_at: datetime | None = None
    # v2 (additive): seller-edit audit trail, oldest first
    audit: list[AuditEntry] = []


# POST /api/transactions: save a confirmed draft. Server recomputes totals and paid amount.
class SaveOrder(Camel):
    kind: Literal["order"]
    draft: OrderDraft


class SaveCsvBatch(Camel):
    kind: Literal["csv_batch"]
    rows: list[CsvBatchOrderRow]  # only included rows are saved


class SaveReceipt(Camel):
    kind: Literal["receipt"]
    draft: ReceiptDraft


SaveTransactionRequest = Annotated[SaveOrder | SaveCsvBatch | SaveReceipt, Field(discriminator="kind")]


class SaveTransactionsResponse(Camel):
    transactions: list[Transaction]


# PATCH /api/transactions/{tx_id}: partial update. Covers mark paid, undo, resolve review
# AND seller edits (items / lines / header fields). Server recomputes every total.
#   mark paid -> {"paymentStatus": "paid"}
#   undo      -> previous values, e.g. {"paymentStatus": "unpaid", "paidAmount": 0,
#                "needsReview": true, "reviewReasons": [...]}  (server clears paidAt when not fully paid)
#   resolve   -> {"totalAmount": 82, "paidAmount": 40, "needsReview": false}
#   edit order   -> {"items": [{"skuId": ..., "quantity": ..., "unitPrice": ...}], ...}
#   edit receipt -> {"lines": [{"rawName": ..., "stockItemId": ..., "quantity": ..., "unitPrice": ...}], ...}
class TransactionPatchItem(Camel):
    """Order line edit. lineTotal is ignored — the server recomputes it."""
    sku_id: str
    quantity: int = Field(ge=1)
    unit_price: float = Field(ge=0)


class TransactionPatchLine(Camel):
    """Receipt line edit. amount is ignored — the server recomputes qty × unitPrice."""
    raw_name: str
    stock_item_id: str | None = None
    quantity: float | None = Field(default=None, gt=0)
    unit_price: float | None = Field(default=None, ge=0)


class TransactionPatch(Camel):
    # resolve-review / simple amount fixes (existing behaviour, unchanged)
    total_amount: float | None = Field(default=None, ge=0)  # IGNORED when items/lines sent
    paid_amount: float | None = Field(default=None, ge=0)
    payment_status: PaymentStatus | None = None
    # v2.2: sales only — pending -> completed deducts stock; completed -> pending
    # restores it. 422 on expenses. No-op when unchanged (no double deduction).
    fulfillment_status: FulfillmentStatus | None = None
    needs_review: bool | None = None
    review_reasons: list[str] | None = None
    # v2 seller edits (additive; type-checked per row type in the router)
    customer: str | None = None                      # order: customer alias
    pickup_date: _dtm.date | None = None             # order (module alias: `date` field below shadows the type)
    items: list[TransactionPatchItem] | None = None  # order: full replacement list
    supplier: str | None = None                      # receipt
    receipt_no: str | None = None                    # receipt
    date: str | None = None                          # receipt: display or ISO date
    category: ExpenseCategory | None = None          # receipt
    printed_total: float | None = Field(default=None, ge=0)  # receipt: for mismatch recheck
    lines: list[TransactionPatchLine] | None = None  # receipt: full replacement list


class AuditEntry(Camel):
    changed_at: datetime
    summary: str
    field: str
    old_value: str | None = None
    new_value: str | None = None


# ---------------------------------------------------------------- catalog / stock / summary
class StockItem(Camel):
    """v2: what the seller BUYS (reseller model). The supplier bills by size, not flavour."""
    stock_item_id: str  # "jar-medium"
    name: str  # "Jar Medium"
    aliases: list[str] = []  # supplier-invoice aliases, e.g. ["Medium", "M", "Med"]
    estimated_cost: float  # weighted-average buy price (RM)
    stock_qty: float = 0.0  # current units on hand; may go below 0 (flagged, not clamped)
    reorder_at: float = 0.0  # low-stock threshold: lowStock when stockQty <= reorderAt


class CatalogSku(Camel):
    sku_id: str
    name: str
    base_name: str
    size: str  # Big | Medium | Small | Regular
    group: Literal["jar", "soft"]
    unit_price: float
    estimated_cost: float
    ingredients: dict[str, float] = {}  # v2: DEPRECATED, always empty (recipes removed)
    stock_item_id: str | None = None  # v2: the stock item this product is resold from


class SkuMargin(Camel):
    sku_id: str
    name: str
    base_name: str
    size: str
    group: Literal["jar", "soft"]
    unit_price: float
    estimated_cost: float  # v2: = the stock item's estimatedCost (buy price)
    gross_profit: float  # unitPrice - estimatedCost
    margin_pct: int
    stock_item_id: str | None = None  # v2


class StockSummaryItem(Camel):
    stock_item_id: str
    name: str
    stock_qty: float
    reorder_at: float
    estimated_cost: float
    low_stock: bool = None  # recomputed = stockQty <= reorderAt

    @model_validator(mode="after")
    def _calc(self):
        self.low_stock = self.stock_qty <= self.reorder_at
        return self


class InventorySummary(Camel):
    """v2: replaces prep (bake queue / shopping list) — the seller resells bought stock."""
    stock_items: list[StockSummaryItem]
    low_stock: list[StockSummaryItem]  # subset of stock_items with lowStock = true
    total_stock_value: float  # sum(stockQty * estimatedCost)
    # deprecated, always empty for one version (old frontend fields)
    bake_queue: list = []
    shopping_list: list = []


class SellerProfile(Camel):
    business_name: str
    owner_alias: str
    ssm_number: str
    location: str
    duit_now_id: str
    bank_name: str
    report_period_monthly: str
    report_period_annual: str
    report_period_weekly: str | None = None  # NEW


class ExpenseBreakdownItem(Camel):
    category: ExpenseCategory
    amount: float
    pct: int


class DashboardSummary(Camel):
    money_collected: float
    outstanding: float
    recorded_expenses: float
    cash_after_expenses: float
    unpaid_orders: list[Transaction]
    unpaid_count: int
    needs_review_count: int
    sales_count: int
    expenses_count: int
    total_count: int
    expense_breakdown: list[ExpenseBreakdownItem]


class PrepAndShoppingList(Camel):
    """v2.2: UN-deprecated. Prep List = items summed across ALL sales orders with
    fulfillmentStatus "pending" (paid or unpaid — payment is independent).
    bakeQueue items: {skuId, name, quantity, slots[]} (v1 shape).
    shoppingList / shoppingAlertsCount stay empty (restock lives in inventory.lowStock)."""
    active_orders_count: int = 0
    bake_queue: list = []
    shopping_list: list = []  # deprecated: always []
    shopping_alerts_count: int = 0


class SummaryResponse(Camel):  # GET /api/summary
    dashboard: DashboardSummary
    prep: PrepAndShoppingList = PrepAndShoppingList()  # v2.2: populated (was empty in v2/v2.1)
    inventory: InventorySummary
    margins: list[SkuMargin]


class BootstrapResponse(Camel):  # GET /api/bootstrap (no chatMessages, no historicalYtd)
    transactions: list[Transaction]
    seller_profile: SellerProfile
    cookie_catalog: list[CatalogSku]
    pantry_meta: dict = {}  # v2: DEPRECATED, always {} (pantry removed)
    stock_items: list[StockItem] = []  # v2
    summary: SummaryResponse


# ---------------------------------------------------------------- assistant
class AssistantQuery(Camel):
    question: str = Field(min_length=1)
    language: Literal["en", "bm", "zh"] = "en"


class Citation(Camel):
    label: str
    url: str


class AssistantAnswer(Camel):
    text: str
    citations: list[Citation] | None = None
    include_disclaimer: bool = False
    # NEW (additive, assistant): set when ILMU was skipped/failed and the text is
    # the Python template answer ("ilmu_unavailable"); null for a normal answer.
    fallback_reason: str | None = None


if __name__ == "__main__":  # python -m app.schemas : contract self-check
    d = OrderDraft(
        customer="Customer B", pickupSlot="Friday 12PM–3PM", paymentStatus="unpaid", paidAmount=0,
        inputSource="whatsapp_text", rawProofText="x",
        items=[{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]", "quantity": 2, "unitPrice": 23},
               {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 3, "unitPrice": 4}],
    )
    out = d.model_dump(by_alias=True, mode="json")
    assert out["total"] == 58.0 and out["items"][1]["lineTotal"] == 12.0
    assert {"pickupSlot", "paidAmount", "rawProofText", "cuePhrase", "reviewReasons"} <= out.keys()
    si = StockSummaryItem(stockItemId="jar-medium", name="Jar Medium", stockQty=10, reorderAt=10,
                          estimatedCost=18.0)
    assert si.low_stock  # stockQty <= reorderAt
    inv = InventorySummary(stock_items=[si], low_stock=[si], total_stock_value=180.0)
    assert inv.bake_queue == [] and inv.shopping_list == []  # deprecated: empty
    # deprecated prep keeps the v1 SHAPE with empty contents (frontend must not crash)
    out_prep = PrepAndShoppingList().model_dump(by_alias=True)
    assert out_prep == {"activeOrdersCount": 0, "bakeQueue": [], "shoppingList": [], "shoppingAlertsCount": 0}
    print("ok")
