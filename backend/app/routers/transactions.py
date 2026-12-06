# OWNER: Person B (save path) / Person A (PATCH edit path, agreed 5 Dec 2026)
"""POST /api/transactions (save confirmed drafts) and PATCH /api/transactions/{tx_id}
(mark paid / undo / resolve review / seller edits).

Save path contract rules:
- server recomputes every total and clamps paidAmount (paid -> total, unpaid -> 0,
  partial -> min(total, paidAmount)); ILMU never does money maths
- server issues ids (TX-… / receipts keep their draft-issued #R-… id)
- trust checks run here too: a draft edited between preview and confirm is re-verified
- receipt saves bump StockItem.stock_qty and update the weighted-average buy price,
  atomically with the ledger insert
- v2.2: order saves do NOT touch stock. Stock moves only on the fulfilment
  lifecycle — created-as-completed, pending->completed (PATCH), completed->pending
  (revert), DELETE of a completed order — always as an exact resync, so an edit
  or a repeated PATCH can never double-deduct.

Edit path (PATCH): order items / receipt lines can be edited after saving. Python
recomputes every total, re-derives payment status, resyncs stock from history
(opening + receipt lines − sold) and re-runs the trust checks; every edit is
recorded in transaction_audit.
"""
from __future__ import annotations

import json
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import (
    Product, Receipt, ReceiptItem, StockItem, Transaction as TxRow,
    TransactionAudit, TransactionItem,
)
from app.routers.orders import display_date, to_transaction
from app.schemas import (
    OrderDraft, OrderLineItem, ReceiptDraft, ReceiptLineItem,
    SaveCsvBatch, SaveOrder, SaveReceipt, SaveTransactionRequest,
    SaveTransactionsResponse, Transaction, TransactionPatch,
)
from app.services.calc import weighted_average as _weighted_avg
from app.services.ilmu_parser import find_stated_total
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
    tx.fulfillment_status = draft.fulfillment_status
    for i in draft.items:
        db.add(TransactionItem(transaction_id=tx.id, sku_id=i.sku_id, name=i.name,
                               quantity=i.quantity, unit_price=_r(i.unit_price),
                               line_total=_r(i.line_total or 0)))
    if draft.fulfillment_status == "completed":
        # walk-in already fulfilled: deduct now (pending saves deduct on completion)
        for sid in _touched_stock_ids(db, draft.items):
            _resync_stock_item(db, db.get(StockItem, sid))
    return tx


def _touched_stock_ids(db: Session, items) -> set[str]:
    """Stock items behind an order's product lines (skus without a stock link are ignored)."""
    out = set()
    for i in items:
        product = db.get(Product, i.sku_id)
        if product is not None and product.stock_item_id:
            out.add(product.stock_item_id)
    return out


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


def _stock_sums(db: Session, sid: str) -> tuple[float, float]:
    """(bought_qty, bought_value) over ALL saved receipt lines for a stock item
    (qty × unitPrice; lines without a unit price contribute qty at 0 value)."""
    rows = db.query(ReceiptItem).filter(ReceiptItem.stock_item_id == sid).all()
    qty = sum(float(r.quantity or 0) for r in rows)
    value = sum(float(r.quantity or 0) * float(r.unit_price or 0) for r in rows)
    return qty, value


def _resync_stock_item(db: Session, stock: StockItem) -> None:
    """Recompute one stock item exactly from history: opening + all receipts − all
    saved orders (via product.stock_item_id), plus weighted-average cost from
    opening + receipt history. Existing saves' stock moves were incremental (order
    saves only ever decremented); a full recount is the same number but immune to
    any drift, and it is what a receipt edit needs anyway. Price edits are not
    stored on receipts, so a price/cost edit re-averages over the current history.
    # ponytail: O(n) full recount per edited item; fine at home-bakery scale.
    """
    sid = stock.id
    bought_qty, bought_value = _stock_sums(db, sid)
    open_qty = float(stock.opening_qty or 0)
    open_cost = float(stock.opening_cost if stock.opening_cost is not None
                      else stock.estimated_cost or 0)
    sold = _sold_qty(db, sid)
    stock.stock_qty = _r(open_qty + bought_qty - sold)
    if open_qty + bought_qty > 0:
        stock.estimated_cost = _r((open_qty * open_cost + bought_value)
                                  / (open_qty + bought_qty))


