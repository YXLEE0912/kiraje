# OWNER: Person B — end-to-end receipt save flow: ingest-shaped draft -> POST
# /api/transactions -> stock bumped, weighted-average buy price, needs_review.
#
# Hand-calculated (jar-medium starts at stock 2 @ RM18.00):
#   save clean fixture:   +20 @ RM12 -> stock 22, cost (2*18 + 20*12)/22 = 12.545
#   mismatch fixture:     flagged (10*12=120 != 150; lines 275 != total 300)
#   clean then mismatch:  +10 @ RM12 -> (22*12.545 + 10*12)/32 ≈ 12.409
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem)
from seed import seed as run_seed, DEMO_FILE
from app.routers.transactions import router as tx_router

FIXTURES = Path(__file__).parent / "fixtures"


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(tx_router)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _wipe_both_ways():
    init_db()
    _clean()
    yield
    _clean()


def _clean():
    with SessionLocal() as db:
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()
        db.commit()


def _seed_with_stock():
    init_db()
    with SessionLocal() as db:
        run_seed(db, DEMO_FILE)  # jar-medium: stock 2, cost 18.0
        return db.get(StockItem, "jar-medium")


def _post_receipt(client, fixture: str):
    draft = json.loads((FIXTURES / fixture).read_text(encoding="utf-8"))
    draft.pop("_comment", None)
    return client.post("/api/transactions", json={"kind": "receipt", "draft": draft}), draft


def test_clean_receipt_bumps_stock_and_averages_cost():
    _seed_with_stock()
    c = make_client()
    r, draft = _post_receipt(c, "inventory_receipt_clean.json")
    assert r.status_code == 201, r.text
    tx = r.json()["transactions"][0]
    assert tx["type"] == "expense" and tx["totalAmount"] == 450.0
    assert tx["expenseCategory"] == "Inventory" and tx["receiptId"] == "#R-101"
    assert tx["paymentStatus"] == "paid" and tx["paidAt"]

    with SessionLocal() as db:
        med = db.get(StockItem, "jar-medium")
        assert float(med.stock_qty) == 22.0                      # 2 + 20
        assert float(med.estimated_cost) == round((2 * 18.0 + 20 * 12.0) / 22, 2)  # 12.55
        sm = db.get(StockItem, "jar-small")
        assert float(sm.stock_qty) == 21.0                       # 6 + 15
        receipt = db.get(Receipt, "#R-101")
        assert receipt is not None and float(receipt.total) == 450.0
        items = db.query(ReceiptItem).filter_by(receipt_id="#R-101").all()
        assert len(items) == 3 and all(i.stock_item_id for i in items)


def test_mismatch_receipt_flagged_but_still_applies_stock():
    """A confirmed-with-review receipt saves (seller accepted the flag) —
    stock still moves; needs_review is recorded on the expense transaction."""
    _seed_with_stock()
    c = make_client()
    r, _ = _post_receipt(c, "inventory_receipt_mismatch.json")
    assert r.status_code == 201, r.text
    tx = r.json()["transactions"][0]
    assert tx["needsReview"] and not tx["mathVerified"]
    assert any("mismatch" in x for x in tx["reviewReasons"])

    with SessionLocal() as db:
        med = db.get(StockItem, "jar-medium")
        assert float(med.stock_qty) == 12.0                      # 2 + 10
        large = db.get(StockItem, "jar-large")
        assert float(large.stock_qty) == 10.0                    # 5 + 5
        row = db.get(TxRow, tx["id"])
        assert row.needs_review


def test_duplicate_receipt_id_409():
    _seed_with_stock()
    c = make_client()
    r, _ = _post_receipt(c, "inventory_receipt_clean.json")
    assert r.status_code == 201
    r2, _ = _post_receipt(c, "inventory_receipt_clean.json")
    assert r2.status_code == 409 and r2.json()["detail"] == "receipt_already_saved"


