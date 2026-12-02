# STUB — replace. Shared fake sample data for the skeleton endpoints.
# OWNER: Person B — stub (delete once transactions/dashboard/export read the DB).
# All customers are fake aliases; nothing here is real data.
# v2 reseller example: the seller buys finished cookies BY SIZE from a supplier
# (Small RM8, Medium RM18, Large RM27, Soft RM4, Dubai RM8) and resells by flavour.
from datetime import datetime

from app.schemas import (
    BootstrapResponse, CatalogSku, CsvBatchDraft, CsvBatchOrderRow,
    DashboardSummary, ExpenseBreakdownItem, InventorySummary, OrderDraft, OrderLineItem,
    PrepAndShoppingList, ReceiptDraft, ReceiptLineItem, SellerProfile, SkuMargin,
    StockItem, StockSummaryItem, SummaryResponse, Transaction,
)

SLOT = "Friday 12PM–3PM"
_now = datetime(2026, 11, 30, 10, 40)


def line(sku_id: str, name: str, qty: int, price: float) -> OrderLineItem:
    return OrderLineItem(sku_id=sku_id, name=name, quantity=qty, unit_price=price)


# ---------------------------------------------------------------- stock (what the seller buys)

STOCK_ITEMS = [
    StockItem(stock_item_id="jar-small", name="Jar Small", aliases=["Small", "S", "Sm"],
              estimated_cost=8.0, stock_qty=6.0, reorder_at=6.0),
    StockItem(stock_item_id="jar-medium", name="Jar Medium", aliases=["Medium", "M", "Med"],
              estimated_cost=18.0, stock_qty=2.0, reorder_at=4.0),
    StockItem(stock_item_id="jar-large", name="Jar Large", aliases=["Large", "Big", "L", "B"],
              estimated_cost=27.0, stock_qty=5.0, reorder_at=3.0),
    StockItem(stock_item_id="soft-cookie", name="Soft Cookie", aliases=["Soft", "Soft Cookie", "Soft Cookies", "SC"],
              estimated_cost=4.0, stock_qty=20.0, reorder_at=10.0),
    StockItem(stock_item_id="dubai-chewy", name="Dubai Chewy", aliases=["Dubai", "Dubai Chewy", "Dubai Chwey"],
              estimated_cost=8.0, stock_qty=8.0, reorder_at=5.0),
]

# ---------------------------------------------------------------- products (what customers order)

CATALOG = [
    CatalogSku(sku_id="choc-chip-med", name="Chocolate Chip [Medium]", base_name="Chocolate Chip", size="Medium",
               group="jar", unit_price=23.0, estimated_cost=18.0, stock_item_id="jar-medium"),
    CatalogSku(sku_id="choc-chip-big", name="Chocolate Chip [Big]", base_name="Chocolate Chip", size="Big",
               group="jar", unit_price=32.0, estimated_cost=27.0, stock_item_id="jar-large"),
    CatalogSku(sku_id="choc-chip-small", name="Chocolate Chip [Small]", base_name="Chocolate Chip", size="Small",
               group="jar", unit_price=12.0, estimated_cost=8.0, stock_item_id="jar-small"),
    CatalogSku(sku_id="vanilla-chip-small", name="Vanilla Chip [Small]", base_name="Vanilla Chip", size="Small",
               group="jar", unit_price=12.0, estimated_cost=8.0, stock_item_id="jar-small"),
    CatalogSku(sku_id="soft-double-choc", name="Double Chocolate Soft Cookie", base_name="Double Chocolate",
               size="Regular", group="soft", unit_price=6.0, estimated_cost=4.0, stock_item_id="soft-cookie"),
    CatalogSku(sku_id="soft-vanilla", name="Vanilla Soft Cookie", base_name="Vanilla", size="Regular",
               group="soft", unit_price=6.0, estimated_cost=4.0, stock_item_id="soft-cookie"),
    CatalogSku(sku_id="dubai-chewy", name="Dubai Chewy Cookie", base_name="Dubai Chewy", size="Regular",
               group="soft", unit_price=12.0, estimated_cost=8.0, stock_item_id="dubai-chewy"),
]

