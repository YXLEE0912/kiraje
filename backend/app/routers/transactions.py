# OWNER: Person B
"""POST /api/transactions (save confirmed drafts) and PATCH /api/transactions/{tx_id}
(mark paid / undo / resolve review).

Save path contract rules:
- server recomputes every total and clamps paidAmount (paid -> total, unpaid -> 0,
  partial -> min(total, paidAmount)); ILMU never does money maths
- server issues ids (TX-… / receipts keep their draft-issued #R-… id)
- trust checks run here too: a draft edited between preview and confirm is re-verified
- receipt saves bump StockItem.stock_qty and update the weighted-average buy price,
  atomically with the ledger insert
"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Receipt, ReceiptItem, StockItem, Transaction as TxRow, TransactionItem
from app.routers.orders import to_transaction
from app.schemas import (
    OrderDraft, OrderLineItem, SaveCsvBatch, SaveOrder, SaveReceipt,
    SaveTransactionRequest, SaveTransactionsResponse, Transaction, TransactionPatch,
)
from app.services.calc import weighted_average as _weighted_avg
from app.services.trust import verify_order_with_history, verify_receipt

router = APIRouter(prefix="/api/transactions")

_INPUT_LABELS = {
    "whatsapp_text": "WhatsApp Text Parse",
    "whatsapp_screenshot": "WhatsApp Screenshot",
    "whatsapp_bot": "WhatsApp Bot",
    "csv_import": "Google Form CSV Import",
    "receipt_ocr": "Receipt OCR",
    "manual": "Manual Entry",
}


def _r(x: float) -> float:
    return round(float(x), 2)


def _next_tx_id(db: Session) -> str:
    """TX-<ordinal> with zero padding; max()+1 over existing ids."""
    last = db.scalar(select(func.max(TxRow.id)).where(TxRow.id.like("TX-%")))
    digits = "".join(ch for ch in (last or "") if ch.isdigit())
    return f"TX-{int(digits or 0) + 1:04d}"


def _clamp_paid(status: str, paid: float, total: float) -> float:
    if status == "paid":
        return total
    if status == "unpaid":
        return 0.0
    return min(_r(paid), total)


def _trust_summary(items: list[OrderLineItem], total: float, verified: bool) -> str:
    parts = " + ".join(f"{i.quantity} × RM{i.unit_price:.2f}" for i in items)
    return f"{parts} = RM{total:.2f} " + ("✓ Verified" if verified else "✗ Needs review")


def _history_drafts(db: Session, draft: OrderDraft) -> list[OrderDraft]:
    """Today's saved orders as drafts, for same-day duplicate detection."""
    rows = db.scalars(
        select(TxRow).options(joinedload(TxRow.items))
        .where(TxRow.type == "sale", TxRow.occurred_on == date.today())
    ).unique().all()
    out = []
    for row in rows:
        out.append(OrderDraft(
            customer=row.counterparty, pickup_slot=row.pickup_slot or "",
            payment_status=row.payment_status, paid_amount=float(row.paid_amount),
            input_source="manual", raw_proof_text="",
            items=[OrderLineItem(sku_id=i.sku_id, name=i.name, quantity=i.quantity,
                                 unit_price=float(i.unit_price)) for i in row.items],
        ))
    return out


def _persist_order(db: Session, draft: OrderDraft, source: str,
                   payment_method: str | None = None) -> TxRow:
    total = _r(sum(i.line_total or 0 for i in draft.items))
    status = draft.payment_status
    paid = _clamp_paid(status, draft.paid_amount, total)
    now = datetime.now()
    verified = draft.math_verified and not draft.needs_review
    occurred = draft.pickup_date or now.date()
    tx = TxRow(
        id=_next_tx_id(db), type="sale", counterparty=draft.customer,
        occurred_on=occurred,
        pickup_slot=draft.pickup_slot or None,
        pickup_date=draft.pickup_date,
        is_upcoming_pickup=bool(draft.pickup_date and draft.pickup_date >= now.date()),
        payment_method=payment_method or ("TNG eWallet" if paid else "Pending Transfer"),
        item_summary=", ".join(f"{i.name} × {i.quantity}" for i in draft.items),
        total_amount=total, paid_amount=paid, payment_status=status,
        needs_review=draft.needs_review, review_reasons=list(draft.review_reasons),
        source_type=source, input_method_label=_INPUT_LABELS.get(source, source),
        raw_text=draft.raw_proof_text,
        math_verified=draft.math_verified,
        trust_check_summary=_trust_summary(draft.items, total, verified),
        duplicate_check_passed=not any("duplicate" in r for r in draft.review_reasons),
        created_at=now, paid_at=now if status == "paid" else None,
    )
    db.add(tx)
    for i in draft.items:
        db.add(TransactionItem(transaction_id=tx.id, sku_id=i.sku_id, name=i.name,
                               quantity=i.quantity, unit_price=_r(i.unit_price),
                               line_total=_r(i.line_total or 0)))
    return tx


