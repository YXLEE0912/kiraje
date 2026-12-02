"""POST /api/ingest/receipt with ILMU mocked via dependency override. Real API is never called."""
from __future__ import annotations

import io

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from app.main import app
from app.services import ilmu_client as ic
from app.services.ilmu_client import IlmuQuotaError

# ---------------------------------------------------------------- helpers

def receipt_parse(**overrides) -> dict:
    base = {
        "storeName": "Kedai Bahan Kek Demo",
        "date": "30 Nov 2026",
        "category": "Ingredients",
        "lineItems": [
            {"rawName": "TEPUNG GANDUM 1KG", "key": "flour_g", "qty": 1000, "unit": "g", "amount": 8.5},
            {"rawName": "BUTTERCUP 250G", "key": "butter_g", "qty": 250, "unit": "g", "amount": 12.0},
        ],
        "printedTotal": 20.5,
    }
    base.update(overrides)
    return base


def png_bytes(width=1200, height=900, color=(120, 120, 120)) -> bytes:
    """A real decodable PNG so the thumbnail path runs."""
    img = Image.new("RGB", (width, height), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def post_receipt(client, image=None, mime="image/png", name="r.png"):
    return client.post("/api/ingest/receipt",
                       files={"image": (name, image or png_bytes(), mime)})


class FakeIlmu:
    """chat_json dispatches on the system prompt; ocr_text returns canned text."""

    def __init__(self, vision_result=None, ocr_result=None, ocr_text_=""):
        self.vision_result = vision_result
        self.ocr_result = ocr_result
        self.ocr_text_ = ocr_text_
        self.chat_calls: list[dict] = []

    def chat_json(self, system, user_text, images=None, model=None):
        self.chat_calls.append({"system": system, "user_text": user_text,
                                "images": images, "model": model})
        if system.startswith("You extract expense drafts") and images is not None:
            if isinstance(self.vision_result, Exception):
                raise self.vision_result
            return self.vision_result
        if isinstance(self.ocr_result, Exception):
            raise self.ocr_result
        return self.ocr_result

    def ocr_text(self, image_bytes, mime):
        return self.ocr_text_


@pytest.fixture
def override_ilmu():
    def _install(fake):
        app.dependency_overrides[ic.get_ilmu_client] = lambda: fake
        return fake
    yield _install
    from tests.conftest import _StubIlmu
    app.dependency_overrides[ic.get_ilmu_client] = lambda: _StubIlmu()


# ---------------------------------------------------------------- happy paths

def test_vision_success(client, override_ilmu):
    fake = FakeIlmu(vision_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["storeName"] == "Kedai Bahan Kek Demo"
    assert body["total"] == 20.5 and body["mathVerified"] is True and not body["needsReview"]
    # line items normalised to ingredient labels via the seeded ingredients table
    names = [li["name"] for li in body["lineItems"]]
    assert any("flour" in n.lower() or "tepung" in n.lower() for n in names)
    # thumbnail is a data URL, not the original bytes
    assert body["imageUrl"].startswith("data:image/jpeg;base64,")
    # vision model used, single call, no OCR fallback
    assert len(fake.chat_calls) == 1 and fake.chat_calls[0]["images"] is not None


def test_ocr_mode_direct(client, override_ilmu, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "receipt_mode", "ocr")
    fake = FakeIlmu(vision_result=receipt_parse(), ocr_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    # ocr path: first call has no images (text-only), second is the text-model parse
    assert fake.chat_calls[0]["images"] is None and len(fake.chat_calls) == 1


def test_vision_invalid_falls_back_to_ocr(client, override_ilmu):
    """Vision parse unusable (no line items) -> one automatic OCR retry succeeds."""
    fake = FakeIlmu(
        vision_result=receipt_parse(lineItems=[]),  # invalid: no items
        ocr_result=receipt_parse(),
        ocr_text_="TEPUNG GANDUM 1KG 8.50 BUTTERCUP 250G 12.00 TOTAL 20.50",
    )
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 20.5
    assert len(fake.chat_calls) == 2  # vision attempt + ocr retry
    assert fake.chat_calls[1]["images"] is None  # retry is text-only


def test_vision_bad_json_falls_back_to_ocr(client, override_ilmu):
    from app.services.ilmu_client import IlmuResponseError
    fake = FakeIlmu(
        vision_result=IlmuResponseError("model returned invalid JSON"),
        ocr_result=receipt_parse(),
    )
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    assert len(fake.chat_calls) == 2


# ---------------------------------------------------------------- Python checks

def test_sum_mismatch_flagged(client, override_ilmu):
    fake = FakeIlmu(vision_result=receipt_parse(printedTotal=25.0))  # lines sum 20.5
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert r.status_code == 200
    assert body["needsReview"] and body["mathVerified"] is False
    assert any("does not match printed total" in reason for reason in body["reviewReasons"])
    assert body["total"] == 20.5  # printed total never silently overwrites the computed sum


def test_missing_total_flagged(client, override_ilmu):
    fake = FakeIlmu(vision_result=receipt_parse(printedTotal=None))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("printed total missing" in reason for reason in body["reviewReasons"])


def test_missing_date_flagged(client, override_ilmu):
    fake = FakeIlmu(vision_result=receipt_parse(date=""))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("date missing" in reason for reason in body["reviewReasons"])


def test_unknown_ingredient_flagged(client, override_ilmu):
    from app.db import SessionLocal
    from app.models import StockItem as StockItemRow

    s = SessionLocal()
    s.merge(StockItemRow(id="jar-small", name="Jar Small", aliases=["Small", "S"],
                         estimated_cost=8.0, stock_qty=6.0, reorder_at=6.0))
    s.commit()
    s.close()
    try:
        fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
            {"rawName": "Small", "key": "jar-small", "qty": 10, "unit": "pcs", "amount": 80.0},
            {"rawName": "KOTAK 10 PCS", "key": "", "qty": 10, "unit": "pcs", "amount": 5.0},
        ], printedTotal=85.0))
        override_ilmu(fake)
        r = post_receipt(client)
        body = r.json()
        assert body["needsReview"]
        assert any("unknown ingredient" in reason for reason in body["reviewReasons"])
        assert body["lineItems"][1]["name"] == "KOTAK 10 PCS"  # raw name kept, no stockItemId
        assert body["lineItems"][1]["stockItemId"] is None
        assert body["lineItems"][0]["name"] == "Jar Small"  # matched -> normalised name
        assert body["lineItems"][0]["stockItemId"] == "jar-small"
        assert body["lineItems"][0]["quantity"] == 10 and body["lineItems"][0]["unitPrice"] == 8.0
    finally:  # restore the empty-table state other tests rely on
        s = SessionLocal()
        s.query(StockItemRow).filter(StockItemRow.id == "jar-small").delete()
        s.commit()
        s.close()


