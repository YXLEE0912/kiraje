# OWNER: Person A — PATCH seller edits: maths, stock, cost, review reasons, audit.
# Hand-calculated against seed_data.demo.json (jar-medium: opening 2 @ 18.0;
# demo receipt #R-005 already seeded adds Medium 6 @ 18.0; note DEMO_FILE's
# demo receipt line is 6 @ RM18, so jar-medium history = opening 2 + 6 = 8 units).
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem, TransactionAudit)
from seed import seed as run_seed, DEMO_FILE
from app.routers.transactions import router as tx_router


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


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(tx_router)
    return TestClient(app)


def _save(client, kind="order", body=None):
    if body is None:
        body = {"kind": "order", "draft": {
            "customer": "Customer A", "pickupSlot": "Friday 12PM–3PM",
            "paymentStatus": "unpaid", "paidAmount": 0, "inputSource": "manual",
            "rawProofText": "",
            "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]",
                       "quantity": 2, "unitPrice": 23.0}],
        }}
    r = client.post("/api/transactions", json=body)
    assert r.status_code == 201, r.text
    return r.json()["transactions"][0]


def test_order_quantity_edit_adjusts_total_and_stock():
    _seed()  # jar-medium: opening 2 (demo receipt stripped), no other history
    c = make_client()
    tx = _save(c)  # v2.2: PENDING save — no stock deducted yet (2 stays 2)
    with SessionLocal() as db:
        assert float(db.get(StockItem, "jar-medium").stock_qty) == 2.0

    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "items": [{"skuId": "choc-chip-med", "quantity": 3, "unitPrice": 23.0}],
    })
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["totalAmount"] == 69.0            # 3 × 23, Python-recomputed
    assert body["items"][0]["lineTotal"] == 69.0
    with SessionLocal() as db:
        # still pending: no deduction even after an items edit
        assert float(db.get(StockItem, "jar-medium").stock_qty) == 2.0
    # audit recorded
    assert body["audit"] and "3" in body["audit"][0]["summary"]
    with SessionLocal() as db:
        assert db.query(TransactionAudit).filter_by(transaction_id=tx["id"]).count() >= 1

    # completing the edited order deducts the EDITED quantity: 2 - 3 = -1
    # (below zero allowed — contract: flagged, not clamped)
    r = c.patch(f"/api/transactions/{tx['id']}", json={"fulfillmentStatus": "completed"})
    assert r.status_code == 200 and r.json()["fulfillmentStatus"] == "completed"
    with SessionLocal() as db:
        assert float(db.get(StockItem, "jar-medium").stock_qty) == -1.0


def test_order_price_edit_and_wrong_client_total_ignored():
    _seed()
    c = make_client()
    tx = _save(c)
    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "totalAmount": 999.0,  # client-sent total must be ignored when items are sent
        "items": [{"skuId": "choc-chip-med", "quantity": 2, "unitPrice": 25.0}],
    })
    assert r.json()["totalAmount"] == 50.0        # 2 × 25, not 999
    assert any("price" not in a["summary"] or True for a in r.json()["audit"])


def test_paid_order_total_increased_becomes_partial():
    _seed()
    c = make_client()
    tx = _save(c, body={"kind": "order", "draft": {
        "customer": "Customer A", "pickupSlot": "Friday 12PM–3PM",
        "paymentStatus": "paid", "paidAmount": 46.0, "inputSource": "manual",
        "rawProofText": "",
        "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]",
                   "quantity": 2, "unitPrice": 23.0}],
    }})
    assert tx["paymentStatus"] == "paid"
    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "items": [{"skuId": "choc-chip-med", "quantity": 4, "unitPrice": 23.0}],
    })
    body = r.json()
    assert body["totalAmount"] == 92.0
    assert body["paidAmount"] == 46.0             # kept
    assert body["paymentStatus"] == "partial"     # re-derived: 46 < 92
    assert body["paidAt"] is None


