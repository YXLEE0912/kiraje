# OWNER: Person B — tests for GET /api/orders and GET /api/receipts
from datetime import date, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem)
from app.routers.orders import router


@pytest.fixture(autouse=True)
def _wipe_after():
    """Leave the shared test DB empty — other tests rely on that state."""
    yield
    _clean()


def _clean():
    init_db()
    with SessionLocal() as db:
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()
        db.commit()


def make_app() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def seed() -> None:
    init_db()
    with SessionLocal() as db:
        # children/referenced rows first: transaction_items -> transactions ->
        # receipt_items -> transactions(receipt_id) -> receipts; products before stock_items
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()

        db.add(SellerProfile(id=1, business_name="t", owner_alias="t", ssm_number="t",
                             location="t", duitnow_id="t", bank_name="t"))
        jar = StockItem(id="jar-medium", name="Jar Medium", estimated_cost=18.0,
                        stock_qty=10, reorder_at=4)
        db.add(jar)
        receipt = Receipt(id="#R-001", store_name="Supplier Demo", category="Inventory",
                          receipt_date=date(2026, 12, 1), total=108.0)
        db.add(receipt)
        db.add(ReceiptItem(receipt_id="#R-001", name="Medium", amount=108.0,
                           stock_item_id="jar-medium", quantity=6, unit_price=18.0))
        order = TxRow(id="TX-2026-1201", type="sale", counterparty="Customer B",
                      occurred_on=date(2026, 12, 1), item_summary="Chocolate Chip [Medium] × 2",
                      total_amount=46.0, paid_amount=0.0, payment_status="unpaid",
                      needs_review=False, source_type="whatsapp_text",
                      input_method_label="WhatsApp Text Parse",
                      trust_check_summary="", duplicate_check_passed=True,
                      created_at=datetime(2026, 12, 1, 10, 0, 0))
        db.add(TransactionItem(transaction_id="TX-2026-1201", sku_id="choc-chip-med",
                              name="Chocolate Chip [Medium]", quantity=2,
                              unit_price=23.0, line_total=46.0))
        expense = TxRow(id="TX-2026-1202", type="expense", counterparty="Supplier Demo",
                        occurred_on=date(2026, 12, 1), item_summary="Jar Medium × 6",
                        total_amount=108.0, paid_amount=108.0, payment_status="paid",
                        expense_category="Inventory", needs_review=False,
                        source_type="receipt_ocr", input_method_label="Receipt OCR (#R-001)",
                        receipt_id="#R-001", trust_check_summary="", duplicate_check_passed=True,
                        math_verified=True, created_at=datetime(2026, 12, 1, 11, 0, 0))
        db.add_all([order, expense])
        db.commit()


def test_orders_and_receipts():
    seed()
    c = make_app()

    orders = c.get("/api/orders").json()
    assert len(orders) == 1
    o = orders[0]
    assert o["id"] == "TX-2026-1201" and o["type"] == "sale"
    assert o["month"] == "2026-12" and o["date"] == "1 Dec 2026"
    assert o["items"][0]["lineTotal"] == 46.0 and o["totalAmount"] == 46.0
    assert o["paymentStatus"] == "unpaid" and o["pendingDays"] >= 0

    # filters
    assert c.get("/api/orders", params={"payment_status": "paid"}).json() == []
    assert c.get("/api/orders", params={"month": "2026-11"}).json() == []
    assert len(c.get("/api/orders", params={"month": "2026-12"}).json()) == 1

    receipts = c.get("/api/receipts").json()
    assert len(receipts) == 1
    r = receipts[0]
    assert r["type"] == "expense" and r["expenseCategory"] == "Inventory"
    assert r["receiptId"] == "#R-001"
    assert r["lineItems"][0]["quantity"] == 6.0 and r["lineItems"][0]["unitPrice"] == 18.0

    assert c.get("/api/receipts", params={"category": "Packaging"}).json() == []
    assert c.get("/api/receipts", params={"category": "Inventory"}).json()[0]["id"] == "TX-2026-1202"
