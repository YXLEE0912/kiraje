# OWNER: Person B
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Product
from app.schemas import CsvBatchDraft
from app.services.csv_import import parse_csv

router = APIRouter(prefix="/api/ingest")


@router.post("/csv", response_model=CsvBatchDraft)
async def ingest_csv(file: Annotated[UploadFile, File()], db: Session = Depends(get_db)):
    """Parse the seller's Google-Form CSV into an editable CsvBatchDraft.
    Nothing is saved here — the preview endpoint; POST /api/transactions saves."""
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")  # tolerate Excel/Google BOM
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    products = list(db.query(Product).all())
    return parse_csv(text, products)
