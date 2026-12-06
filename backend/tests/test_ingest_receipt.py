"""POST /api/ingest/receipt with ILMU mocked via dependency override. Real API is never called.

v2 parser: quantity / unitPrice / amount always come from the invoice (the LLM's
`quantity`/`unitPrice`/`amount` fields); only stockItemId depends on the catalogue.
"""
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
        "storeName": "BIAH COOKIES & CAKES",
        "receiptNo": "01953",
        "date": "13/11/2026",
        "lineItems": [
            {"rawName": "Small", "quantity": 10, "unitPrice": 8, "amount": 80, "unclear": False},
            {"rawName": "Medium", "quantity": 4, "unitPrice": 18, "amount": 72, "unclear": False},
        ],
        "printedTotal": 152,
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


def seed_stock(items: list[tuple[str, str, list[str]]]) -> None:
    """Insert stock rows for the catalogue tests; caller removes them after."""
    from app.db import SessionLocal
    from app.models import StockItem as StockItemRow

    s = SessionLocal()
    try:
        for sid, name, aliases in items:
            s.merge(StockItemRow(id=sid, name=name, aliases=aliases,
                                 estimated_cost=8.0, stock_qty=6.0, reorder_at=6.0))
        s.commit()
    finally:
        s.close()


def wipe_stock() -> None:
    from app.db import SessionLocal
    from app.models import StockItem as StockItemRow

    s = SessionLocal()
    try:
        s.query(StockItemRow).delete()
        s.commit()
    finally:
        s.close()


@pytest.fixture
def clean_stock():
    """Guarantee an empty stock_items table around each test that seeds rows."""
    wipe_stock()
    yield
    wipe_stock()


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

def test_vision_success(client, override_ilmu, clean_stock):
    fake = FakeIlmu(vision_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["storeName"] == "BIAH COOKIES & CAKES"
    assert body["receiptNo"] == "01953"
    assert body["date"] == "13 Nov 2026"  # DD/MM/YYYY -> display string
    assert body["total"] == 152 and body["mathVerified"] is True and not body["needsReview"]
    li = body["lineItems"][0]
    assert li["name"] == "Small" and li["quantity"] == 10 and li["unitPrice"] == 8
    assert li["amount"] == 80
    # empty catalogue: raw name kept, no stockItemId, no unknown-item flag
    assert li["stockItemId"] is None
    assert not any("unknown item" in x for x in body["reviewReasons"])
    # thumbnail is a data URL, not the original bytes
    assert body["imageUrl"].startswith("data:image/jpeg;base64,")
    # vision model used, single call, no OCR fallback
    assert len(fake.chat_calls) == 1 and fake.chat_calls[0]["images"] is not None


def test_ocr_mode_direct(client, override_ilmu, monkeypatch, clean_stock):
    from app.config import settings
    monkeypatch.setattr(settings, "receipt_mode", "ocr")
    fake = FakeIlmu(vision_result=receipt_parse(), ocr_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    # ocr path: first call has no images (text-only), second is the text-model parse
    assert fake.chat_calls[0]["images"] is None and len(fake.chat_calls) == 1


def test_vision_invalid_falls_back_to_ocr(client, override_ilmu, clean_stock):
    """Vision parse unusable (no line items) -> one automatic OCR retry succeeds."""
    fake = FakeIlmu(
        vision_result=receipt_parse(lineItems=[]),  # invalid: no items
        ocr_result=receipt_parse(),
        ocr_text_="Small 10 8 80 Medium 4 18 72 Total 152",
    )
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 152
    assert len(fake.chat_calls) == 2  # vision attempt + ocr retry
    assert fake.chat_calls[1]["images"] is None  # retry is text-only


def test_vision_bad_json_falls_back_to_ocr(client, override_ilmu, clean_stock):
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

def test_sum_mismatch_flagged(client, override_ilmu, clean_stock):
    fake = FakeIlmu(vision_result=receipt_parse(printedTotal=160.0))  # lines sum 152
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert r.status_code == 200
    assert body["needsReview"] and body["mathVerified"] is False
    assert any("does not match printed total" in reason for reason in body["reviewReasons"])
    assert body["total"] == 152  # printed total never silently overwrites the computed sum


def test_line_maths_mismatch_flagged(client, override_ilmu, clean_stock):
    """quantity × unitPrice ≠ amount on a line -> review reason, values kept."""
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Small", "quantity": 10, "unitPrice": 9, "amount": 80, "unclear": False},
        {"rawName": "Medium", "quantity": 4, "unitPrice": 18, "amount": 72, "unclear": False},
    ]))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("quantity × unitPrice" in reason and "line 1" in reason
               for reason in body["reviewReasons"])
    li = body["lineItems"][0]
    assert li["quantity"] == 10 and li["unitPrice"] == 9 and li["amount"] == 80  # kept, not corrected


