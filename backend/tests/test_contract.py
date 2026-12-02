import json
from pathlib import Path

import pytest

from app import schemas as s

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_MODELS = {
    "whatsapp_draft_simple.json": s.OrderDraft,
    "whatsapp_draft_partial_paid.json": s.OrderDraft,
    "whatsapp_draft_needs_review.json": s.OrderDraft,
    "receipt_draft.json": s.ReceiptDraft,
    "csv_batch_preview.json": s.CsvBatchDraft,
}
EXPECTED_ROUTES = {
    ("GET", "/api/bootstrap"), ("GET", "/api/summary"),
    ("POST", "/api/ingest/whatsapp"), ("POST", "/api/ingest/receipt"), ("POST", "/api/ingest/csv"),
    ("POST", "/api/transactions"), ("PATCH", "/api/transactions/{tx_id}"),
    ("POST", "/api/assistant/query"), ("GET", "/api/export/csv"), ("GET", "/api/export/pdf"),
    ("GET", "/api/orders"), ("GET", "/api/receipts"), ("GET", "/health"),
}  # WhatsApp bot webhook is unspecified: intentionally absent.


@pytest.mark.parametrize("name", FIXTURE_MODELS)
def test_fixture_validates(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    model = FIXTURE_MODELS[name].model_validate(data)
    out = model.model_dump(by_alias=True, mode="json", exclude_none=True)
    # Fixture maths must agree with the server-side recomputation.
    if "total" in data:
        assert out["total"] == data["total"]
    for a, b in zip(data.get("rows", []), out.get("rows", [])):
        assert a["total"] == b["total"]


def test_all_contract_routes_registered(client):
    have = {(m.upper(), p) for p, ops in client.app.openapi()["paths"].items() for m in ops}
    assert EXPECTED_ROUTES <= have


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["db"] == "ok"
    assert body["version"] and "dbPath" in body and body["dbPath"]  # no secrets, path only
    assert body["ilmu"] in ("configured", "missing")  # state only, never the values


def test_startup_warns_when_ilmu_not_configured(caplog, monkeypatch):
    import logging

    from app import main as main_mod

    monkeypatch.setattr(main_mod.settings, "ilmu_api_key", "")
    monkeypatch.setattr(main_mod.settings, "ilmu_base_url", "")
    assert main_mod._ilmu_configured() is False
    from fastapi.testclient import TestClient
    with caplog.at_level(logging.WARNING, logger="kiraje.startup"):
        with TestClient(main_mod.app) as c:  # entering re-runs lifespan
            assert c.get("/health").json()["ilmu"] == "missing"
    assert any(r.levelno == logging.WARNING and "ILMU not configured" in r.getMessage()
               for r in caplog.records)
    # names only — the values are never logged
    assert "api_key" not in caplog.text.lower() or "ILMU_API_KEY" in caplog.text


def test_health_ilmu_configured_when_key_present(client, monkeypatch):
    from app import main as main_mod

    monkeypatch.setattr(main_mod.settings, "ilmu_api_key", "x")
    assert main_mod._ilmu_configured() is True
    assert client.get("/health").json()["ilmu"] == "configured"


def test_bootstrap_and_summary(client):
    body = client.get("/api/bootstrap").json()
    s.BootstrapResponse.model_validate(body)
    assert body["transactions"][1]["paidAt"] is None  # unset optionals are explicit nulls
    s.SummaryResponse.model_validate(client.get("/api/summary").json())


# ---------------------------------------------------------------- v2 (reseller model)

def test_summary_inventory_block(client):
    """v2: prep keeps the v1 shape with empty contents; inventory replaces it."""
    body = s.SummaryResponse.model_validate(client.get("/api/summary").json())
    inv = body.inventory
    # deprecated prep: v1 structure, empty lists, zero counts (current frontend must not crash)
    assert body.prep.model_dump(by_alias=True) == {
        "activeOrdersCount": 0, "bakeQueue": [], "shoppingList": [], "shoppingAlertsCount": 0}
    assert inv.bake_queue == [] and inv.shopping_list == []  # deprecated: empty lists
    ids = {si.stock_item_id for si in inv.stock_items}
    assert {"jar-small", "jar-medium", "jar-large", "soft-cookie", "dubai-chewy"} == ids
    # supplier bills by size: Medium RM18 buy price, matches the reseller example
    med = next(si for si in inv.stock_items if si.stock_item_id == "jar-medium")
    assert med.estimated_cost == 18.0 and med.low_stock  # qty 2 <= reorderAt 4
    # totalStockValue = sum(stockQty * estimatedCost)
    assert inv.total_stock_value == round(
        sum(si.stock_qty * si.estimated_cost for si in inv.stock_items), 2)
    assert all(si.low_stock for si in inv.low_stock)
    # margins per product: unitPrice - stock item's estimatedCost
    marg = next(m for m in body.margins if m.sku_id == "choc-chip-med")
    assert marg.estimated_cost == 18.0 and marg.stock_item_id == "jar-medium"
    assert marg.gross_profit == round(marg.unit_price - 18.0, 2)


def test_bootstrap_stock_items_and_catalog(client):
    """v2: bootstrap exposes stockItems; products point at them; pantryMeta is empty."""
    body = client.get("/api/bootstrap").json()
    assert body["pantryMeta"] == {}  # deprecated: always empty
    stock = {si["stockItemId"]: si for si in body["stockItems"]}
    assert "jar-medium" in stock and stock["jar-medium"]["estimatedCost"] == 18.0
    assert stock["jar-large"]["aliases"] and "Big" in stock["jar-large"]["aliases"]  # Large = Big
    for sku in body["cookieCatalog"]:
        assert sku["stockItemId"] in stock  # every product resells a stock item
        assert sku["ingredients"] == {}  # deprecated: always empty


def test_receipt_draft_v2_line_fields(client):
    """v2: receipt lines carry stockItemId/quantity/unitPrice; category gains Inventory."""
    data = json.loads((FIXTURES / "receipt_draft.json").read_text(encoding="utf-8"))
    d = s.ReceiptDraft.model_validate(data)
    li = d.line_items[1]  # "Medium" line
    assert li.stock_item_id == "jar-medium" and li.quantity == 6 and li.unit_price == 18.0
    assert d.receipt_no == "INV-2026-11-0842"
    assert d.category == "Inventory"
    assert d.total == 389.0  # sum(amount) recomputed


def test_expense_category_inventory_default():
    """v2: 'Inventory' is a valid category (the default for supplier receipts)."""
    assert s.ReceiptDraft.model_validate(json.loads(
        (FIXTURES / "receipt_draft.json").read_text(encoding="utf-8"))).category == "Inventory"


def test_ingest_whatsapp(client):
    r = client.post("/api/ingest/whatsapp", data={"rawText": "choc chip - big: 2, jap i bayar"})
    assert r.status_code == 200
    s.OrderDraft.model_validate(r.json())
    r = client.post("/api/ingest/whatsapp", files={"proofImage": ("x.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")})
    assert s.OrderDraft.model_validate(r.json()).input_source == "whatsapp_screenshot"
    assert client.post("/api/ingest/whatsapp").status_code == 422
    # declared type supported but signature is not -> 415
    r = client.post("/api/ingest/whatsapp", files={"proofImage": ("x.jpg", b"not a jpeg", "image/jpeg")})
    assert r.status_code == 415 and r.json()["detail"] == "unsupported_file_type"


def test_ingest_receipt_and_csv(client):
    r = client.post("/api/ingest/receipt", files={"image": ("r.jpg", b"\xff\xd8\xff\xe0", "image/jpeg")})
    s.ReceiptDraft.model_validate(r.json())
    r = client.post("/api/ingest/receipt", files={"image": ("r.jpg", b"not a jpeg", "image/jpeg")})
    assert r.status_code == 415 and r.json()["detail"] == "unsupported_file_type"
    r = client.post("/api/ingest/csv", files={"file": ("orders.csv", b"a,b\n1,2", "text/csv")})
    assert s.CsvBatchDraft.model_validate(r.json()).file_name == "orders.csv"


def test_save_transactions(client):
    order = json.loads((FIXTURES / "whatsapp_draft_simple.json").read_text(encoding="utf-8"))
    receipt = json.loads((FIXTURES / "receipt_draft.json").read_text(encoding="utf-8"))
    csv_rows = json.loads((FIXTURES / "csv_batch_preview.json").read_text(encoding="utf-8"))["rows"]
    csv_rows[1]["included"] = False
    for body, n in [({"kind": "order", "draft": order}, 1), ({"kind": "receipt", "draft": receipt}, 1),
                    ({"kind": "csv_batch", "rows": csv_rows}, 1)]:
        r = client.post("/api/transactions", json=body)
        assert r.status_code == 201, r.text
        txs = s.SaveTransactionsResponse.model_validate(r.json()).transactions
        assert len(txs) == n and txs[0].id
    assert client.post("/api/transactions", json={"kind": "nope"}).status_code == 422


def test_patch_transaction(client):
    # save a real order first (stub-era fixed ids no longer exist now that
    # transactions.py writes to the DB), then mark paid / undo on it
    order = json.loads((FIXTURES / "whatsapp_draft_simple.json").read_text(encoding="utf-8"))
    saved = s.SaveTransactionsResponse.model_validate(
        client.post("/api/transactions", json={"kind": "order", "draft": order}).json()).transactions
    tx_id = saved[0].id

    r = client.patch(f"/api/transactions/{tx_id}", json={"paymentStatus": "paid"})
    tx = s.Transaction.model_validate(r.json())
    assert tx.payment_status == "paid" and tx.paid_amount == tx.total_amount
    r = client.patch(f"/api/transactions/{tx_id}", json={"paymentStatus": "unpaid", "paidAmount": 0})
    assert s.Transaction.model_validate(r.json()).paid_amount == 0
    assert client.patch("/api/transactions/NOPE", json={}).status_code == 404


def test_assistant(client):
    for lang in ("en", "bm", "zh"):
        r = client.post("/api/assistant/query", json={"question": "who has not paid?", "language": lang})
        assert s.AssistantAnswer.model_validate(r.json()).text
    assert client.post("/api/assistant/query", json={"question": ""}).status_code == 422


def test_exports(client):
    r = client.get("/api/export/csv")
    assert r.headers["content-type"].startswith("text/csv")
    # 2 Dec contract change (A approved): export writes utf-8-sig BOM for Excel
    assert r.text.startswith("\ufeff\"Transaction ID\"")
    assert len(r.text.splitlines()[0].split(",")) == 12
    r = client.get("/api/export/pdf?period=weekly")
    assert r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert client.get("/api/export/pdf?period=monthly").status_code == 422


def test_cors(client):
    r = client.options("/api/bootstrap", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
