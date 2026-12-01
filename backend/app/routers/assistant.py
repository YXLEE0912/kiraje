# OWNER: Person A
from fastapi import APIRouter

from app.schemas import AssistantAnswer, AssistantQuery

router = APIRouter(prefix="/api/assistant")

_TEXT = {
    "en": "You have 2 unpaid orders totalling RM112.00 (Customer B, Customer C).",
    "bm": "Ada 2 pelanggan belum settle sepenuhnya (Jumlah RM112.00): Customer B, Customer C.",
    "zh": "目前共有 2 位顾客尚未付清（合计 RM112.00）：Customer B、Customer C。",
}


@router.post("/query", response_model=AssistantAnswer)
def query(body: AssistantQuery):
    # STUB — replace: read ledger, compute numbers in Python, let ILMU phrase the answer
    return AssistantAnswer(text=_TEXT[body.language])
