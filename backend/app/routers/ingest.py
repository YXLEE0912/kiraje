# OWNER: Person A
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Product
from app.schemas import OrderDraft, ReceiptDraft
from app.services.ilmu_client import IlmuQuotaError, get_ilmu_client
from app.services.ilmu_parser import extract_order
from app import stubs

router = APIRouter(prefix="/api/ingest")


@router.post("/whatsapp", response_model=OrderDraft)
async def ingest_whatsapp(
    raw_text: Annotated[str | None, Form(alias="rawText")] = None,
    proof_image: Annotated[UploadFile | None, File(alias="proofImage")] = None,
    ilmu=Depends(get_ilmu_client),
    db: Session = Depends(get_db),
):
    text = (raw_text or "").strip()
    image_bytes: bytes | None = None
    mime: str | None = None
    if proof_image is not None:
        mime = proof_image.content_type or "image/png"
        image_bytes = await proof_image.read()
        await proof_image.close()
    if not text and not image_bytes:
        raise HTTPException(422, "empty_input")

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
    except IlmuQuotaError:
        raise HTTPException(503, "ilmu_quota_exhausted") from None
    except Exception:  # IlmuResponseError, openai.* — never leak a raw stack trace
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
):
    # STUB — replace: OCR/ILMU, thumbnail, server-issued receiptId
    return stubs.RECEIPT_DRAFT