def _persist_receipt(db: Session, draft) -> TxRow:
    """Save the Receipt + ReceiptItems + expense Transaction, and apply the stock:
    each matched line bumps StockItem.stock_qty and updates the weighted-average
    estimated_cost — all in one DB transaction (a receipt can't half-save)."""
    receipt = Receipt(
        id=draft.receipt_id, store_name=draft.store_name, category=draft.category,
        receipt_no=draft.receipt_no,
        receipt_date=_parse_display_date(draft.date) or date.today(),
        total=_r(draft.total or 0), receipt_thumbnail=draft.image_url,
        math_verified=draft.math_verified,
    )
    db.add(receipt)
    now = datetime.now()
    for line in draft.line_items:
        stock = db.get(StockItem, line.stock_item_id) if line.stock_item_id else None
        # stock_item_id is only storable when the stock item exists (FK); an
        # unknown id means the parser matched against a stale catalog — save the
        # line as unmatched (null) and skip the stock bump rather than 500-ing.
        db.add(ReceiptItem(receipt_id=receipt.id, name=line.name, amount=_r(line.amount),
                           stock_item_id=stock.id if stock else None,
                           quantity=line.quantity, unit_price=line.unit_price))
        if stock is not None and line.quantity:
            old_qty = float(stock.stock_qty or 0)
            new_qty = float(line.quantity)
            old_cost = float(stock.estimated_cost or 0)
            if line.unit_price is not None and old_qty + new_qty > 0:
                stock.estimated_cost = _r(
                    (old_qty * old_cost + new_qty * float(line.unit_price)) / (old_qty + new_qty))
            stock.stock_qty = old_qty + new_qty
    total = _r(draft.total or 0)
    tx = TxRow(
        id=_next_tx_id(db), type="expense", counterparty=draft.store_name,
        occurred_on=receipt.receipt_date,
        item_summary=", ".join(f"{l.name} × {l.quantity:g}" if l.quantity else l.name
                               for l in draft.line_items),
        total_amount=total, paid_amount=total, payment_status="paid",
        expense_category=draft.category,
        needs_review=draft.needs_review, review_reasons=list(draft.review_reasons),
        source_type="receipt_ocr",
        input_method_label=f"Receipt OCR ({draft.receipt_id})",
        math_verified=draft.math_verified,
        trust_check_summary=f"Receipt {draft.receipt_id}: {len(draft.line_items)} lines = RM{total:.2f} "
                            + ("✓ Verified" if draft.math_verified else "✗ Needs review"),
        duplicate_check_passed=True,
        receipt_id=receipt.id,
        created_at=now, paid_at=now,
    )
    db.add(tx)
    return tx


