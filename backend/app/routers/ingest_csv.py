# OWNER: Person B — stub
from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app import stubs
from app.schemas import CsvBatchDraft

router = APIRouter(prefix="/api/ingest")


@router.post("/csv", response_model=CsvBatchDraft)
async def ingest_csv(file: Annotated[UploadFile, File()]):
    # STUB — replace: parse the Google Form CSV (app/services/csv_import.py)
    return stubs.CSV_DRAFT.model_copy(update={"file_name": file.filename or "orders.csv"})
