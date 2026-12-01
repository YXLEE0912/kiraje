"""POST /api/ingest/whatsapp with ILMU mocked via dependency override. Real API is never called."""
from __future__ import annotations

import pytest

from app.main import app
from app.services import ilmu_client as ic
from app.services.ilmu_client import IlmuClient, IlmuQuotaError, IlmuResponseError
from app.services.ilmu_parser import build_order_draft

CATALOG = [  # pretend products table
    {"sku_id": "choc-chip-big", "name": "Chocolate Chip [Big]", "variant": "Big", "unit_price": 32.0},
]


class FakeIlmu:
    def __init__(self, result):
        self.result = result

    def chat_json(self, system, user_text, images=None, model=None):
        return self.result


def parsed(**overrides) -> dict:
    base = {
        "customer": "Customer B",
        "pickupSlot": "",
        "paymentStatus": "unpaid",
        "items": [{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]", "quantity": 2, "unitPrice": 32}],
        "cuePhrase": "jap i bayar",
    }
    base.update(overrides)
    return base


@pytest.fixture
def override_ilmu():
    def _install(result):
        fake = FakeIlmu(result) if isinstance(result, dict) else result
        app.dependency_overrides[ic.get_ilmu_client] = lambda: fake
        return fake
    yield _install
    app.dependency_overrides.pop(ic.get_ilmu_client, None)


def post(client, **kw):
    data, files = {}, {}
    if kw.get("raw_text") is not None:
        data["rawText"] = kw["raw_text"]
    if kw.get("image") is not None:
        files["proofImage"] = ("chat.png", kw["image"], "image/png")
    return client.post("/api/ingest/whatsapp", data=data, files=files)


def test_text_only(client, override_ilmu):
    override_ilmu(parsed())
    r = post(client, raw_text="choc chip - big: 2, jap i bayar")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inputSource"] == "whatsapp_text"
    assert body["proofImage"] is None
    assert body["items"][0]["lineTotal"] == 64.0  # Python-recomputed


def test_image_only(client, override_ilmu):
    override_ilmu(parsed())
    r = post(client, image=b"\x89PNG fake")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inputSource"] == "whatsapp_screenshot"
    assert body["proofImage"] == "data:image/png;base64,iVBORyBmYWtl"


def test_text_and_image_one_call(client, override_ilmu):
    fake = FakeIlmu(parsed())
    app.dependency_overrides[ic.get_ilmu_client] = lambda: fake
    r = post(client, raw_text="choc chip - big: 2", image=b"img")
    assert r.status_code == 200, r.text
    assert r.json()["inputSource"] == "whatsapp_text"
    app.dependency_overrides.pop(ic.get_ilmu_client, None)


def test_no_items_found_422(client, override_ilmu):
    override_ilmu(parsed(items=[]))
    r = post(client, raw_text="hi what time do you close?")
    assert r.status_code == 422 and r.json()["detail"] == "no_items_found"


def test_quota_error_503(client, override_ilmu):
    class Boom:
        def chat_json(self, *a, **k):
            raise IlmuQuotaError("quota")
    override_ilmu(Boom())
    r = post(client, raw_text="choc chip - big: 2")
    assert r.status_code == 503 and r.json()["detail"] == "ilmu_quota_exhausted"


def test_other_ilmu_failure_502(client, override_ilmu):
    class Boom:
        def chat_json(self, *a, **k):
            raise IlmuResponseError("bad json")
    override_ilmu(Boom())
    r = post(client, raw_text="choc chip - big: 2")
    assert r.status_code == 502 and "detail" in r.json()


def test_empty_input_422(client):
    r = client.post("/api/ingest/whatsapp")
    assert r.status_code == 422 and r.json()["detail"] == "empty_input"


# ------------------------------------------------------------------ parser unit tests (price precedence)

class P:  # minimal product-row stand-in
    def __init__(self, sku_id, name, variant, unit_price):
        self.sku_id, self.name, self.variant, self.unit_price = sku_id, name, variant, unit_price


CATALOG_ROWS = [P("choc-chip-big", "Chocolate Chip [Big]", "Big", 32.0)]


def test_quoted_price_wins_over_catalogue():
    d = build_order_draft(parsed(items=[{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]",
                                         "quantity": 1, "unitPrice": 28}]), "raw", "whatsapp_text", CATALOG_ROWS)
    assert d.items[0].unit_price == 28.0
    assert any("differs from catalogue" in r for r in d.review_reasons) and d.needs_review


def test_catalogue_price_when_none_quoted():
    d = build_order_draft(parsed(items=[{"skuId": "choc-chip-big", "name": "Chocolate Chip [Big]",
                                         "quantity": 1, "unitPrice": None}]), "raw", "whatsapp_text", CATALOG_ROWS)
    assert d.items[0].unit_price == 32.0 and not d.needs_review


def test_unknown_product_flagged():
    d = build_order_draft(parsed(items=[{"skuId": "", "name": "Mystery Cookie",
                                         "quantity": 1, "unitPrice": None}]), "raw", "whatsapp_text", CATALOG_ROWS)
    assert d.items[0].unit_price == 0.0
    assert any("unknown product" in r for r in d.review_reasons)
    assert any("price not found" in r for r in d.review_reasons)


def test_empty_products_table_no_crash():
    d = build_order_draft(parsed(), "raw", "whatsapp_text", [])
    assert d.items[0].unit_price == 32.0  # quoted price still honoured


def test_seller_total_mismatch_flagged():
    d = build_order_draft(parsed(), "total = RM80 total: rm80", "whatsapp_text", CATALOG_ROWS)
    assert any("does not match computed" in r for r in d.review_reasons)
    assert d.math_verified is False
    assert d.total == 64.0  # 2 x 32, Python-recomputed; stated 80 ignored
