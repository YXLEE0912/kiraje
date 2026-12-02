# OWNER: Person B — dashboard maths against a real seeded DB
# Hand-calculated expectations from seed_data.json:
#   sales: 18.00 paid, 58.00 unpaid, 36.00 unpaid (needs review)  -> collected 18, outstanding 94
#   expense receipt total 389.00                                   -> recorded 389
#   cash after expenses = 18 - 389 = -371
#   stock: jar-small 6@8=48 (low: 6<=6), jar-medium 2@18=36 (low: 2<=4), jar-large 5@27=135,
#          soft-cookie 20@4=80, dubai-chewy 8@8=64  -> total 363
#   low stock = {jar-small, jar-medium}; choc-chip-med margin 23-18=5 (22%)
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem)
from seed import seed as run_seed, DEMO_FILE
from app.routers.dashboard import router


@pytest.fixture(autouse=True)
def _wipe_after():
    """Leave the shared test DB empty — A's ingest tests rely on an empty
    stock/transaction state (raw names kept, no unknown-ingredient flags)."""
    yield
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


def make_client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_dashboard_maths_on_real_db():
    init_db()
    with SessionLocal() as db:
        # children/referenced rows first (same FK order as test_orders_router)
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()
        run_seed(db, DEMO_FILE)  # seed_data.json: the hand-calculated numbers above

    c = make_client()

    d = c.get("/api/summary").json()["dashboard"]
    assert d["moneyCollected"] == 18.0
    assert d["outstanding"] == 94.0          # 58 + 36
    assert d["recordedExpenses"] == 389.0
    assert d["cashAfterExpenses"] == -371.0
    assert d["unpaidCount"] == 2 and d["salesCount"] == 3 and d["expensesCount"] == 1
    assert d["needsReviewCount"] == 1        # Customer C's RM25 vs RM36 mismatch
    inv_cat = next(x for x in d["expenseBreakdown"] if x["category"] == "Inventory")
    assert inv_cat["amount"] == 389.0 and inv_cat["pct"] == 100

    s = c.get("/api/summary").json()
    inv = s["inventory"]
    assert inv["totalStockValue"] == 363.0   # 48+36+135+80+64
    assert {x["stockItemId"] for x in inv["stockItems"]} == {
        "jar-small", "jar-medium", "jar-large", "soft-cookie", "dubai-chewy"}
    assert {x["stockItemId"] for x in inv["lowStock"]} == {"jar-small", "jar-medium"}
    med = next(x for x in inv["stockItems"] if x["stockItemId"] == "jar-medium")
    assert med["stockQty"] == 2.0 and med["reorderAt"] == 4.0 and med["lowStock"]

    marg = next(m for m in s["margins"] if m["skuId"] == "choc-chip-med")
    assert marg["estimatedCost"] == 18.0 and marg["grossProfit"] == 5.0
    assert marg["marginPct"] == 22           # round(5/23*100)

    b = c.get("/api/bootstrap").json()
    assert len(b["transactions"]) == 4
    assert b["pantryMeta"] == {}             # deprecated key present but empty
    assert b["cookieCatalog"] and all(x["ingredients"] == {} for x in b["cookieCatalog"])
    tx = next(t for t in b["transactions"] if t["id"] == "TX-2026-1203")
    assert tx["needsReview"] and not tx["mathVerified"]
    assert tx["date"] == "1 Dec 2026" and tx["month"] == "2026-12"
    # seller profile from the seeded row
    assert b["sellerProfile"]["businessName"] == "Demo Home Bakery"


def test_dashboard_empty_db_falls_back_to_demo():
    """Unseeded install: bootstrap must still render (demo data), not crash."""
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

    c = make_client()
    b = c.get("/api/bootstrap").json()
    assert b["transactions"]                 # demo fallback served
    s = c.get("/api/summary").json()
    assert s["inventory"]["stockItems"]      # v2 block present even in fallback

def test_seeded_empty_ledger_shows_real_data_not_stubs():
    """Production state after migration: Doughn't Stop catalog seeded, ledger
    empty (real orders start 5 Dec). Bootstrap must serve the REAL catalog —
    never demo/stub data — even with zero transactions."""
    init_db()
    with SessionLocal() as db:
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()
        run_seed(db)  # REAL seed_data.json: 17 products, 8 stock items, 0 tx
        db.commit()

    c = make_client()
    b = c.get("/api/bootstrap").json()
    assert b["sellerProfile"]["businessName"] == "Doughn't Stop"
    assert len(b["cookieCatalog"]) == 17
    assert len(b["stockItems"]) == 8
    assert b["transactions"] == []
    assert b["summary"]["dashboard"]["moneyCollected"] == 0.0
    assert b["summary"]["inventory"]["totalStockValue"] == 0.0  # all stock seeded 0
    s = c.get("/api/summary").json()
    assert {x["stockItemId"] for x in s["inventory"]["stockItems"]} == {
        "jar-small", "jar-medium", "jar-big", "soft-vanilla", "soft-red-velvet",
        "soft-matcha", "soft-double-choc", "dubai-chewy"}