def _sold_qty(db: Session, sid: str) -> float:
    """Units of stock item `sid` sold via COMPLETED sale lines (product link).
    v2.2: pending (unfulfilled) orders do not consume stock — they only appear
    in the Prep List."""
    total = 0.0
    products = db.query(Product).filter(Product.stock_item_id == sid).all()
    sku_ids = [p.sku_id for p in products]
    if not sku_ids:
        return 0.0
    rows = db.query(TransactionItem).filter(TransactionItem.sku_id.in_(sku_ids)).all()
    for r in rows:
        tx = db.get(TxRow, r.transaction_id)
        if tx is not None and tx.type == "sale" and tx.fulfillment_status == "completed":
            total += int(r.quantity or 0)
    return total


def _audit(db: Session, tx: TxRow, field: str, summary: str, old, new) -> None:
    db.add(TransactionAudit(transaction_id=tx.id, summary=summary, field=field,
                            old_value=json.dumps(old, ensure_ascii=False, default=str),
                            new_value=json.dumps(new, ensure_ascii=False, default=str)))


def _apply_order_edit(db: Session, row: TxRow, changes: dict) -> None:
    """Items / customer / pickupDate / payment edits on a sale. Server recomputes
    every lineTotal and the total, re-derives status, resyncs stock, re-runs trust."""
    old_items = [(i.sku_id, i.name, int(i.quantity), float(i.unit_price)) for i in row.items]
    old_total = float(row.total_amount)

    if "customer" in changes:
        _audit(db, row, "customer", f"Seller updated customer: {row.counterparty} → {changes['customer']}",
               row.counterparty, changes["customer"])
        row.counterparty = changes["customer"]
    if "pickup_date" in changes:
        _audit(db, row, "pickup_date", f"Seller updated pickup date: → {changes['pickup_date']}",
               str(row.pickup_date), str(changes["pickup_date"]))
        row.pickup_date = changes["pickup_date"]
        row.is_upcoming_pickup = bool(changes["pickup_date"] and changes["pickup_date"] >= date.today())
        if changes["pickup_date"] is not None:
            row.occurred_on = changes["pickup_date"]

    sku_to_product = {p.sku_id: p for p in db.query(Product).all()}
    if changes.get("items") is not None:
        new_items = []
        for it in changes["items"]:
            p = sku_to_product.get(it["sku_id"])
            if p is None:
                raise HTTPException(422, f"unknown skuId: {it['sku_id']}")
            new_items.append((it["sku_id"], p.name, int(it["quantity"]), float(it["unit_price"])))
        # replace the lines; totals come out of the same loop
        db.query(TransactionItem).filter(TransactionItem.transaction_id == row.id).delete()
        total = 0.0
        for sku, name, qty, price in new_items:
            line = _r(qty * price)
            db.add(TransactionItem(transaction_id=row.id, sku_id=sku, name=name,
                                   quantity=qty, unit_price=price, line_total=line))
            total = _r(total + line)
        row.item_summary = ", ".join(f"{n} × {q}" for _, n, q, _ in new_items)
        row.total_amount = total
        summary_bits = []
        old_by_sku = {}
        for sku, name, qty, price in old_items:
            old_by_sku.setdefault(sku, [name, 0])
            old_by_sku[sku][1] += qty
        for sku, name, qty, price in new_items:
            old_qty = old_by_sku.get(sku, [name, 0])[1]
            if qty != old_qty:
                summary_bits.append(f"{name} {old_qty} → {qty}")
        _audit(db, row, "items",
               "Seller updated order: " + ("; ".join(summary_bits) or "items replaced"),
               old_items, new_items)
        # stock resync over affected stock items
        touched = {p.stock_item_id for s, _, _, _ in new_items
                   if (p := sku_to_product.get(s)) and p.stock_item_id}
        touched |= {p.stock_item_id for s, _, _, _ in old_items
                    if (p := sku_to_product.get(s)) and p.stock_item_id}
        for sid in touched:
            if sid:
                _resync_stock_item(db, db.get(StockItem, sid))

    # payment: paidAmount clamped to [0, total]; status re-derived unless explicit
    total = float(row.total_amount)
    paid = changes.get("paid_amount")
    paid = _r(paid) if paid is not None else float(row.paid_amount)
    paid = max(0.0, min(paid, total))
    status = changes.get("payment_status")
    if status is None:
        status = "paid" if total > 0 and abs(paid - total) < 0.01 else \
            ("partial" if paid > 0 else "unpaid")
    if status == "paid" and (row.payment_status != "paid" or abs(paid - total) > 0.01):
        row.paid_at = datetime.now()
    elif status != "paid":
        row.paid_at = None
    if (total, paid, status) != (old_total, float(row.paid_amount), row.payment_status):
        _audit(db, row, "payment",
               f"Seller updated payment: RM{float(row.paid_amount):.2f}/{row.payment_status} → RM{paid:.2f}/{status}",
               {"paidAmount": float(row.paid_amount), "paymentStatus": row.payment_status},
               {"paidAmount": paid, "paymentStatus": status})
    row.paid_amount = paid
    row.payment_status = status

    # trust re-check on the edited order
    draft = OrderDraft(
        customer=row.counterparty, pickup_slot=row.pickup_slot or "",
        payment_status=row.payment_status, paid_amount=float(row.paid_amount),
        input_source="manual", raw_proof_text=row.raw_text or "",
        items=[OrderLineItem(sku_id=i.sku_id, name=i.name, quantity=int(i.quantity),
                             unit_price=float(i.unit_price)) for i in row.items],
    )
    stated = find_stated_total(row.raw_text or "")
    if stated is not None and abs(float(row.total_amount) - stated) > 0.01:
        draft.review_reasons = [f"stated total RM{stated:.2f} does not match computed RM{float(row.total_amount):.2f}"]
    draft = verify_order_with_history(draft, [])  # re-check maths; skip duplicate (it IS this tx)
    # the item lines are exactly what the seller just set: never flag their own edit as a mismatch
    draft.review_reasons = [r for r in draft.review_reasons
                            if "duplicate" not in r and not r.startswith("possible duplicate")]
    row.needs_review = bool(draft.needs_review)
    row.review_reasons = list(draft.review_reasons)
    row.math_verified = draft.math_verified or not row.needs_review
    row.trust_check_summary = _trust_summary(draft.items, float(row.total_amount), not row.needs_review)
    if row.payment_status == "paid" and not row.needs_review:
        row.trust_check_summary += " | Settled in full ✓"


