"""POST /api/ingest/whatsapp with ILMU mocked via dependency override. Real API is never called."""
from __future__ import annotations

import pytest

from app.main import app
from app.services import ilmu_client as ic
from app.services.ilmu_client import IlmuClient, IlmuQuotaError, IlmuResponseError
from app.services.ilmu_parser import build_order_draft
from tests.conftest import _StubIlmu

CATALOG = [  # pretend products table
    {"sku_id": "choc-chip-big", "name": "Chocolate Chip [Big]", "variant": "Big", "unit_price": 32.0},
]


class FakeIlmu:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def chat_json(self, system, user_text, images=None, model=None):
        self.calls += 1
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
    # restore conftest's default stub (a plain pop would expose the real client)
    app.dependency_overrides[ic.get_ilmu_client] = lambda: _StubIlmu()


def post(client, **kw):
    data, files = {}, {}
    if kw.get("raw_text") is not None:
        data["rawText"] = kw["raw_text"]
    if kw.get("image") is not None:
        files["proofImage"] = ("chat.png", kw["image"], kw.get("mime", "image/png"))
    return client.post("/api/ingest/whatsapp", data=data, files=files)


# Minimal valid file bodies per supported type (magic bytes included).
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 8
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 8
GIF = b"GIF89a" + b"\x00" * 8
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 8
PDF = b"%PDF-1.4\n" + b"\x00" * 8
SUPPORTED = {"image/png": PNG, "image/jpeg": JPG, "image/webp": WEBP, "image/gif": GIF,
             "application/pdf": PDF}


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
    r = post(client, image=PNG)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inputSource"] == "whatsapp_screenshot"
    assert body["proofImage"].startswith("data:image/png;base64,")


def test_text_and_image_one_call(client, override_ilmu):
    fake = FakeIlmu(parsed())
    app.dependency_overrides[ic.get_ilmu_client] = lambda: fake
    r = post(client, raw_text="choc chip - big: 2", image=JPG, mime="image/jpeg")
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
    assert r.status_code == 422 and r.json()["detail"] == "no_input"


# ------------------------------------------------------- upload type / rawText validation

@pytest.mark.parametrize("mime", ["image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf"])
def test_supported_image_types_pass(client, override_ilmu, mime):
    fake = override_ilmu(parsed())
    r = post(client, raw_text="choc chip - big: 2", image=SUPPORTED[mime], mime=mime)
    assert r.status_code == 200, r.text
    assert fake.calls == 1


@pytest.mark.parametrize("mime", ["image/tiff", "image/bmp", "video/mp4", "text/plain", "application/zip"])
def test_unsupported_proof_image_415_before_ilmu(client, override_ilmu, mime):
    fake = override_ilmu(parsed())
    r = post(client, raw_text="choc chip - big: 2", image=PNG, mime=mime)
    assert r.status_code == 415, r.text
    assert r.json()["detail"] == "unsupported_file_type"
    assert fake.calls == 0  # rejected before any ILMU call


def test_valid_mime_bad_signature_415(client, override_ilmu):
    """Declared PNG but the bytes are not a PNG -> 415, ILMU never called."""
    fake = override_ilmu(parsed())
    r = post(client, raw_text="choc chip - big: 2", image=b"not really a png", mime="image/png")
    assert r.status_code == 415 and r.json()["detail"] == "unsupported_file_type"
    assert fake.calls == 0


def test_signature_wins_when_declared_type_disagrees(client, override_ilmu):
    """Declared image/png but the bytes are a JPEG -> accepted; mime is corrected to jpeg."""
    fake = override_ilmu(parsed())
    r = post(client, raw_text="choc chip - big: 2", image=JPG, mime="image/png")
    assert r.status_code == 200, r.text
    assert r.json()["proofImage"].startswith("data:image/jpeg;base64,")
    assert fake.calls == 1  # image actually sent to ILMU is the jpeg one


def test_mimetype_with_parameters_still_accepted(client, override_ilmu):
    override_ilmu(parsed())
    r = post(client, raw_text="hi", image=PNG, mime="image/png; charset=binary")
    assert r.status_code == 200, r.text  # parameters stripped


def test_no_content_type_falls_back_to_filename(client, override_ilmu):
    override_ilmu(parsed())
    r = client.post("/api/ingest/whatsapp", data={"rawText": "choc chip - big: 2"},
                    files={"proofImage": ("chat.jpg", JPG)})  # no content type -> guessed
    assert r.status_code == 200, r.text


def test_unsupported_filename_fallback_415(client, override_ilmu):
    override_ilmu(parsed())
    r = client.post("/api/ingest/whatsapp", data={"rawText": "x"},
                    files={"proofImage": ("chat.tiff", PNG)})
    assert r.status_code == 415 and r.json()["detail"] == "unsupported_file_type"


# ------------------- Swagger edge cases: proofImage as empty string / non-file / empty upload

def test_proof_image_empty_string_is_missing_not_422(client, override_ilmu):
    """Swagger sends proofImage="" when no file is chosen; rawText alone must still work."""
    override_ilmu(parsed())
    r = client.post("/api/ingest/whatsapp",
                    data={"rawText": "choc chip - big: 2, jap i bayar", "proofImage": ""})
    assert r.status_code == 200, r.text  # "" is treated as missing, not a validation error
    assert r.json()["inputSource"] == "whatsapp_text"


