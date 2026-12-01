# OWNER: Person A
import logging
import mimetypes
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as BaseUploadFile

from app.db import get_db
from app.models import Ingredient, Product, Receipt
from app.schemas import OrderDraft, ReceiptDraft
from app.services.ilmu_client import IlmuQuotaError, get_ilmu_client
from app.services.ilmu_parser import IlmuNoItems, extract_order, extract_receipt
from app.services.thumbnail import receipt_thumbnail

logger = logging.getLogger("kiraje.ingest")

router = APIRouter(prefix="/api/ingest")

SUPPORTED_UPLOAD_MIME = {"image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf"}

_EXT_MIME = {"webp": "image/webp"}  # py3.12 mimetypes misses .webp


def _is_upload(value: object) -> bool:
    # Form-file parts arrive as starlette's UploadFile, not fastapi's subclass.
    return isinstance(value, BaseUploadFile)

_SIGNATURES = (  # magic bytes -> mime
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"GIF87a", "image/gif"),
    (b"GIF89a", "image/gif"),
    (b"RIFF", "image/webp"),  # plus b"WEBP" at offset 8
    (b"%PDF-", "application/pdf"),
)


def _signature_mime(data: bytes) -> str | None:
    for prefix, mime in _SIGNATURES:
        if data.startswith(prefix):
            if mime == "image/webp" and data[8:12] != b"WEBP":
                continue
            return mime
    return None


def _declared_mime(upload: BaseUploadFile) -> str:
    """Content type as declared (filename extension as fallback when absent or generic).
    python-multipart/httpx fill in application/octet-stream when the client (or the
    sender's own mimetypes registry, which may not know .webp) supplied nothing."""
    mime = (upload.content_type or "").split(";")[0].strip().lower()
    if mime in ("", "application/octet-stream") and upload.filename:
        ext = upload.filename.rsplit(".", 1)[-1].lower()
        mime = _EXT_MIME.get(ext) or mimetypes.guess_type(upload.filename)[0] or ""
    return mime


async def _read_image(upload: BaseUploadFile) -> tuple[bytes, str]:
    """415 unless BOTH the declared type and the file signature are supported.
    Returns (bytes, mime) — the mime comes from the signature, which is more
    trustworthy than the client's declaration when they disagree."""
    declared = _declared_mime(upload)
    if declared not in SUPPORTED_UPLOAD_MIME:
        raise HTTPException(415, "unsupported_file_type")
    data = await upload.read()
    await upload.close()
    actual = _signature_mime(data)
    if actual is None:
        raise HTTPException(415, "unsupported_file_type")
    return data, actual


def _log_ilmu_failure(route: str, exc: Exception) -> None:
    """Log error class, HTTP status and ILMU error code only — never key, prompt or chat content."""
    status = code = None
    seen: set[int] = set()
    e: BaseException | None = exc
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        status = status or getattr(e, "status_code", None)
        resp = getattr(e, "response", None)
        if resp is not None:
            status = status or getattr(resp, "status_code", None)
            headers = getattr(resp, "headers", None)
            if code is None and headers is not None and hasattr(headers, "get"):
                code = headers.get("x-ilmu-error-code")
        e = e.__cause__
    logger.warning(
        "ILMU call failed route=%s class=%s status=%s ilmu_error_code=%s",
        route, type(exc).__name__, status, code,
    )


@router.post("/whatsapp", response_model=OrderDraft)
async def ingest_whatsapp(
    raw_text: Annotated[str | None, Form(alias="rawText")] = None,
    # str in the union: Swagger sends an empty string or a non-file value for proofImage;
    # both count as missing (FastAPI already maps ""/no-selection to None).
    proof_image: Annotated[UploadFile | str | None, File(alias="proofImage")] = None,
    ilmu=Depends(get_ilmu_client),
    db: Session = Depends(get_db),
):
    text = (raw_text or "").strip()  # rawText that is empty/whitespace counts as missing
    image_bytes: bytes | None = None
    mime: str | None = None
    if _is_upload(proof_image):
        image_bytes, mime = await _read_image(proof_image)  # 415 before any ILMU call
    if not text and not image_bytes:
        raise HTTPException(422, "no_input")

    if text and image_bytes:
        input_source = "whatsapp_text"  # both present: one call, text + image together
        images = [(image_bytes, mime)]
    elif image_bytes:
        input_source = "whatsapp_screenshot"
        images = [(image_bytes, mime)]
    else:
        input_source = "whatsapp_text"
        images = None

    products: list = []
    try:
        products = list(db.query(Product).all())
    except Exception:  # empty/unseeded products table must not break extraction
        products = []
    try:
        draft = extract_order(ilmu, text, images=images, products=products, input_source=input_source)
    except IlmuQuotaError as exc:
        _log_ilmu_failure("/api/ingest/whatsapp", exc)
        raise HTTPException(503, "ilmu_quota_exhausted") from None
    except Exception as exc:  # IlmuResponseError, openai.* — never leak a raw stack trace
        _log_ilmu_failure("/api/ingest/whatsapp", exc)
        raise HTTPException(502, "ilmu_extraction_failed") from None
    if not draft.items:
        raise HTTPException(422, "no_items_found")

    if image_bytes:  # echo for the confirmation card only; upload itself is discarded
        import base64
        draft.proof_image = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        del image_bytes  # nothing retained after the response is built
    return draft


@router.post("/receipt", response_model=ReceiptDraft)
async def ingest_receipt(
    image: Annotated[UploadFile, File()],
    file_name: Annotated[str | None, Form(alias="fileName")] = None,
    ilmu=Depends(get_ilmu_client),
    db: Session = Depends(get_db),
):
    image_bytes, mime = await _read_image(image)  # 415 before any ILMU call
    image_url = receipt_thumbnail(image_bytes)  # only the compressed form survives

    try:
        ingredients = list(db.query(Ingredient).all())
    except Exception:  # empty/unseeded ingredients table must not break extraction
        ingredients = []

    try:
        draft = extract_receipt(ilmu, image_bytes, mime, _next_receipt_id(db), ingredients,
                                image_url=image_url)
    except IlmuQuotaError as exc:
        _log_ilmu_failure("/api/ingest/receipt", exc)
        raise HTTPException(503, "ilmu_quota_exhausted") from None
    except IlmuNoItems:
        # vision + OCR fallback both produced nothing usable (mirrors the WhatsApp 422)
        raise HTTPException(422, "no_items_found") from None
    except Exception as exc:  # IlmuResponseError, openai.* — never leak a raw stack trace
        _log_ilmu_failure("/api/ingest/receipt", exc)
        raise HTTPException(502, "ilmu_extraction_failed") from None
    del image_bytes  # original discarded after extraction; only the thumbnail remains
    return draft


def _next_receipt_id(db: Session) -> str:
    """#R-001-style id; max()+1 on the receipts table (empty table -> #R-001)."""
    try:
        last = db.query(Receipt.id).order_by(Receipt.id.desc()).first()
    except Exception:  # unseeded/missing table: fall back to a timestamp-based id
        return "#R-001"
    if not last or not last[0]:
        return "#R-001"
    digits = "".join(ch for ch in last[0] if ch.isdigit())
    return f"#R-{int(digits or 0) + 1:03d}"
