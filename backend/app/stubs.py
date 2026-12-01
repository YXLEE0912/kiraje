# STUB — replace. Shared fake sample data for the skeleton endpoints.
# OWNER: Person B — stub (delete once transactions/dashboard/export read the DB).
# All customers are fake aliases; nothing here is real data.
from datetime import datetime

from app.schemas import (
    BakeQueueItem, BootstrapResponse, CatalogSku, CsvBatchDraft, CsvBatchOrderRow,
    DashboardSummary, ExpenseBreakdownItem, OrderDraft, OrderLineItem, PantryItem,
    PrepAndShoppingList, ReceiptDraft, ReceiptLineItem, SellerProfile, ShoppingItem,
    SkuMargin, SummaryResponse, Transaction,
)

SLOT = "Friday 12PM–3PM"
_now = datetime(2026, 11, 30, 10, 40)


def line(sku_id: str, name: str, qty: int, price: float) -> OrderLineItem:
    return OrderLineItem(sku_id=sku_id, name=name, quantity=qty, unit_price=price)


BIG = line("choc-chip-big", "Chocolate Chip [Big]", 2, 32.0)
DBL = line("soft-double-choc", "Double Chocolate Soft Cookie", 3, 6.0)
SMALL = line("choc-chip-small", "Chocolate Chip [Small]", 3, 10.0)
VAN_S = line("vanilla-chip-small", "Vanilla Chip [Small]", 1, 10.0)
VAN_SOFT = line("soft-vanilla", "Vanilla Soft Cookie", 1, 5.0)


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


TX_PAID = sale("TX-2026-1101", "Customer A", [VAN_S, VAN_SOFT], 15.0, "paid", "csv_import",
               "Google Form CSV Import", paid_at=_now)
TX_UNPAID = sale("TX-2026-1102", "Customer B", [BIG, DBL], 0.0, "unpaid", "whatsapp_screenshot",
                 "WhatsApp Screenshot", pending_days=2,
                 raw_proof_text="choc chip - big: 2, DOUBLE CHOCOLATE SOFT COOKIE - 3, total = RM82, jap i bayar")
TX_REVIEW = sale("TX-2026-1103", "Customer C", [SMALL], 0.0, "unpaid", pending_days=1,
                 raw_proof_text="choc chip small x3, total RM25").model_copy(update={
    "needs_review": True, "math_verified": False,
    "review_reason": "Stated total RM25.00 does not match computed RM30.00",
    "review_reasons": ["Stated total RM25.00 does not match computed RM30.00"]})
TX_EXPENSE = Transaction(
    id="TX-2026-1104", month="2026-11", date="30 Nov 2026", type="expense", counterparty="Kedai Bahan Kek Demo",
    item_summary="Tepung Gandum (2kg), Buttercup (250g), Dark Chocolate Chips (100g)",
    total_amount=35.5, paid_amount=35.5, payment_status="paid", expense_category="Ingredients",
    needs_review=False, input_source="receipt_ocr", input_method_label="Receipt OCR (#R-004)",
    receipt_id="#R-004",
    line_items=[ReceiptLineItem(name="Tepung Gandum (2kg)", amount=8.5),
                ReceiptLineItem(name="Buttercup (250g)", amount=12.0),
                ReceiptLineItem(name="Dark Chocolate Chips (100g)", amount=15.0)],
    trust_check_summary="Receipt Sum Verified: 3 items = RM35.50 ✓ Verified",
    duplicate_check_passed=True, math_verified=True, created_at=_now, paid_at=_now,
)
TRANSACTIONS = [TX_PAID, TX_UNPAID, TX_REVIEW, TX_EXPENSE]

ORDER_DRAFT = OrderDraft(
    customer="Customer B", pickup_slot=SLOT, payment_status="unpaid", paid_amount=0,
    input_source="whatsapp_text",
    raw_proof_text="choc chip - big: 2, DOUBLE CHOCOLATE SOFT COOKIE - 3, total = RM82, jap i bayar",
    cue_phrase="jap i bayar", detected_cue='Detected "jap i bayar" → marked Unpaid automatically',
    items=[BIG, DBL], math_verified=True,
)
RECEIPT_DRAFT = ReceiptDraft(
    receipt_id="#R-005", store_name="Kedai Bahan Kek Demo", date="30 Nov 2026", category="Ingredients",
    image_url="data:image/jpeg;base64,/9j/4AAQSkZJRg==",
    line_items=TX_EXPENSE.line_items, math_verified=True,
)
CSV_DRAFT = CsvBatchDraft(file_name="orders.csv", rows=[
    CsvBatchOrderRow(id="csv-row-1", customer="Customer G", pickup_slot=SLOT, payment_method="TNG eWallet",
                     payment_status="paid", paid_amount=42.0, items=[line("choc-chip-big", "Chocolate Chip [Big]", 1, 32.0),
                                                                    line("soft-vanilla", "Vanilla Soft Cookie", 2, 5.0)],
                     raw_proof_text="2026-11-30 08:45 | Customer G | … | TNG eWallet",
                     proof_link="https://example.com/proof_g.jpg"),
    CsvBatchOrderRow(id="csv-row-2", customer="Customer H", pickup_slot="Friday 3PM–6PM", payment_method="Pending Transfer",
                     payment_status="unpaid", paid_amount=0, items=[line("choc-chip-med", "Chocolate Chip [Medium]", 2, 23.0)],
                     raw_proof_text="2026-11-30 09:12 | Customer H | … | Pending Transfer"),
])