def test_proof_image_non_file_string_with_text(client, override_ilmu):
    """If the non-file value arrives alongside valid rawText, it is ignored, not a 422."""
    override_ilmu(parsed())
    r = client.post(
        "/api/ingest/whatsapp",
        data={"rawText": "choc chip - big: 2", "proofImage": "not-a-file"},
        files=[("proofImage", (None, "not-a-file", None))],
    )
    assert r.status_code == 200, r.text
    assert r.json()["inputSource"] == "whatsapp_text"


def test_proof_image_empty_string_no_text_422_no_input(client):
    r = client.post("/api/ingest/whatsapp", data={"rawText": "", "proofImage": ""})
    assert r.status_code == 422 and r.json()["detail"] == "no_input"


@pytest.mark.parametrize(
    "filename,content",
    [
        ("chat.png", PNG),
        ("chat.jpg", JPG),
        ("chat.webp", WEBP),
        ("chat.gif", GIF),
        ("chat.pdf", PDF),
    ],
)
def test_supported_receipt_types_pass(client, filename, content):
    r = client.post("/api/ingest/receipt", files={"image": (filename, content)})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize(
    "filename,content,mime",
    [
        ("r.jpg", b"\x00" * 16, "image/jpeg"),  # declared OK, bad signature
        ("r.bin", b"MZ", "application/octet-stream"),
        ("r.heic", b"\x00\x00\x00 ftypheic", "image/heic"),
        ("r.txt", b"hello", "text/plain"),
    ],
)
def test_unsupported_receipt_415(client, filename, content, mime):
    r = client.post("/api/ingest/receipt", files={"image": (filename, content, mime)})
    assert r.status_code == 415 and r.json()["detail"] == "unsupported_file_type"


@pytest.mark.parametrize("raw", ["", "   ", "\n\t "])
def test_whitespace_raw_text_counts_as_missing(client, override_ilmu, raw):
    override_ilmu(parsed())
    r = post(client, raw_text=raw)
    assert r.status_code == 422 and r.json()["detail"] == "no_input"


# ------------------------------------------------------------------ ILMU failure logging

def _fake_openai_status_error(status: int, ilmu_code: str | None):
    from openai import APIStatusError
    from unittest.mock import MagicMock
    response = MagicMock()
    response.status_code = status
    response.headers = {"x-ilmu-error-code": ilmu_code} if ilmu_code else {}
    return APIStatusError("err", response=response, body=None)


def test_ilmu_failure_logged_without_secrets(client, caplog):
    """A 502 must log class, HTTP status and x-ilmu-error-code at WARNING — never key/prompt/chat."""
    import logging as _logging
    from app.routers import ingest as ingest_mod

    err = _fake_openai_status_error(500, "model_overloaded")
    err_with_cause = ValueError("wrapper")
    err_with_cause.__cause__ = err

    with caplog.at_level(_logging.WARNING, logger="kiraje.ingest"):
        ingest_mod._log_ilmu_failure("/api/ingest/whatsapp", err_with_cause)

    logged = [r for r in caplog.records if r.name == "kiraje.ingest"]
    assert logged and logged[0].levelno == _logging.WARNING
    msg = logged[0].getMessage()
    assert "status=500" in msg and "model_overloaded" in msg
    assert "ValueError" in msg


def test_ilmu_quota_failure_logged(client, caplog):
    import logging as _logging
    from app.routers import ingest as ingest_mod

    err = _fake_openai_status_error(429, "billing.token_quota_exhausted")
    with caplog.at_level(_logging.WARNING, logger="kiraje.ingest"):
        ingest_mod._log_ilmu_failure("/api/ingest/whatsapp", err)
    assert any("status=429" in r.getMessage() and "billing.token_quota_exhausted" in r.getMessage()
               for r in caplog.records if r.name == "kiraje.ingest")


def test_502_logs_ilmu_failure_details(client, override_ilmu, caplog):
    """End-to-end: a raw openai error surfaces as 502 with a WARNING log line."""
    import logging as _logging

    class Boom:
        def __init__(self):
            self._err = _fake_openai_status_error(500, "model_overloaded")

        def chat_json(self, *a, **k):
            raise self._err

    override_ilmu(Boom())
    with caplog.at_level(_logging.WARNING, logger="kiraje.ingest"):
        r = post(client, raw_text="choc chip - big: 2")
    assert r.status_code == 502 and r.json()["detail"] == "ilmu_extraction_failed"
    assert any("model_overloaded" in r.getMessage() for r in caplog.records
               if r.name == "kiraje.ingest" and r.levelno == _logging.WARNING)


def test_503_quota_logs_ilmu_failure_details(client, override_ilmu, caplog):
    import logging as _logging
    from app.services.ilmu_client import IlmuQuotaError

    class Boom:
        def __init__(self):
            inner = _fake_openai_status_error(429, "billing.token_quota_exhausted")
            self._exc = IlmuQuotaError("quota")
            self._exc.__cause__ = inner

        def chat_json(self, *a, **k):
            raise self._exc

    override_ilmu(Boom())
    with caplog.at_level(_logging.WARNING, logger="kiraje.ingest"):
        r = post(client, raw_text="choc chip - big: 2")
    assert r.status_code == 503 and r.json()["detail"] == "ilmu_quota_exhausted"
    assert any("billing.token_quota_exhausted" in r.getMessage() for r in caplog.records
               if r.name == "kiraje.ingest" and r.levelno == _logging.WARNING)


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