def test_empty_ingredients_table_no_crash(client, override_ilmu):
    """No ingredients in the DB: raw names kept, no unknown-ingredient flags."""
    fake = FakeIlmu(vision_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert r.status_code == 200 and not any("unknown ingredient" in x for x in body["reviewReasons"])
    assert body["lineItems"][0]["name"] == "TEPUNG GANDUM 1KG"  # raw name kept as-is


# ---------------------------------------------------------------- errors

def test_quota_error_503(client, override_ilmu):
    class Boom:
        def chat_json(self, *a, **k):
            raise IlmuQuotaError("quota")
        def ocr_text(self, *a, **k):
            return ""
    override_ilmu(Boom())
    r = post_receipt(client)
    assert r.status_code == 503 and r.json()["detail"] == "ilmu_quota_exhausted"


def test_both_paths_empty_422(client, override_ilmu):
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[]),
                    ocr_result=receipt_parse(lineItems=[]))
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 422 and r.json()["detail"] == "no_items_found"


# ---------------------------------------------------------------- thumbnails

def test_thumbnail_under_size_target(client, override_ilmu):
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client)
    import base64
    url = r.json()["imageUrl"]
    data = base64.b64decode(url.split(",", 1)[1])
    assert len(data) <= 25 * 1024
    img = Image.open(io.BytesIO(data))
    assert max(img.size) <= 800 and img.mode == "L"  # grayscale, capped long side


def test_thumbnail_large_noisy_image_compressed(client, override_ilmu):
    """A photo-like 3000x2000 image still lands under ~25 KB."""
    import random
    random.seed(7)
    big = Image.new("RGB", (3000, 2000))
    px = big.load()
    for x in range(0, 3000, 3):
        for y in range(0, 2000, 3):
            v = (x * 13 + y * 7) % 256
            px[x, y] = (v, (v + 40) % 256, (v + 90) % 256)
    buf = io.BytesIO()
    big.save(buf, format="PNG")
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client, image=buf.getvalue())
    assert r.status_code == 200, r.text
    import base64
    data = base64.b64decode(r.json()["imageUrl"].split(",", 1)[1])
    assert len(data) <= 25 * 1024


def test_unreadable_image_no_thumbnail_still_extracts(client, override_ilmu):
    """Bytes pass the signature check but Pillow can't decode: extraction continues."""
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client, image=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    assert r.status_code == 200, r.text
    assert r.json()["imageUrl"] in (None, "")


# ---------------------------------------------------------------- receipt id

def test_receipt_id_server_issued(client, override_ilmu):
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client)
    assert r.json()["receiptId"].startswith("#R-")  # server-issued format, not a client counter