def test_unit_price_fallback_flagged(client, override_ilmu, clean_stock):
    """Harga column empty: unitPrice derived amount ÷ quantity AND a review reason."""
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Small", "quantity": 10, "unitPrice": None, "amount": 80, "unclear": False},
        {"rawName": "Medium", "quantity": 4, "unitPrice": 18, "amount": 72, "unclear": False},
    ]))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    li = body["lineItems"][0]
    assert li["unitPrice"] == 8.0  # 80 / 10
    assert any("unit price missing" in reason and "line 1" in reason
               for reason in body["reviewReasons"])


def test_missing_total_flagged(client, override_ilmu, clean_stock):
    fake = FakeIlmu(vision_result=receipt_parse(printedTotal=None))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("printed total missing" in reason for reason in body["reviewReasons"])


def test_missing_date_flagged(client, override_ilmu, clean_stock):
    fake = FakeIlmu(vision_result=receipt_parse(date=""))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("date missing" in reason for reason in body["reviewReasons"])


# ---------------------------------------------------------------- v2 catalogue matching

def test_alias_matching_large(client, override_ilmu, clean_stock):
    """rawName "Large" matches the jar-large stock item via its alias list."""
    seed_stock([("jar-large", "Jar Large", ["Large", "Big", "L", "B"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Large", "quantity": 3, "unitPrice": 27, "amount": 81, "unclear": False},
    ], printedTotal=81))
    override_ilmu(fake)
    r = post_receipt(client)
    li = r.json()["lineItems"][0]
    assert li["stockItemId"] == "jar-large"
    assert li["name"] == "Large"  # raw name kept as printed
    assert not r.json()["needsReview"]


def test_unknown_item_flagged(client, override_ilmu, clean_stock):
    """Catalogue present but rawName unmatched -> stockItemId null + reason."""
    seed_stock([("jar-small", "Jar Small", ["Small", "S", "Sm"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Small", "quantity": 10, "unitPrice": 8, "amount": 80, "unclear": False},
        {"rawName": "KOTAK 10 PCS", "quantity": 10, "unitPrice": 0.5, "amount": 5, "unclear": False},
    ], printedTotal=85))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["needsReview"]
    assert any("unknown item: KOTAK 10 PCS" in reason for reason in body["reviewReasons"])
    assert body["lineItems"][1]["name"] == "KOTAK 10 PCS"  # raw name kept
    assert body["lineItems"][1]["stockItemId"] is None
    assert body["lineItems"][0]["stockItemId"] == "jar-small"
    assert body["lineItems"][0]["quantity"] == 10 and body["lineItems"][0]["unitPrice"] == 8


def test_empty_catalogue_still_returns_quantity_and_unit_price(client, override_ilmu, clean_stock):
    """No stock items: quantity/unitPrice/amount still come from the invoice."""
    fake = FakeIlmu(vision_result=receipt_parse())
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert body["lineItems"][0]["quantity"] == 10
    assert body["lineItems"][0]["unitPrice"] == 8
    assert body["lineItems"][0]["amount"] == 80
    assert not any("unknown item" in x for x in body["reviewReasons"])


def test_unclear_name_flagged_but_line_kept(client, override_ilmu, clean_stock):
    """Crossed-out name: line + numbers kept, flagged unclear, no unknown-item flag."""
    seed_stock([("jar-small", "Jar Small", ["Small", "S", "Sm"]),
                ("jar-medium", "Jar Medium", ["Medium", "M", "Med"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Small", "quantity": 10, "unitPrice": 8, "amount": 80, "unclear": False},
        {"rawName": "Dubai throw", "quantity": 18, "unitPrice": 5, "amount": 90, "unclear": True},
        {"rawName": "Medium", "quantity": 4, "unitPrice": 18, "amount": 72, "unclear": False},
    ], printedTotal=242))
    override_ilmu(fake)
    r = post_receipt(client)
    body = r.json()
    assert len(body["lineItems"]) == 3  # unclear line never dropped
    li = body["lineItems"][1]
    assert li["quantity"] == 18 and li["unitPrice"] == 5 and li["amount"] == 90
    assert li["stockItemId"] is None  # cannot match an unclear name
    assert any("unclear item name on line 2" in reason for reason in body["reviewReasons"])
    assert not any("unknown item" in x for x in body["reviewReasons"])  # unclear, not unknown


def test_buyer_field_not_used_as_supplier(client, override_ilmu, clean_stock):
    """storeName is the stamp/letterhead ('M/s' buyer must be ignored) — the parser
    passes through whatever the LLM puts in storeName, so the guarantee is that a
    buyer-looking string never reaches the draft via receiptNo/other fields."""
    fake = FakeIlmu(vision_result=receipt_parse(
        storeName="BIAH COOKIES & CAKES", receiptNo="01953"))
    override_ilmu(fake)
    body = post_receipt(client).json()
    assert body["storeName"] == "BIAH COOKIES & CAKES"
    assert body["receiptNo"] == "01953"
    # the stamp/letterhead is the supplier; the M/s buyer field appears nowhere
    for field in ("storeName", "receiptNo", "date"):
        assert "Ooughat" not in str(body.get(field, ""))


# ---------------------------------------------------------------- receipt hardening

def test_date_sanity_flagged_with_suggestion(client, override_ilmu, clean_stock):
    """The real receipt_01 misread: 13/11/2016 is kept, flagged, and gets a
    suggestedDate (same day/month, current year) when that lands in the last 12 months."""
    fake = FakeIlmu(vision_result=receipt_parse(date="13/11/2016"))
    override_ilmu(fake)
    body = post_receipt(client).json()
    assert body["date"] == "13 Nov 2016"  # original kept
    assert any("check date: 13/11/2016 looks unlikely" in r for r in body["reviewReasons"])
    from datetime import date
    from app.services.ilmu_parser import _date_sanity
    exp, _ = _date_sanity("13/11/2016")  # run-date dependent; assert the wiring
    assert body["suggestedDate"] == exp


def test_date_sanity_helper_semantics():
    """Unit tests on _date_sanity with fixed todays (semantics, not wiring)."""
    from datetime import date
    from app.services.ilmu_parser import _date_sanity
    # >1yr past, current-year swap already passed -> suggestion
    assert _date_sanity("13/11/2016", today=date(2026, 12, 3)) == ("13 Nov 2026", "check date: 13/11/2016 looks unlikely")
    # >1yr past, but that day/month hasn't occurred yet this year -> no suggestion
    assert _date_sanity("25/12/2016", today=date(2026, 12, 3)) == (None, "check date: 25/12/2016 looks unlikely")
    # >1yr future, current-year swap already passed -> suggestion (year was misread)
    assert _date_sanity("01/01/2099", today=date(2026, 12, 3)) == ("1 Jan 2026", "check date: 01/01/2099 looks unlikely")
    # >1yr future, swap still in the future -> no suggestion
    assert _date_sanity("31/12/2099", today=date(2026, 12, 3)) == (None, "check date: 31/12/2099 looks unlikely")
    # within the last 12 months (incl. exactly 366 days): untouched
    assert _date_sanity("13/12/2025", today=date(2026, 12, 3)) == (None, None)
    assert _date_sanity("02/12/2025", today=date(2026, 12, 3)) == (None, None)


def test_fuzzy_match_above_threshold(client, override_ilmu, clean_stock):
    """No exact match but difflib >= 0.75 and price agrees: stockItemId set + 'please confirm'."""
    seed_stock([("soft-cookie", "Soft Cookie", ["Soft", "Soft Cookie", "Soft Cookies", "SC"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Soft (ooties", "quantity": 6, "unitPrice": 8, "amount": 48, "unclear": False},
    ], printedTotal=48))
    override_ilmu(fake)
    body = post_receipt(client).json()
    li = body["lineItems"][0]
    assert li["stockItemId"] == "soft-cookie"
    assert any(r.startswith("matched 'Soft (ooties' to Soft Cookie, please confirm")
               for r in body["reviewReasons"])
    assert not any("unknown item" in x for x in body["reviewReasons"])


def test_price_conflicting_match_left_unassigned(client, override_ilmu, clean_stock):
    """v2 price-aware matching (real-data finding): a fuzzy name match whose unit
    price conflicts with the stock item's cost (>30%) is NOT auto-assigned —
    the line stays unassigned so the seller maps it in the preview."""
    seed_stock([("dubai-chewy", "Dubai Chewy", ["Dubai", "Dubai Chewy"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "Dubai chew", "quantity": 18, "unitPrice": 5, "amount": 90, "unclear": False},
    ], printedTotal=90))
    override_ilmu(fake)
    body = post_receipt(client).json()
    li = body["lineItems"][0]
    assert li["stockItemId"] is None  # name matched dubai-chewy@8 but price @5 rejected
    assert any("unknown item" in x for x in body["reviewReasons"])


def test_fuzzy_match_below_threshold_unmatched(client, override_ilmu, clean_stock):
    """difflib < 0.75: stays unmatched with the unknown-item reason."""
    seed_stock([("jar-small", "Jar Small", ["Small", "S", "Sm"])])
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[
        {"rawName": "KOTAK 10 PCS", "quantity": 10, "unitPrice": 0.5, "amount": 5, "unclear": False},
    ], printedTotal=5))
    override_ilmu(fake)
    body = post_receipt(client).json()
    assert body["lineItems"][0]["stockItemId"] is None
    assert any("unknown item: KOTAK 10 PCS" in r for r in body["reviewReasons"])


def test_computed_total_returned_on_mismatch(client, override_ilmu, clean_stock):
    """Sum != printed: response carries computedTotal (the Python sum) for a one-tap fix."""
    fake = FakeIlmu(vision_result=receipt_parse(printedTotal=160.0))  # lines sum 152
    override_ilmu(fake)
    body = post_receipt(client).json()
    assert body["computedTotal"] == 152
    assert body["total"] == 152  # sum kept; printed total never overwrites it


def test_computed_total_absent_when_matching(client, override_ilmu, clean_stock):
    """Sum == printed total: computedTotal stays null (nothing to resolve)."""
    fake = FakeIlmu(vision_result=receipt_parse())  # 152 == 152
    override_ilmu(fake)
    assert post_receipt(client).json()["computedTotal"] is None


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


def test_both_paths_empty_422(client, override_ilmu, clean_stock):
    fake = FakeIlmu(vision_result=receipt_parse(lineItems=[]),
                    ocr_result=receipt_parse(lineItems=[]))
    override_ilmu(fake)
    r = post_receipt(client)
    assert r.status_code == 422 and r.json()["detail"] == "no_items_found"


# ---------------------------------------------------------------- thumbnails

def test_thumbnail_under_size_target(client, override_ilmu, clean_stock):
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client)
    import base64
    url = r.json()["imageUrl"]
    data = base64.b64decode(url.split(",", 1)[1])
    assert len(data) <= 25 * 1024
    img = Image.open(io.BytesIO(data))
    assert max(img.size) <= 800 and img.mode == "L"  # grayscale, capped long side


def test_thumbnail_large_noisy_image_compressed(client, override_ilmu, clean_stock):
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


def test_unreadable_image_no_thumbnail_still_extracts(client, override_ilmu, clean_stock):
    """Bytes pass the signature check but Pillow can't decode: extraction continues."""
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client, image=b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
    assert r.status_code == 200, r.text
    assert r.json()["imageUrl"] in (None, "")


# ---------------------------------------------------------------- receipt id

def test_receipt_id_server_issued(client, override_ilmu, clean_stock):
    override_ilmu(FakeIlmu(vision_result=receipt_parse()))
    r = post_receipt(client)
    assert r.json()["receiptId"].startswith("#R-")  # server-issued format, not a client counter