def _parse_display_date(s: str | None) -> date | None:
    """Draft dates arrive as display strings ("30 Nov 2026"); ISO also accepted."""
    if not s:
        return None
    months = {m: i for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
    parts = s.replace(",", " ").split()
    if len(parts) == 3 and parts[1][:3].istitle() and parts[1][:3] in months:
        try:
            return date(int(parts[2]), months[parts[1][:3]], int(parts[0]))
        except ValueError:
            return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


@router.post("", status_code=201, response_model=SaveTransactionsResponse)
def save_transactions(body: SaveTransactionRequest, db: Session = Depends(get_db)):
    if isinstance(body, SaveOrder):
        d = verify_order_with_history(body.draft, _history_drafts(db, body.draft))
        tx = _persist_order(db, d, d.input_source)
        db.commit()
        return {"transactions": [to_transaction(tx)]}

    if isinstance(body, SaveCsvBatch):
        saved = []
        for row in body.rows:
            if not row.included or not row.items:
                continue
            draft = OrderDraft(
                customer=row.customer, pickup_slot=row.pickup_slot,
                payment_status=row.payment_status, paid_amount=row.paid_amount,
                input_source="csv_import", raw_proof_text=row.raw_proof_text,
                items=row.items, pickup_date=row.pickup_date,
                needs_review=row.needs_review, review_reasons=list(row.review_reasons),
            )
            draft = verify_order_with_history(draft, _history_drafts(db, draft))
            saved.append(_persist_order(db, draft, "csv_import",
                                        payment_method=row.payment_method))
        db.commit()
        return {"transactions": [to_transaction(t) for t in saved]}

    assert isinstance(body, SaveReceipt)
    draft = verify_receipt(body.draft)
    if db.get(Receipt, draft.receipt_id) is not None:
        raise HTTPException(409, "receipt_already_saved")
    tx = _persist_receipt(db, draft)
    db.commit()
    return {"transactions": [to_transaction(tx)]}


@router.patch("/{tx_id}", response_model=Transaction)
def patch_transaction(tx_id: str, patch: TransactionPatch, db: Session = Depends(get_db)):
    """mark paid -> paidAmount=total, paidAt=now, review cleared; undo -> unpaid
    clears paidAmount/paidAt; amounts-only -> status derived. The undo caller
    sends the values it held before (client-side undo window)."""
    row = db.get(TxRow, tx_id)
    if row is None:
        raise HTTPException(404, "transaction_not_found")
    changes = patch.model_dump(exclude_unset=True)

    total = _r(changes.get("total_amount", row.total_amount))
    status = changes.get("payment_status")
    paid = changes.get("paid_amount")

    if status == "paid":
        paid = total
        row.paid_at = datetime.now()
        changes.setdefault("needs_review", False)
    elif status == "unpaid":
        paid = 0.0
        row.paid_at = None
    elif status == "partial":
        row.paid_at = None
    elif status is None:
        # only amounts sent: derive status; fully paid iff paid == total > 0
        paid = _r(paid if paid is not None else float(row.paid_amount))
        status = "paid" if total > 0 and abs(paid - total) < 0.01 else \
            ("partial" if paid > 0 else "unpaid")
        if status == "paid":
            row.paid_at = datetime.now()
        elif row.payment_status == "paid":
            row.paid_at = None  # amount edited below full — undo the paid stamp

    row.total_amount = total
    row.paid_amount = _clamp_paid(status, paid or 0.0, total)
    row.payment_status = status
    if "needs_review" in changes:
        row.needs_review = bool(changes["needs_review"])
        if not row.needs_review:
            row.review_reasons = []
    elif row.payment_status == "paid":
        row.needs_review = False
        row.review_reasons = []
    if changes.get("review_reasons") is not None:
        row.review_reasons = changes["review_reasons"]
    if row.needs_review is False and not row.review_reasons:
        row.math_verified = True  # review resolved: ledger now matches reality

    # keep the human audit line current after edits
    row.trust_check_summary = (row.trust_check_summary.split(" | ")[0]
                               + (" | Settled in full ✓" if row.payment_status == "paid" else ""))

    db.commit()
    db.refresh(row)
    return to_transaction(row)


@router.delete("/{tx_id}", status_code=204)
def delete_transaction(tx_id: str, db: Session = Depends(get_db)):
    """Remove a transaction and its line items (frontend Buku Tunai delete button).
    The linked Receipt (if any) is kept — it remains in GET /api/receipts as the
    supplier-invoice record; only the ledger row goes. 404 on unknown id."""
    row = db.get(TxRow, tx_id)
    if row is None:
        raise HTTPException(404, "transaction_not_found")
    db.query(TransactionItem).filter(TransactionItem.transaction_id == tx_id).delete()
    db.delete(row)
    db.commit()
    return None