def _apply_receipt_edit(db: Session, row: TxRow, changes: dict) -> None:
    """Receipt header / line edits on an expense. Line amounts recomputed as
    qty × unitPrice (never trusted), total = Σ amount, stock + weighted-average
    cost resynced from opening + receipt history, trust re-run."""
    receipt = db.get(Receipt, row.receipt_id) if row.receipt_id else None
    if receipt is None:
        raise HTTPException(422, "not_a_receipt")

    if "supplier" in changes and changes["supplier"]:
        _audit(db, row, "supplier", f"Seller updated supplier: {row.counterparty} → {changes['supplier']}",
               row.counterparty, changes["supplier"])
        row.counterparty = receipt.store_name = changes["supplier"]
    if "receipt_no" in changes:
        _audit(db, row, "receipt_no", f"Seller updated receipt no: → {changes['receipt_no']}",
               receipt.receipt_no, changes["receipt_no"])
        receipt.receipt_no = changes["receipt_no"]
    if "category" in changes and changes["category"]:
        _audit(db, row, "category", f"Seller updated category: {row.expense_category} → {changes['category']}",
               row.expense_category, changes["category"])
        row.expense_category = receipt.category = changes["category"]
    if "date" in changes and changes["date"]:
        parsed = _parse_display_date(changes["date"])
        if parsed is None:
            raise HTTPException(422, f"unparseable date: {changes['date']}")
        _audit(db, row, "date", f"Seller updated date: {display_date(receipt.receipt_date)} → {display_date(parsed)}",
               str(receipt.receipt_date), str(parsed))
        receipt.receipt_date = row.occurred_on = parsed
    if "printed_total" in changes:
        _audit(db, row, "printed_total", f"Seller updated printed total: → RM{changes['printed_total']:.2f}",
               float(receipt.total), float(changes["printed_total"]))
        # stored receipt total = Python line sum; the printed value only feeds the
        # mismatch check below (ponytail: not stored beyond the audit entry)

    old_lines = [(i.name, i.stock_item_id, float(i.quantity or 0), float(i.unit_price or 0))
                 for i in receipt.items]
    if changes.get("lines") is not None:
        known_ids = {s.id for s in db.query(StockItem).all()}
        new_lines = []
        for ln in changes["lines"]:
            sid = ln["stock_item_id"]
            if sid is not None and sid not in known_ids:
                raise HTTPException(422, f"unknown stockItemId: {sid}")
            if ln["quantity"] is not None and ln["quantity"] <= 0:
                raise HTTPException(422, f"quantity must be > 0 for line '{ln['raw_name']}'")
            new_lines.append((ln["raw_name"], sid, ln["quantity"], ln["unit_price"]))
        db.query(ReceiptItem).filter(ReceiptItem.receipt_id == receipt.id).delete()
        total = 0.0
        for name, sid, qty, price in new_lines:
            amount = _r((qty or 0) * (price or 0))
            db.add(ReceiptItem(receipt_id=receipt.id, name=name, amount=amount,
                               stock_item_id=sid, quantity=qty, unit_price=price))
            total = _r(total + amount)
        receipt.total = row.total_amount = total
        row.item_summary = ", ".join(f"{n} × {q:g}" if q else n for n, _, q, _ in new_lines)
        bits = []
        old_by_sid = {}
        for name, sid, qty, price in old_lines:
            if sid:
                old_by_sid[sid] = old_by_sid.get(sid, 0) + qty
        new_by_sid = {}
        for name, sid, qty, price in new_lines:
            if sid:
                new_by_sid[sid] = new_by_sid.get(sid, 0) + qty
        for sid in set(old_by_sid) | set(new_by_sid):
            if old_by_sid.get(sid, 0) != new_by_sid.get(sid, 0):
                bits.append(f"{sid} {old_by_sid.get(sid, 0):g} → {new_by_sid.get(sid, 0):g}")
        _audit(db, row, "receipt_lines",
               "Seller updated receipt: " + ("; ".join(bits) or "lines replaced"),
               old_lines, new_lines)
        touched = {sid for _, sid, _, _ in old_lines if sid} | {sid for _, sid, _, _ in new_lines if sid}
        for sid in touched:
            stock = db.get(StockItem, sid)
            if stock is not None:
                _resync_stock_item(db, stock)

    # expense stays paid for cash book purposes; re-derive for consistency
    row.paid_amount = float(row.total_amount)
    row.payment_status = "paid"
    row.paid_at = row.paid_at or datetime.now()

    # trust re-check: lines sum vs (optional) printedTotal in the patch
    draft = ReceiptDraft(
        receipt_id=receipt.id, store_name=receipt.store_name, category=receipt.category,
        date=display_date(receipt.receipt_date),
        line_items=[ReceiptLineItem(name=i.name, amount=float(i.amount),
                                    stock_item_id=i.stock_item_id,
                                    quantity=float(i.quantity) if i.quantity is not None else None,
                                    unit_price=float(i.unit_price) if i.unit_price is not None else None)
                    for i in receipt.items],
        image_url=receipt.receipt_thumbnail,
    )
    stated = changes.get("printed_total")
    if stated is None:
        stated = float(receipt.total)
    draft.total = stated
    draft = verify_receipt(draft)
    if stated is not None and abs(float(row.total_amount) - float(stated)) > 0.01:
        draft.review_reasons.append(
            f"printed total RM{float(stated):.2f} does not match computed RM{float(row.total_amount):.2f}")
        draft.needs_review = True
    row.needs_review = bool(draft.needs_review)
    row.review_reasons = list(draft.review_reasons)
    row.math_verified = not row.needs_review
    row.trust_check_summary = (f"Receipt {receipt.id}: {len(receipt.items)} lines = "
                               f"RM{float(row.total_amount):.2f} "
                               + ("✓ Verified" if row.math_verified else "✗ Needs review"))