MED = line("choc-chip-med", "Chocolate Chip [Medium]", 2, 23.0)
BIG = line("choc-chip-big", "Chocolate Chip [Big]", 1, 32.0)
SMALL = line("choc-chip-small", "Chocolate Chip [Small]", 3, 12.0)
VAN_S = line("vanilla-chip-small", "Vanilla Chip [Small]", 1, 12.0)
DBL = line("soft-double-choc", "Double Chocolate Soft Cookie", 2, 6.0)
VAN_SOFT = line("soft-vanilla", "Vanilla Soft Cookie", 1, 6.0)


def sale(id_, who, items, paid, status, source="whatsapp_text", label="WhatsApp Text Parse", **kw) -> Transaction:
    total = round(sum(i.line_total for i in items), 2)
    kw.setdefault("payment_method", "TNG eWallet" if paid else "Pending Transfer")
    return Transaction(
        id=id_, month="2026-11", date="29 Nov 2026", type="sale", counterparty=who,
        pickup_slot=SLOT, is_upcoming_pickup=True,
        items=items, item_summary=", ".join(f"{i.name} × {i.quantity}" for i in items),
        total_amount=total, paid_amount=paid, payment_status=status, needs_review=False,
        input_source=source, input_method_label=label,
        trust_check_summary=" + ".join(f"{i.quantity} × RM{i.unit_price:.2f}" for i in items) + f" = RM{total:.2f} ✓ Verified",
        duplicate_check_passed=True, math_verified=True, created_at=_now, **kw,
    )


TX_PAID = sale("TX-2026-1101", "Customer A", [VAN_S, VAN_SOFT], 18.0, "paid", "csv_import",
               "Google Form CSV Import", paid_at=_now)
TX_UNPAID = sale("TX-2026-1102", "Customer B", [MED, DBL], 0.0, "unpaid", "whatsapp_screenshot",
                 "WhatsApp Screenshot", pending_days=2,
                 raw_proof_text="choc chip - medium: 2, DOUBLE CHOCOLATE SOFT COOKIE - 2, total = RM58, jap i bayar")
TX_REVIEW = sale("TX-2026-1103", "Customer C", [SMALL], 0.0, "unpaid", pending_days=1,
                 raw_proof_text="choc chip small x3, total RM25").model_copy(update={
    "needs_review": True, "math_verified": False,
    "review_reason": "Stated total RM25.00 does not match computed RM36.00",
    "review_reasons": ["Stated total RM25.00 does not match computed RM36.00"]})

# v2: supplier invoice billed BY SIZE (the real reseller example)
RECEIPT_LINES = [
    ReceiptLineItem(name="Small", stock_item_id="jar-small", quantity=10, unit_price=8.0, amount=80.0),
    ReceiptLineItem(name="Medium", stock_item_id="jar-medium", quantity=6, unit_price=18.0, amount=108.0),
    ReceiptLineItem(name="Large", stock_item_id="jar-large", quantity=3, unit_price=27.0, amount=81.0),
    ReceiptLineItem(name="Soft cookies", stock_item_id="soft-cookie", quantity=20, unit_price=4.0, amount=80.0),
    ReceiptLineItem(name="Dubai chewy", stock_item_id="dubai-chewy", quantity=5, unit_price=8.0, amount=40.0),
]
TX_EXPENSE = Transaction(
    id="TX-2026-1104", month="2026-11", date="30 Nov 2026", type="expense", counterparty="Kedai Kek Supplier Demo",
    item_summary="Small × 10, Medium × 6, Large × 3, Soft cookies × 20, Dubai chewy × 5",
    total_amount=389.0, paid_amount=389.0, payment_status="paid", expense_category="Inventory",
    needs_review=False, input_source="receipt_ocr", input_method_label="Receipt OCR (#R-004)",
    receipt_id="#R-004",
    line_items=RECEIPT_LINES,
    trust_check_summary="Receipt Sum Verified: 5 lines = RM389.00 ✓ Verified",
    duplicate_check_passed=True, math_verified=True, created_at=_now, paid_at=_now,
)
TRANSACTIONS = [TX_PAID, TX_UNPAID, TX_REVIEW, TX_EXPENSE]