SELLER = SellerProfile(
    business_name="Demo Home Bakery", owner_alias="Owner (Home Baker)", ssm_number="DEMO-0000-X",
    location="Shah Alam, Selangor", duit_now_id="DuitNow demo payee", bank_name="Demo Bank / eWallet",
    report_period_monthly="November 2026", report_period_annual="FY 2026 (Jan–Nov 2026)",
    report_period_weekly="24–30 Nov 2026",
)
CATALOG = [
    CatalogSku(sku_id="choc-chip-big", name="Chocolate Chip [Big]", base_name="Chocolate Chip", size="Big", group="jar",
               unit_price=32.0, estimated_cost=11.5,
               ingredients={"butter_g": 140, "flour_g": 185, "dark_choc_g": 150, "brown_sugar_g": 110, "big_tub_pcs": 1}),
    CatalogSku(sku_id="choc-chip-med", name="Chocolate Chip [Medium]", base_name="Chocolate Chip", size="Medium", group="jar",
               unit_price=23.0, estimated_cost=8.3,
               ingredients={"butter_g": 100, "flour_g": 135, "dark_choc_g": 110, "brown_sugar_g": 80, "med_tub_pcs": 1}),
    CatalogSku(sku_id="choc-chip-small", name="Chocolate Chip [Small]", base_name="Chocolate Chip", size="Small", group="jar",
               unit_price=10.0, estimated_cost=3.7,
               ingredients={"butter_g": 45, "flour_g": 60, "dark_choc_g": 50, "brown_sugar_g": 35, "small_tub_pcs": 1}),
]
PANTRY = {
    "butter_g": PantryItem(label="Pure Butter / Buttercup", unit="g", in_pantry=600),
    "dark_choc_g": PantryItem(label="Dark Chocolate Chips", unit="g", in_pantry=500),
}
MARGINS = [
    SkuMargin(**c.model_dump(), gross_profit=round(c.unit_price - c.estimated_cost, 2),
              margin_pct=round((c.unit_price - c.estimated_cost) / c.unit_price * 100))
    for c in CATALOG
]
SUMMARY = SummaryResponse(
    dashboard=DashboardSummary(
        money_collected=15.0, outstanding=112.0, recorded_expenses=35.5, cash_after_expenses=-20.5,
        unpaid_orders=[TX_UNPAID, TX_REVIEW], unpaid_count=2, needs_review_count=1,
        sales_count=3, expenses_count=1, total_count=4,
        expense_breakdown=[ExpenseBreakdownItem(category="Ingredients", amount=35.5, pct=100),
                           ExpenseBreakdownItem(category="Packaging", amount=0.0, pct=0),
                           ExpenseBreakdownItem(category="Utilities", amount=0.0, pct=0)],
    ),
    prep=PrepAndShoppingList(
        active_orders_count=3,
        bake_queue=[BakeQueueItem(sku_id="soft-double-choc", name="Double Chocolate Soft Cookie", quantity=3, slots=[SLOT]),
                    BakeQueueItem(sku_id="choc-chip-small", name="Chocolate Chip [Small]", quantity=3, slots=[SLOT]),
                    BakeQueueItem(sku_id="choc-chip-big", name="Chocolate Chip [Big]", quantity=2, slots=[SLOT])],
        shopping_list=[ShoppingItem(key="dark_choc_g", label="Dark Chocolate Chips", unit="g", required=560, in_pantry=500),
                       ShoppingItem(key="butter_g", label="Pure Butter / Buttercup", unit="g", required=415, in_pantry=600)],
        shopping_alerts_count=1,
    ),
    margins=MARGINS,
)
BOOTSTRAP = BootstrapResponse(
    transactions=TRANSACTIONS, seller_profile=SELLER, cookie_catalog=CATALOG, pantry_meta=PANTRY, summary=SUMMARY,
)