def _apply_fulfillment_change(db: Session, row: TxRow, new_status: str) -> None:
    """pending -> completed deducts stock; completed -> pending restores it.
    No-op (not even an audit row) when the status is unchanged — stock moves
    only on an actual change, and always via an exact resync."""
    if row.fulfillment_status == new_status:
        return
    _audit(db, row, "fulfillment_status",
           f"Seller updated fulfilment: {row.fulfillment_status} → {new_status}",
           row.fulfillment_status, new_status)
    row.fulfillment_status = new_status
    _resync_touched(db, row)


def _resync_touched(db: Session, row: TxRow) -> None:
    """Exact stock resync over every stock item behind the row's lines."""
    sids = _touched_stock_ids(db, row.items)
    for sid in sids:
        stock = db.get(StockItem, sid)
        if stock is not None:
            _resync_stock_item(db, stock)


def _apply_patch(body: TransactionPatch, row: TxRow, db: Session) -> TxRow:
    """PATCH core: keep the legacy mark-paid/undo/resolve behaviour when no edit
    fields are sent; route order/receipt edits to their handlers. v2.2:
    fulfillmentStatus patches the fulfilment lifecycle (sales only) and resyncs
    stock — an exact recount, so no status change = no stock change."""
    changes = body.model_dump(exclude_unset=True)
    if "fulfillment_status" in changes:
        if row.type != "sale":
            raise HTTPException(422, "fulfillment_status_not_applicable_to_expenses")
        _apply_fulfillment_change(db, row, changes["fulfillment_status"])
        del changes["fulfillment_status"]
    edit_keys = {"items", "customer", "pickup_date",
                 "lines", "supplier", "receipt_no", "date", "category", "printed_total"}
    if edit_keys & changes.keys():
        if row.type == "sale":
            _apply_order_edit(db, row, changes)
        elif row.type == "expense":
            _apply_receipt_edit(db, row, changes)
        db.commit()
        db.refresh(row)
        return to_transaction(row)
    # ---- legacy path (mark paid / undo / resolve review), unchanged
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


