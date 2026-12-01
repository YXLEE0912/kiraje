# OWNER: Person B — stub
from fastapi import APIRouter

from app import stubs
from app.schemas import BootstrapResponse, SummaryResponse

router = APIRouter(prefix="/api")


@router.get("/bootstrap", response_model=BootstrapResponse)
def bootstrap():
    return stubs.BOOTSTRAP  # STUB — replace


@router.get("/summary", response_model=SummaryResponse)
def summary():
    return stubs.SUMMARY  # STUB — replace
