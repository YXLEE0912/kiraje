"""API contract (Pydantic v2). JSON keys are camelCase and match src/types/finance.ts.

Rules: additive only vs. the frontend types; no phone numbers; all money maths done here in
Python (validators overwrite line totals / totals), never by the LLM.
Routers should return with response_model_exclude_none=True so optional TS fields stay absent.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

PaymentStatus = Literal["paid", "partial", "unpaid"]
ExpenseCategory = Literal["Ingredients", "Packaging", "Utilities"]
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


# PATCH /api/transactions/{id}: partial update. Covers mark paid, undo and resolve review.
#   mark paid -> {"paymentStatus": "paid"}
#   undo      -> previous values, e.g. {"paymentStatus": "unpaid", "paidAmount": 0,
#                "needsReview": true, "reviewReasons": [...]}  (server clears paidAt when not fully paid)
#   resolve   -> {"totalAmount": 82, "paidAmount": 40, "needsReview": false}
class TransactionPatch(Camel):
    total_amount: float | None = Field(default=None, ge=0)
    paid_amount: float | None = Field(default=None, ge=0)
    payment_status: PaymentStatus | None = None
    needs_review: bool | None = None
    review_reasons: list[str] | None = None


# ---------------------------------------------------------------- catalog / seller / summary
class CatalogSku(Camel):
    sku_id: str
    name: str
    base_name: str
    size: str  # Big | Medium | Small | Regular
    group: Literal["jar", "soft"]
    unit_price: float
    estimated_cost: float
    ingredients: dict[str, float]  # ingredient key -> qty per unit


class SkuMargin(CatalogSku):
    gross_profit: float
    margin_pct: int


class PantryItem(Camel):
    label: str
    unit: str  # base unit (g | ml | pcs), same as recipe quantities
    in_pantry: float  # wire name kept for the frontend; DB column is ingredients.pantry_qty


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


class BakeQueueItem(Camel):
    sku_id: str
    name: str
    quantity: int
    slots: list[str]


class ShoppingItem(Camel):
    key: str
    label: str
    unit: str
    required: float  # total needed for active orders, in `unit`
    in_pantry: float  # = ingredients.pantry_qty
    deficit: float | None = None  # recomputed = max(0, required - in_pantry)
    needs_shopping: bool | None = None  # recomputed = deficit > 0

    @model_validator(mode="after")
    def _calc(self):
        self.deficit = round(max(0.0, self.required - self.in_pantry), 3)
        self.needs_shopping = self.deficit > 0
        return self


class PrepAndShoppingList(Camel):
    active_orders_count: int
    bake_queue: list[BakeQueueItem]
    shopping_list: list[ShoppingItem]
    shopping_alerts_count: int


class SummaryResponse(Camel):  # GET /api/summary
    dashboard: DashboardSummary
    prep: PrepAndShoppingList
    margins: list[SkuMargin]


class BootstrapResponse(Camel):  # GET /api/bootstrap (no chatMessages, no historicalYtd)
    transactions: list[Transaction]
    seller_profile: SellerProfile
    cookie_catalog: list[CatalogSku]
    pantry_meta: dict[str, PantryItem]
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


if __name__ == "__main__":  # python -m app.schemas : contract self-check
    d = OrderDraft(
        customer="Customer B", pickupSlot="Friday 12PM–3PM", paymentStatus="unpaid", paidAmount=0,
        inputSource="whatsapp_text", rawProofText="x",
        items=[{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 2, "unitPrice": 32},
               {"skuId": "soft-double-choc", "name": "Double Chocolate Soft Cookie", "quantity": 3, "unitPrice": 6}],
    )
    out = d.model_dump(by_alias=True, mode="json")
    assert out["total"] == 82.0 and out["items"][1]["lineTotal"] == 18.0
    assert {"pickupSlot", "paidAmount", "rawProofText", "cuePhrase", "reviewReasons"} <= out.keys()
    s = ShoppingItem(key="butter_g", label="Butter", unit="g", required=700, inPantry=600)
    assert s.deficit == 100 and s.needs_shopping
    s = ShoppingItem(key="butter_g", label="Butter", unit="g", required=300, inPantry=600)
    assert s.deficit == 0 and not s.needs_shopping  # surplus never goes negative
    print("ok")
