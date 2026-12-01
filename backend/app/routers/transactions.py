# OWNER: Person B — stub
from fastapi import APIRouter, HTTPException

from app import stubs
from app.schemas import (
    SaveCsvBatch, SaveOrder, SaveReceipt, SaveTransactionRequest, SaveTransactionsResponse,
    Transaction, TransactionPatch,
)

router = APIRouter(prefix="/api/transactions")


@router.post("", status_code=201, response_model=SaveTransactionsResponse)
def save_transactions(body: SaveTransactionRequest):
    # STUB — replace: recompute totals/clamp paid, issue ids, persist
    if isinstance(body, SaveOrder):
        d = body.draft
        return {"transactions": [stubs.sale("TX-2026-1108", d.customer, d.items, d.paid_amount, d.payment_status,
                                            d.input_source, "WhatsApp Text Parse", raw_proof_text=d.raw_proof_text)]}
    if isinstance(body, SaveCsvBatch):
        rows = [r for r in body.rows if r.included and r.items]
        return {"transactions": [stubs.sale(f"TX-2026-CSV{i:02d}", r.customer, r.items, r.paid_amount, r.payment_status,
                                            "csv_import", "Google Form CSV Import", payment_method=r.payment_method)
                                 for i, r in enumerate(rows, 1)]}
    assert isinstance(body, SaveReceipt)
    return {"transactions": [stubs.TX_EXPENSE.model_copy(update={
        "id": "TX-2026-1109", "counterparty": body.draft.store_name, "receipt_id": body.draft.receipt_id,
        "total_amount": body.draft.total, "paid_amount": body.draft.total, "line_items": body.draft.line_items})]}


@router.patch("/{tx_id}", response_model=Transaction)
def patch_transaction(tx_id: str, patch: TransactionPatch):
    # STUB — replace: apply patch on the DB row, set/clear paid_at, re-verify math
    tx = next((t for t in stubs.TRANSACTIONS if t.id == tx_id), None)
    if tx is None:
        raise HTTPException(404, "transaction_not_found")
    changes = patch.model_dump(exclude_unset=True)
    if changes.get("payment_status") == "paid":
        changes["paid_amount"] = tx.total_amount
        changes.setdefault("needs_review", False)
    elif changes.get("payment_status") == "unpaid":
        changes["paid_amount"] = 0.0
    return tx.model_copy(update=changes)
