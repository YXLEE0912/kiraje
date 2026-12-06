# OWNER: Person A — v2.2 fulfilment lifecycle: Prep List aggregation, stock
# deduction timing (complete / revert / delete), backfill, and the guard rails.
# Hand-calculated against seed_data.demo.json (jar-medium opening 2 @ 18.0,
# demo receipt stripped by _seed, so opening == the only history).
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem, TransactionAudit)
from seed import seed as run_seed, DEMO_FILE
from app.routers.transactions import router as tx_router
from app.routers.dashboard import router as dash_router


@pytest.fixture(autouse=True)
def _wipe():
    init_db()
    _clean()
    yield
    _clean()


def _clean():
    with SessionLocal() as db:
        for m in (TransactionAudit, TransactionItem, TxRow, ReceiptItem, Receipt,
                  Product, StockItem, SellerProfile):
            db.query(m).delete()
        db.commit()


def _seed():
    init_db()
    with SessionLocal() as db:
        run_seed(db, DEMO_FILE)
        for sid, qty, cost in [("jar-small", 6, 8), ("jar-medium", 2, 18),
                               ("jar-large", 5, 27), ("soft-cookie", 20, 4),
                               ("dubai-chewy", 8, 8)]:
            s = db.get(StockItem, sid)
            s.opening_qty = qty
            s.opening_cost = cost
        db.query(ReceiptItem).filter(ReceiptItem.receipt_id == "#R-005").delete()
        db.query(TxRow).filter(TxRow.receipt_id == "#R-005").delete()
        db.query(Receipt).filter(Receipt.id == "#R-005").delete()
        for tid in ("TX-2026-1201", "TX-2026-1202", "TX-2026-1203"):
            db.query(TransactionItem).filter(TransactionItem.transaction_id == tid).delete()
            db.query(TxRow).filter(TxRow.id == tid).delete()
        db.commit()


def make_client():
    app = FastAPI()
    app.include_router(tx_router)
    app.include_router(dash_router)
    return TestClient(app)


def _save(client, paid=False, fulfillment=None):
    draft = {
        "customer": "Customer A", "pickupSlot": "Friday 12PM–3PM",
        "paymentStatus": "paid" if paid else "unpaid", "paidAmount": 0,
        "inputSource": "manual", "rawProofText": "",
        "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]",
                   "quantity": 2, "unitPrice": 23.0}],
    }
    if fulfillment:
        draft["fulfillmentStatus"] = fulfillment
    r = client.post("/api/transactions", json={"kind": "order", "draft": draft})
    assert r.status_code == 201, r.text
    return r.json()["transactions"][0]


def _stock(sid="jar-medium") -> float:
    with SessionLocal() as db:
        return float(db.get(StockItem, sid).stock_qty)


def _summary(client):
    r = client.get("/api/summary")
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------ default + shape

def test_new_order_defaults_to_pending_and_does_not_deduct_stock():
    _seed()
    c = make_client()
    tx = _save(c)
    assert tx["fulfillmentStatus"] == "pending"
    assert _stock() == 2.0  # save no longer deducts (v2.1 rule removed)


def test_expenses_return_null_fulfillment():
    _seed()
    c = make_client()
    r = c.post("/api/transactions", json={"kind": "receipt", "draft": {
        "receiptId": "#R-001", "storeName": "Supplier", "category": "Inventory",
        "date": "1 Dec 2026", "lineItems": [
            {"name": "Medium", "stockItemId": "jar-medium", "quantity": 1,
             "unitPrice": 18.0, "amount": 18.0}],
    }})
    assert r.status_code == 201, r.text
    assert r.json()["transactions"][0]["fulfillmentStatus"] is None


def test_create_as_completed_deducts_stock_immediately():
    _seed()
    c = make_client()
    tx = _save(c, fulfillment="completed")
    assert tx["fulfillmentStatus"] == "completed"
    assert _stock() == 0.0  # 2 - 2


def test_patch_fulfillment_on_expense_422():
    _seed()
    c = make_client()
    r = c.post("/api/transactions", json={"kind": "receipt", "draft": {
        "receiptId": "#R-001", "storeName": "Supplier", "category": "Inventory",
        "date": "1 Dec 2026", "lineItems": [
            {"name": "Medium", "stockItemId": "jar-medium", "quantity": 1,
             "unitPrice": 18.0, "amount": 18.0}],
    }})
    tx_id = r.json()["transactions"][0]["id"]
    r = c.patch(f"/api/transactions/{tx_id}", json={"fulfillmentStatus": "completed"})
    assert r.status_code == 422


# ------------------------------------------------------------ lifecycle maths

def test_complete_deducts_and_revert_restores():
    _seed()
    c = make_client()
    tx = _save(c)  # pending: 2
    assert _stock() == 2.0
    r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
    assert r.status_code == 200 and r.json()["fulfillmentStatus"] == "completed"
    assert _stock() == 0.0  # 2 - 2
    r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "pending"})
    assert r.status_code == 200 and r.json()["fulfillmentStatus"] == "pending"
    assert _stock() == 2.0  # restored


def test_no_double_deduction_on_repeated_completed_patch():
    _seed()
    c = make_client()
    tx = _save(c, fulfillment="completed")
    for _ in range(3):  # PATCHing completed onto completed is a no-op
        r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
        assert r.status_code == 200
    assert _stock() == 0.0  # deducted exactly once


