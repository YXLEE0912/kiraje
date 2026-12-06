# OWNER: Person B
"""GET /api/orders and GET /api/receipts — filtered, paginated ledger reads.

Orders are sale transactions; receipts are expense transactions linked to a
supplier receipt (v2 inventory model). Row->schema conversion lives here in
to_transaction() until dashboard.py/transactions.py need it, then it moves to
app/services/ledger.py.
"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import Transaction as TxRow, TransactionAudit
from app.schemas import AuditEntry, Transaction

router = APIRouter(prefix="/api")

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def display_date(d: date) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def to_transaction(row: TxRow) -> Transaction:
    """DB row -> wire schema. Derives month/date/pendingDays server-side
    (contract rule 12); money fields come straight from the stored columns."""
    occurred = row.occurred_on or (row.created_at.date() if row.created_at else date.today())
    pending_days = None
    if row.type == "sale" and row.payment_status != "paid" and row.created_at:
        pending_days = max(0, (datetime.now() - row.created_at).days)
    return Transaction(
        id=row.id,
        month=f"{occurred.year}-{occurred.month:02d}",
        date=display_date(occurred),
        type=row.type,
        counterparty=row.counterparty,
        pickup_slot=row.pickup_slot,
        is_upcoming_pickup=row.is_upcoming_pickup,
        payment_method=row.payment_method,
        items=[{
            "sku_id": i.sku_id, "name": i.name, "quantity": i.quantity,
            "unit_price": float(i.unit_price), "line_total": float(i.line_total),
        } for i in row.items] or None,
        item_summary=row.item_summary,
        total_amount=float(row.total_amount),
        paid_amount=float(row.paid_amount),
        payment_status=row.payment_status,
        fulfillment_status=(row.fulfillment_status if row.type == "sale" else None),
        expense_category=row.expense_category,
        pending_days=pending_days,
        needs_review=row.needs_review,
        review_reason=(row.review_reasons or [None])[0],
        input_source=row.source_type,
        input_method_label=row.input_method_label,
        raw_proof_text=row.raw_text,
        receipt_id=row.receipt_id,
        receipt_image=(row.receipt.receipt_thumbnail if row.receipt else None),
        line_items=[{
            "name": i.name, "amount": float(i.amount),
            "stock_item_id": i.stock_item_id,
            "quantity": float(i.quantity) if i.quantity is not None else None,
            "unit_price": float(i.unit_price) if i.unit_price is not None else None,
        } for i in (row.receipt.items if row.receipt else [])] or None,
        trust_check_summary=row.trust_check_summary,
        duplicate_check_passed=row.duplicate_check_passed,
        pickup_date=row.pickup_date,
        review_reasons=row.review_reasons or [],
        math_verified=row.math_verified,
        created_at=row.created_at,
        paid_at=row.paid_at,
        audit=[AuditEntry(changed_at=a.changed_at, summary=a.summary, field=a.field,
                          old_value=a.old_value, new_value=a.new_value)
               for a in sorted(row.audits, key=lambda a: a.id)
               ] if getattr(row, "audits", None) else [],
    )


def _query(db: Session, month: str | None, needs_review: bool | None):
    stmt = select(TxRow).options(joinedload(TxRow.items), joinedload(TxRow.receipt))
    if month:
        stmt = stmt.where(TxRow.occurred_on.like(f"{month}-%"))  # month="2026-12"
    if needs_review is not None:
        stmt = stmt.where(TxRow.needs_review == needs_review)
    return stmt


@router.get("/orders", response_model=list[Transaction])
def list_orders(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$", description="e.g. 2026-12"),
    payment_status: str | None = Query(None, pattern="^(paid|partial|unpaid)$"),
    needs_review: bool | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Sale transactions, newest first."""
    stmt = _query(db, month, needs_review).where(TxRow.type == "sale")
    if payment_status:
        stmt = stmt.where(TxRow.payment_status == payment_status)
    rows = db.scalars(stmt.order_by(TxRow.created_at.desc(), TxRow.id.desc())
                      .limit(limit).offset(offset)).unique().all()
    return [to_transaction(r) for r in rows]


@router.get("/receipts", response_model=list[Transaction])
def list_receipts(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    category: str | None = Query(None, description="Inventory | Ingredients | Packaging | Utilities"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Expense transactions backed by supplier receipts, newest first."""
    stmt = _query(db, month, None).where(TxRow.type == "expense")
    if category:
        stmt = stmt.where(TxRow.expense_category == category)
    rows = db.scalars(stmt.order_by(TxRow.created_at.desc(), TxRow.id.desc())
                      .limit(limit).offset(offset)).unique().all()
    return [to_transaction(r) for r in rows]