@router.patch("/{tx_id}", response_model=Transaction)
def patch_transaction(tx_id: str, patch: TransactionPatch, db: Session = Depends(get_db)):
    """mark paid -> paidAmount=total, paidAt=now, review cleared; undo -> unpaid
    clears paidAmount/paidAt; amounts-only -> status derived. The undo caller
    sends the values it held before (client-side undo window). v2: seller edits
    (items/lines/header) recompute totals, resync stock and are audited."""
    row = db.get(TxRow, tx_id)
    if row is None:
        raise HTTPException(404, "transaction_not_found")
    return _apply_patch(patch, row, db)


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


@router.delete("/{tx_id}", status_code=204)
def delete_transaction(tx_id: str, db: Session = Depends(get_db)):
    """Remove a transaction and its line items (frontend Buku Tunai delete button).
    The linked Receipt (if any) is kept — it remains in GET /api/receipts as the
    supplier-invoice record; only the ledger row goes. 404 on unknown id.
    v2.2: deleting a COMPLETED sale restores its stock (pending orders never
    took stock); the resync runs after the row is gone so the recount excludes it."""
    row = db.get(TxRow, tx_id)
    if row is None:
        raise HTTPException(404, "transaction_not_found")
    sids = _touched_stock_ids(db, row.items)
    # audits have no delete cascade — remove them explicitly (items cascade with the row)
    db.query(TransactionAudit).filter(TransactionAudit.transaction_id == tx_id).delete()
    db.delete(row)
    db.flush()  # items + row gone before the recount, so it excludes this order
    for sid in sids:
        stock = db.get(StockItem, sid)
        if stock is not None:
            _resync_stock_item(db, stock)
    db.commit()
    return None