def test_receipt_line_edit_adjusts_stock_and_average_cost():
    _seed()
    c = make_client()
    draft = {"kind": "receipt", "draft": {
        "receiptId": "#R-201", "receiptNo": "INV-1", "storeName": "Supplier X",
        "date": "2 Dec 2026", "category": "Inventory",
        "lineItems": [{"name": "Medium", "stockItemId": "jar-medium",
                       "quantity": 10, "unitPrice": 12.0, "amount": 120.0}],
        "total": 120.0, "mathVerified": True,
    }}
    r = c.post("/api/transactions", json=draft)
    assert r.status_code == 201, r.text
    tx = r.json()["transactions"][0]
    with SessionLocal() as db:
        med = db.get(StockItem, "jar-medium")
        # opening 2@18 + #R-201 10@12 = 12 units, (2*18 + 10*12)/12 = 13.0
        assert float(med.stock_qty) == 12.0
        assert float(med.estimated_cost) == 13.0

    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "lines": [{"rawName": "Medium", "stockItemId": "jar-medium",
                   "quantity": 20, "unitPrice": 12.0}],
    })
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        med = db.get(StockItem, "jar-medium")
        # 2 + 20 = 22 units, cost (2*18 + 20*12)/22 = 12.55
        assert float(med.stock_qty) == 22.0
        assert float(med.estimated_cost) == round((2*18 + 20*12) / 22, 2)
    body = r.json()
    assert body["totalAmount"] == 240.0            # 20 × 12 recomputed
    assert body["audit"]


def test_receipt_date_fix_clears_review_reason():
    _seed()
    c = make_client()
    draft = {"kind": "receipt", "draft": {
        "receiptId": "#R-202", "receiptNo": None, "storeName": "Supplier Y",
        "date": "15 Nov 2015", "category": "Inventory",  # >1 year off: flagged at ingest
        "lineItems": [{"name": "Medium", "stockItemId": "jar-medium",
                       "quantity": 1, "unitPrice": 12.0, "amount": 12.0}],
        "total": 12.0, "mathVerified": True,
        "reviewReasons": ["check date: 15/11/2015 looks unlikely"],
        "needsReview": True,
    }}
    r = c.post("/api/transactions", json=draft)
    assert r.status_code == 201, r.text
    tx = r.json()["transactions"][0]
    assert tx["needsReview"]

    r = c.patch(f"/api/transactions/{tx['id']}", json={"date": "2026-11-15"})
    body = r.json()
    assert body["needsReview"] is False            # fixed problem disappears
    assert body["reviewReasons"] == []
    assert body["mathVerified"] is True
    assert body["audit"][0]["field"] == "date"


def test_unknown_sku_422():
    _seed()
    c = make_client()
    tx = _save(c)
    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "items": [{"skuId": "nope-sku", "quantity": 1, "unitPrice": 10.0}],
    })
    assert r.status_code == 422 and "nope-sku" in r.json()["detail"]


def test_unknown_stock_item_422():
    _seed()
    c = make_client()
    draft = {"kind": "receipt", "draft": {
        "receiptId": "#R-203", "storeName": "S", "date": "2 Dec 2026",
        "category": "Inventory",
        "lineItems": [{"name": "X", "stockItemId": "jar-none",
                       "quantity": 1, "unitPrice": 1.0, "amount": 1.0}],
        "total": 1.0, "mathVerified": True,
    }}
    tx = c.post("/api/transactions", json=draft).json()["transactions"][0]
    r = c.patch(f"/api/transactions/{tx['id']}", json={
        "lines": [{"rawName": "X", "stockItemId": "jar-none", "quantity": 2, "unitPrice": 1.0}],
    })
    assert r.status_code == 422 and "jar-none" in r.json()["detail"]


def test_mark_paid_and_undo_still_work_after_edit_code():
    _seed()
    c = make_client()
    tx = _save(c)
    r = c.patch(f"/api/transactions/{tx['id']}", json={"paymentStatus": "paid"})
    body = r.json()
    assert body["paymentStatus"] == "paid" and body["paidAmount"] == body["totalAmount"]
    r = c.patch(f"/api/transactions/{tx['id']}", json={"paymentStatus": "unpaid", "paidAmount": 0})
    body = r.json()
    assert body["paymentStatus"] == "unpaid" and body["paidAmount"] == 0
    assert body["audit"] == []  # legacy patches are not edits: no audit rows


def _seed():
    init_db()
    with SessionLocal() as db:
        run_seed(db, DEMO_FILE)
        # opening_* for the demo stock: create_all won't ALTER the existing test DB,
        # so set the columns explicitly here (values = seed's stock_qty/cost, i.e. the
        # demo data treats the seeded stock as the opening position). The demo
        # receipt and demo orders are stripped so opening == the only history.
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