def test_unmatched_stock_item_saved_as_null_not_500():
    _seed_with_stock()
    c = make_client()
    draft = json.loads((FIXTURES / "inventory_receipt_clean.json").read_text(encoding="utf-8"))
    draft.pop("_comment", None)
    draft["lineItems"][0]["stockItemId"] = "jar-does-not-exist"
    r = c.post("/api/transactions", json={"kind": "receipt", "draft": draft})
    assert r.status_code == 201, r.text
    with SessionLocal() as db:
        items = db.query(ReceiptItem).filter_by(receipt_id="#R-101").all()
        first = next(i for i in items if i.name == "Medium")
        assert first.stock_item_id is None                       # FK-safe, flagged for nothing
        med = db.get(StockItem, "jar-medium")
        assert float(med.stock_qty) == 2.0                       # untouched — no bump for unknown id


def test_real_prices_receipt_against_real_seed():
    """The seller's actual supplier invoice shape (prices real, supplier
    identity anonymised per rule 8) saved against the REAL seed (stock 0):
    all 8 stock items bump, RM371 total matches the paper invoice. During the
    real-data session this entry becomes her opening stock."""
    init_db()
    _clean()
    with SessionLocal() as db:
        run_seed(db)  # REAL seed_data.json: all stock_qty 0

    c = make_client()
    draft = json.loads((FIXTURES / "inventory_receipt_real_prices.json").read_text(encoding="utf-8"))
    draft.pop("_comment", None)
    r = c.post("/api/transactions", json={"kind": "receipt", "draft": draft})
    assert r.status_code == 201, r.text
    tx = r.json()["transactions"][0]
    assert tx["totalAmount"] == 371.0 and tx["expenseCategory"] == "Inventory"

    with SessionLocal() as db:
        expected = {"jar-small": 10, "jar-medium": 4, "jar-big": 3, "soft-vanilla": 6,
                    "soft-red-velvet": 6, "soft-double-choc": 6, "soft-matcha": 6,
                    "dubai-chewy": 3}
        for sid, qty in expected.items():
            stock = db.get(StockItem, sid)
            assert float(stock.stock_qty) == float(qty), f"{sid}: {stock.stock_qty} != {qty}"
            assert float(stock.estimated_cost) > 0               # buy price recorded
        assert float(db.get(Receipt, "#R-103").total) == 371.0


def test_delete_transaction_removes_row_and_items():
    """Frontend Buku Tunai delete button: DELETE /api/transactions/{tx_id}."""
    _seed_with_stock()
    c = make_client()
    # save an order, then delete it
    draft = json.loads((FIXTURES / "whatsapp_draft_simple.json").read_text(encoding="utf-8")) \
        if (FIXTURES / "whatsapp_draft_simple.json").exists() else None
    order = {
        "kind": "order",
        "draft": {
            "customer": "Customer D", "pickupSlot": "Friday 12PM–3PM",
            "paymentStatus": "unpaid", "paidAmount": 0, "inputSource": "whatsapp_text",
            "rawProofText": "x",
            "items": [{"skuId": "choc-chip-med", "name": "Chocolate Chip [Medium]",
                       "quantity": 1, "unitPrice": 23.0}],
        },
    }
    r = c.post("/api/transactions", json=order)
    assert r.status_code == 201, r.text
    tx_id = r.json()["transactions"][0]["id"]

    d = c.delete(f"/api/transactions/{tx_id}")
    assert d.status_code == 204, d.text
    # gone from DB (this test app mounts only the transactions router — no /api/orders here)
    with SessionLocal() as db:
        assert db.get(TxRow, tx_id) is None
        assert db.query(TransactionItem).filter_by(transaction_id=tx_id).count() == 0
    # unknown id -> 404
    assert c.delete("/api/transactions/NOPE").status_code == 404
    # double delete -> 404
    assert c.delete(f"/api/transactions/{tx_id}").status_code == 404
