# OWNER: Person B — weekly export tests (CSV filter + real PDF)
# Seed data occurred_on = 2026-12-01 (a Tuesday). Week containing it:
# Monday 2026-11-30 .. Sunday 2026-12-06. Hand-checked expectations:
#   CSV rows: 4 (3 sales + 1 expense); balance only for unpaid sales
#   TX-2026-1201 paid 18.00 balance 0.00; TX-2026-1202 unpaid 58.00 balance 58.00
from datetime import date
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.db import init_db, SessionLocal
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem)
from seed import seed as run_seed, DEMO_FILE
from app.routers.export import router


@pytest.fixture(autouse=True)
def _wipe_after(monkeypatch):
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


WEEK = {"weekStart": "2026-11-30"}  # Monday of the week containing 1 Dec


def seed_db() -> None:
    init_db()
    with SessionLocal() as db:
        db.query(TransactionItem).delete()
        db.query(TxRow).delete()
        db.query(ReceiptItem).delete()
        db.query(Receipt).delete()
        db.query(Product).delete()
        db.query(StockItem).delete()
        db.query(SellerProfile).delete()
        run_seed(db, DEMO_FILE)


def test_csv_weekly_filter_and_columns():
    seed_db()
    c = make_client()
    r = c.get("/api/export/csv", params=WEEK)
    assert r.headers["content-type"].startswith("text/csv")
    assert "kiraje-week-2026-11-30.csv" in r.headers["content-disposition"]
    lines = r.text.splitlines()
    assert lines[0].startswith('﻿"Transaction ID"')  # utf-8-sig BOM (2 Dec contract change)
    assert len(lines[0].split(",")) == 12
    rows = lines[1:]
    assert len(rows) == 4  # 3 sales + 1 receipt expense, all in that week
    by_id = {row.split(",")[0].strip('"'): row for row in rows}
    assert "TX-2026-1201" in by_id and "TX-2026-1202" in by_id and "TX-2026-R-005" in by_id
    # paid order: zero balance; unpaid order: full balance
    assert ',"0.00",' in by_id["TX-2026-1201"]
    assert ',"58.00",' in by_id["TX-2026-1202"]

    # a week far away returns header only
    r2 = c.get("/api/export/csv", params={"weekStart": "2026-06-01"})
    assert len(r2.text.splitlines()) == 1

    # default = current week (2026-12-02 "today" falls in the seeded week or its
    # neighbours depending on run date); just assert it always returns valid CSV
    r3 = c.get("/api/export/csv")
    assert r3.text.startswith('﻿"Transaction ID"')


def test_pdf_weekly_valid_and_period_enforced():
    seed_db()
    c = make_client()
    r = c.get("/api/export/pdf", params={"period": "weekly", **WEEK})
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF") and len(r.content) > 1000  # real report, not the stub
    assert "kiraje-week-2026-11-30.pdf" in r.headers["content-disposition"]
    assert c.get("/api/export/pdf", params={"period": "monthly"}).status_code == 422