ORDER_DRAFT = OrderDraft(
    customer="Customer B", pickup_slot=SLOT, payment_status="unpaid", paid_amount=0,
    input_source="whatsapp_text",
    raw_proof_text="choc chip - medium: 2, DOUBLE CHOCOLATE SOFT COOKIE - 2, total = RM58, jap i bayar",
    cue_phrase="jap i bayar", detected_cue='Detected "jap i bayar" → marked Unpaid automatically',
    items=[MED, DBL], math_verified=True,
)
RECEIPT_DRAFT = ReceiptDraft(
    receipt_id="#R-005", store_name="Kedai Kek Supplier Demo", date="30 Nov 2026", category="Inventory",
    image_url="data:image/jpeg;base64,/9j/4AAQSkZJRg==", receipt_no="INV-2026-11-0842",
    line_items=RECEIPT_LINES, math_verified=True,
)
CSV_DRAFT = CsvBatchDraft(file_name="orders.csv", rows=[
    CsvBatchOrderRow(id="csv-row-1", customer="Customer G", pickup_slot=SLOT, payment_method="TNG eWallet",
                     payment_status="paid", paid_amount=35.0, items=[line("choc-chip-med", "Chocolate Chip [Medium]", 1, 23.0),
                                                                    line("soft-vanilla", "Vanilla Soft Cookie", 2, 6.0)],
                     raw_proof_text="2026-11-30 08:45 | Customer G | … | TNG eWallet",
                     proof_link="https://example.com/proof_g.jpg"),
    CsvBatchOrderRow(id="csv-row-2", customer="Customer H", pickup_slot="Friday 3PM–6PM", payment_method="Pending Transfer",
                     payment_status="unpaid", paid_amount=0.0, items=[line("choc-chip-med", "Chocolate Chip [Medium]", 2, 23.0)],
                     raw_proof_text="2026-11-30 09:12 | Customer H | … | Pending Transfer"),
])

SELLER = SellerProfile(
    business_name="Demo Home Bakery", owner_alias="Owner (Home Baker)", ssm_number="DEMO-0000-X",
    location="Shah Alam, Selangor", duit_now_id="DuitNow demo payee", bank_name="Demo Bank / eWallet",
    report_period_monthly="November 2026", report_period_annual="FY 2026 (Jan–Nov 2026)",
    report_period_weekly="24–30 Nov 2026",
)

_stock_out = {s.stock_item_id: s for s in STOCK_ITEMS}
_stock_summary = [StockSummaryItem(stock_item_id=s.stock_item_id, name=s.name, stock_qty=s.stock_qty,
                                   reorder_at=s.reorder_at, estimated_cost=s.estimated_cost)
                  for s in STOCK_ITEMS]
MARGINS = [
    SkuMargin(sku_id=c.sku_id, name=c.name, base_name=c.base_name, size=c.size, group=c.group,
              unit_price=c.unit_price, estimated_cost=_stock_out[c.stock_item_id].estimated_cost,
              stock_item_id=c.stock_item_id,
              gross_profit=round(c.unit_price - _stock_out[c.stock_item_id].estimated_cost, 2),
              margin_pct=round((c.unit_price - _stock_out[c.stock_item_id].estimated_cost) / c.unit_price * 100))
    for c in CATALOG
]
INVENTORY = InventorySummary(
    stock_items=_stock_summary,
    low_stock=[si for si in _stock_summary if si.low_stock],
    total_stock_value=round(sum(s.stock_qty * s.estimated_cost for s in STOCK_ITEMS), 2),
)
SUMMARY = SummaryResponse(
    dashboard=DashboardSummary(
        money_collected=18.0, outstanding=94.0, recorded_expenses=389.0, cash_after_expenses=-371.0,
        unpaid_orders=[TX_UNPAID, TX_REVIEW], unpaid_count=2, needs_review_count=1,
        sales_count=3, expenses_count=1, total_count=4,
        expense_breakdown=[ExpenseBreakdownItem(category="Inventory", amount=389.0, pct=100),
                           ExpenseBreakdownItem(category="Ingredients", amount=0.0, pct=0),
                           ExpenseBreakdownItem(category="Packaging", amount=0.0, pct=0),
                           ExpenseBreakdownItem(category="Utilities", amount=0.0, pct=0)],
    ),
    prep=PrepAndShoppingList(),  # deprecated (v2): v1 shape, empty lists; inventory replaces it
    inventory=INVENTORY,
    margins=MARGINS,
)
BOOTSTRAP = BootstrapResponse(
    transactions=TRANSACTIONS, seller_profile=SELLER, cookie_catalog=CATALOG,
    pantry_meta={}, stock_items=STOCK_ITEMS, summary=SUMMARY,
)
