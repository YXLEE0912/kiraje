# OWNER: Person A
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app import stubs
from app.schemas import OrderDraft, ReceiptDraft

router = APIRouter(prefix="/api/ingest")


@router.post("/whatsapp", response_model=OrderDraft)
async def ingest_whatsapp(
    raw_text: Annotated[str | None, Form(alias="rawText")] = None,
    proof_image: Annotated[UploadFile | None, File(alias="proofImage")] = None,
):
    if not (raw_text and raw_text.strip()) and proof_image is None:
        raise HTTPException(422, "empty_input")
    # STUB — replace: real version calls ILMU, deletes the upload, echoes proofImage as data URL.
    draft = stubs.ORDER_DRAFT.model_copy()
    if raw_text and raw_text.strip():
        draft.raw_proof_text = raw_text.strip()
    if proof_image is not None:
        draft.input_source = "whatsapp_screenshot"
    return draft


@router.post("/receipt", response_model=ReceiptDraft)
async def ingest_receipt(
    image: Annotated[UploadFile, File()],
    file_name: Annotated[str | None, Form(alias="fileName")] = None,
):
    return stubs.RECEIPT_DRAFT  # STUB — replace: OCR/ILMU, thumbnail, server-issued receiptId