def test_delete_completed_order_restores_stock():
    _seed()
    c = make_client()
    tx = _save(c, fulfillment="completed")
    assert _stock() == 0.0
    assert c.delete(f"/api/transactions/{tx['id']}").status_code == 204
    assert _stock() == 2.0  # restored


def test_delete_pending_order_does_not_move_stock():
    _seed()
    c = make_client()
    tx = _save(c)  # pending
    assert _stock() == 2.0
    assert c.delete(f"/api/transactions/{tx['id']}").status_code == 204
    assert _stock() == 2.0  # never took stock, nothing to restore


def test_fulfillment_patch_is_audited():
    _seed()
    c = make_client()
    tx = _save(c)
    r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
    audits = r.json()["audit"]
    assert any("fulfilment" in a["summary"] for a in audits)
    # no-op patch adds no audit row
    n = len(audits)
    r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
    assert len(r.json()["audit"]) == n


# ------------------------------------------------------------ prep aggregation

def test_prep_list_sums_pending_orders_and_ignores_payment_status():
    _seed()
    c = make_client()
    _save(c, paid=True)    # paid but pending -> IN the prep list
    _save(c, paid=False)   # unpaid and pending -> IN the prep list
    _save(c, fulfillment="completed")  # completed -> OUT
    s = _summary(c)
    prep = s["prep"]
    assert prep["activeOrdersCount"] == 2
    item = next(i for i in prep["bakeQueue"] if i["skuId"] == "choc-chip-med")
    assert item["quantity"] == 4  # 2 + 2
    assert item["name"] == "Chocolate Chip [Medium]"


def test_prep_list_empties_once_all_completed():
    _seed()
    c = make_client()
    tx = _save(c)
    assert _summary(c)["prep"]["activeOrdersCount"] == 1
    c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
    prep = _summary(c)["prep"]
    assert prep["activeOrdersCount"] == 0 and prep["bakeQueue"] == []


def test_restock_unchanged_low_stock_rule():
    _seed()  # jar-medium: qty 2 <= reorder 4 -> lowStock; jar-large 5 > 3 -> not
    c = make_client()
    inv = _summary(c)["inventory"]
    low = {i["stockItemId"] for i in inv["lowStock"]}
    assert "jar-medium" in low and "jar-large" not in low


# ------------------------------------------------------------ backfill

def test_backfill_existing_sales_completed_without_re_deducting():
    """A genuine v2.1 DB: transactions table WITHOUT the fulfillment_status column
    (stock already deducted at save time). init_db adds the column and backfills
    SALES to 'completed' — expenses null, stock numbers untouched."""
    _seed()
    c = make_client()
    _save(c)  # pending save under v2.2: no deduction
    assert _stock() == 2.0
    _save(c, fulfillment="completed")  # a completed sale with stock deducted
    assert _stock() == 0.0

    # rebuild the transactions table exactly as v2.1 had it: current columns MINUS
    # fulfillment_status (create_all would add the column, so DROP + hand-build)
    from app.db import engine
    from app.models import Transaction as TxModel
    from datetime import date as _date
    with SessionLocal() as db:
        old = db.query(TxRow).all()
        rows = [(t.id, t.type) for t in old]
        db.close()
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.exec_driver_sql("DROP TABLE transactions")
        cols_sql = ",\n  ".join(f"{c.name} {c.type}"
                                for c in TxModel.__table__.columns
                                if c.name != "fulfillment_status")
        conn.exec_driver_sql(f"CREATE TABLE transactions (\n  {cols_sql}\n)")
        # pre-v2.2 rows: NULL fulfillment, and stock WAS deducted at save (v2.1)
        for tid, ttype in rows:
            conn.exec_driver_sql(
                "INSERT INTO transactions (id,type,counterparty,occurred_on,item_summary,"
                "total_amount,paid_amount,payment_status,source_type,input_method_label) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (tid, ttype, "A", "2026-12-01", "x", 46, 0, "unpaid", "manual", "M"))

    init_db()  # migration: column added, sales backfilled to 'completed'
    with SessionLocal() as db:
        for t in db.query(TxRow).all():
            if t.type == "sale":
                assert t.fulfillment_status == "completed"
            else:
                assert t.fulfillment_status is None
    # stock untouched by the backfill: stays at the v2.1 save-time numbers (0.0)
    assert _stock() == 0.0


def test_seed_demo_has_pending_orders():
    """Demo data keeps the Prep List non-empty (TX-1202/1203 pending, 1201 completed)."""
    init_db()
    with SessionLocal() as db:
        run_seed(db, DEMO_FILE)
        db.query(ReceiptItem).filter(ReceiptItem.receipt_id == "#R-005").delete()
        db.query(TxRow).filter(TxRow.receipt_id == "#R-005").delete()
        db.query(Receipt).filter(Receipt.id == "#R-005").delete()
        db.commit()
        statuses = {t.id: t.fulfillment_status for t in
                    db.query(TxRow).filter(TxRow.type == "sale").all()}
    assert statuses["TX-2026-1201"] == "completed"
    assert statuses["TX-2026-1202"] == "pending"
    assert statuses["TX-2026-1203"] == "pending"
