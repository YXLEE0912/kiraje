"""POST /api/assistant/query — grounded answers with ILMU mocked. Real API never called.

Facts are seeded from seed_data.demo.json. Hand-calculated (period = week of the
demo dates, 2026-12-01 is a Tuesday; today is monkeypatched to 2026-12-04):
  collected 18.00, unpaid Customer B 58.00 + Customer C 36.00 = 94.00 (2 customers),
  expenses 389.00, cash after expenses 18 - 389 = -371.00, 3 sales,
  low stock jar-small + jar-medium, total stock value 363.00.
"""
from __future__ import annotations

from datetime import date

import pytest

from app.db import init_db, SessionLocal
from app.main import app
from app.models import (Product, Receipt, ReceiptItem, SellerProfile, StockItem,
                        Transaction as TxRow, TransactionItem)
from app.services import ilmu_client as ic
from seed import seed as run_seed, DEMO_FILE
from tests.conftest import _StubIlmu


class FakeIlmu:
    def __init__(self, result):
        self.result = result

    def chat_json(self, system, user_text, images=None, model=None):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture(autouse=True)
def seeded():
    init_db()
    with SessionLocal() as db:
        for m in (TransactionItem, TxRow, ReceiptItem, Receipt, Product, StockItem, SellerProfile):
            db.query(m).delete()
        run_seed(db, DEMO_FILE)
        db.commit()
    yield
    with SessionLocal() as db:
        for m in (TransactionItem, TxRow, ReceiptItem, Receipt, Product, StockItem, SellerProfile):
            db.query(m).delete()
        db.commit()


@pytest.fixture
def ilmu():
    def _install(result):
        fake = FakeIlmu(result)
        app.dependency_overrides[ic.get_ilmu_client] = lambda: fake
        return fake
    yield _install
    app.dependency_overrides[ic.get_ilmu_client] = lambda: _StubIlmu()


def _freeze_today(mp, d=date(2026, 12, 4)):
    import app.services.assistant_facts as af
    class _D(date):
        @classmethod
        def today(cls):
            return d
    mp.setattr(af, "date", _D)


def ask(client, question, language="en"):
    with pytest.MonkeyPatch.context() as mp:
        _freeze_today(mp)
        return client.post("/api/assistant/query",
                           json={"question": question, "language": language}).json()


def test_unpaid_question_bm(client, ilmu):
    ilmu({"answer": "Ada 2 pelanggan belum bayar: Customer B RM58.00 (3 hari) dan Customer C RM36.00 (3 hari). Jumlah RM94.00.", "usedFacts": ["unpaid"]})
    r = ask(client, "Siapa belum bayar?", "bm")
    assert "Customer B" in r["text"] and "RM94.00" in r["text"]
    assert r["fallbackReason"] is None and r["includeDisclaimer"] is False


def test_sales_question_zh(client, ilmu):
    ilmu({"answer": "这个星期共收到 RM18.00，还有 RM94.00 未收。共 3 张订单。", "usedFacts": ["moneyCollected"]})
    r = ask(client, "这个星期卖了多少钱？", "zh")
    assert "RM18.00" in r["text"]


def test_low_stock_english(client, ilmu):
    ilmu({"answer": "Jar Small and Jar Medium are low on stock.", "usedFacts": ["lowStock"]})
    r = ask(client, "Which items are low on stock?")
    assert "Jar Small" in r["text"]


def test_out_of_scope_loan_declined(client, ilmu):
    r = ask(client, "Can I apply for TEKUN loan?")
    assert r["includeDisclaimer"] is True
    assert r["citations"] and r["citations"][0]["label"] == "TEKUN Nasional"
    assert "loan" in r["text"].lower() or "TEKUN" in r["text"]


def test_invented_number_rejected(client, ilmu):
    ilmu({"answer": "You collected RM999.00 this week.", "usedFacts": ["moneyCollected"]})
    r = ask(client, "How much did I collect?")
    # RM999.00 is not in the facts -> template answer with the real numbers
    assert "RM999" not in r["text"]
    assert "RM18.00" in r["text"] and "RM94.00" in r["text"]


def test_ilmu_failure_template_fallback(client, ilmu):
    ilmu(RuntimeError("connection refused"))
    r = ask(client, "How much profit this week?")
    assert "RM18.00" in r["text"] and r["fallbackReason"] == "ilmu_unavailable"


def test_empty_database(client, ilmu):
    with SessionLocal() as db:
        for m in (TransactionItem, TxRow, ReceiptItem, Receipt, Product, StockItem, SellerProfile):
            db.query(m).delete()
        db.commit()
    ilmu({"answer": "There are no transactions recorded this week, so I have no numbers to report.", "usedFacts": ["orderCount"]})
    r = ask(client, "How much did I sell this week?")
    assert "no transactions" in r["text"]
