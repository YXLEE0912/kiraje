# OWNER: Person B
"""Trust checks: every RM figure is recomputed here in Python (hard rule — the
LLM never does money maths). A's parser (ilmu_parser.py) imports verify_order
and calls it on every OrderDraft; verify_receipt is the receipt counterpart
for ingest + the save path.

Design: complements ilmu_parser's own checks (stated-vs-computed total,
price-vs-catalogue, unknown product) — trust.py adds LINE-level verification,
paid-amount consistency, and duplicate detection, which the parser does not do.
All checks append human-readable strings to review_reasons; needs_review is
True iff reasons is non-empty. Parsing problems are never rejected — flagged.
"""
from __future__ import annotations

from app.schemas import OrderDraft, ReceiptDraft

TOL = 0.01  # sen tolerance for float comparisons


def _fmt(x: float) -> str:
    return f"RM{x:.2f}"


# ---------------------------------------------------------------- order checks

def check_line_totals(draft: OrderDraft) -> list[str]:
    """Each line: quantity × unitPrice must equal lineTotal (recomputed by the
    schema validator, so a mismatch here means a hand-edited/LLM-tampered draft)."""
    reasons = []
    for i in draft.items:
        expected = round(i.quantity * i.unit_price, 2)
        if abs((i.line_total or 0.0) - expected) > TOL:
            reasons.append(f"line total mismatch for {i.name}: "
                           f"{i.quantity} × {_fmt(i.unit_price)} = {_fmt(expected)}, got {_fmt(i.line_total or 0)}")
    return reasons


def check_order_total(draft: OrderDraft) -> list[str]:
    """Sum of line totals must equal the draft total (e.g. Customer C: said
    RM25, lines compute to RM30/36 — the classic trust-check catch)."""
    expected = round(sum(i.line_total or 0 for i in draft.items), 2)
    if abs((draft.total or 0.0) - expected) > TOL:
        reasons = [f"order total mismatch: lines sum to {_fmt(expected)}, draft says {_fmt(draft.total or 0)}"]
        return reasons
    return []


def check_paid_amount(draft: OrderDraft) -> list[str]:
    """paidAmount must be consistent with paymentStatus (contract: server clamps,
    so any violation is a tampered/edited draft worth flagging)."""
    total = draft.total or 0.0
    reasons = []
    if draft.payment_status == "paid" and abs(draft.paid_amount - total) > TOL:
        reasons.append(f"marked paid but paidAmount {_fmt(draft.paid_amount)} ≠ total {_fmt(total)}")
    if draft.payment_status == "unpaid" and draft.paid_amount > TOL:
        reasons.append(f"marked unpaid but paidAmount is {_fmt(draft.paid_amount)}")
    if draft.payment_status == "partial" and not (TOL < draft.paid_amount < total - TOL):
        reasons.append(f"marked partial but paidAmount {_fmt(draft.paid_amount)} is not between 0 and {_fmt(total)}")
    return reasons


def check_empty_items(draft: OrderDraft) -> list[str]:
    if not draft.items:
        return ["order has no items"]
    return []


def verify_order(draft: OrderDraft) -> OrderDraft:
    """Run all order checks; returns the draft with needs_review / review_reasons /
    math_verified updated. Never raises — a suspicious order is flagged, not rejected."""
    incoming = set(draft.review_reasons)          # parser-found reasons, kept as-is
    reasons = list(draft.review_reasons)
    for check in (check_empty_items, check_line_totals, check_order_total, check_paid_amount):
        reasons.extend(check(draft))
    seen: set = set()
    reasons = [r for r in reasons if not (r in seen or seen.add(r))]
    draft.review_reasons = reasons
    draft.needs_review = bool(reasons)
    # math_verified: False if the parser already found a maths problem OR one of OUR
    # checks found a mismatch (wording differs: "does not match" vs "mismatch").
    own_mismatch = any("mismatch" in r for r in reasons if r not in incoming)
    draft.math_verified = draft.math_verified and not own_mismatch
    return draft


# ---------------------------------------------------------------- receipt checks

def check_receipt_lines(draft: ReceiptDraft) -> list[str]:
    """v2 inventory receipt: when a line states quantity and unitPrice, the
    amount must equal quantity × unitPrice."""
    reasons = []
    for i, line in enumerate(draft.line_items, 1):
        if line.quantity is not None and line.unit_price is not None:
            expected = round(line.quantity * line.unit_price, 2)
            if abs(line.amount - expected) > TOL:
                reasons.append(f"receipt line {i} ({line.name}) amount mismatch: "
                               f"{line.quantity:g} × {_fmt(line.unit_price)} = {_fmt(expected)}, got {_fmt(line.amount)}")
    return reasons


def check_receipt_total(draft: ReceiptDraft) -> list[str]:
    expected = round(sum(l.amount for l in draft.line_items), 2)
    if abs((draft.total or 0.0) - expected) > TOL:
        return [f"receipt total mismatch: lines sum to {_fmt(expected)}, draft says {_fmt(draft.total or 0)}"]
    return []


def verify_receipt(draft: ReceiptDraft) -> ReceiptDraft:
    """All receipt checks. Keeps parser-found reasons (e.g. printed-total
    mismatch, unreadable date) and appends trust.py's own."""
    incoming = set(draft.review_reasons)
    reasons = list(draft.review_reasons)
    reasons.extend(check_receipt_lines(draft))
    reasons.extend(check_receipt_total(draft))
    seen: set = set()
    reasons = [r for r in reasons if not (r in seen or seen.add(r))]
    draft.review_reasons = reasons
    draft.needs_review = bool(reasons)
    own_mismatch = any("mismatch" in r for r in reasons if r not in incoming)
    draft.math_verified = draft.math_verified and not own_mismatch
    return draft


# ---------------------------------------------------------------- duplicates

def _order_sig(draft: OrderDraft) -> tuple:
    """Fingerprint of an order for duplicate detection: same customer, same
    item basket, same total, same day (raw text may differ — resend/retyped)."""
    basket = tuple(sorted((i.sku_id, i.quantity, round(i.unit_price, 2)) for i in draft.items))
    day = (draft.pickup_date.isoformat() if draft.pickup_date else "")
    return (draft.customer.lower().strip(), basket, round(draft.total or 0.0, 2), day)


def find_duplicate(draft: OrderDraft, previous: list[OrderDraft]) -> OrderDraft | None:
    """Return the earlier draft this duplicates, or None. Compares only against
    the same day+customer+basket; near-identical repeat orders within days are
    legitimate in this business, so only same-day duplicates are flagged."""
    sig = _order_sig(draft)
    for prev in previous:
        if _order_sig(prev) == sig:
            return prev
    return None


def verify_order_with_history(draft: OrderDraft, previous: list[OrderDraft]) -> OrderDraft:
    """verify_order + duplicate flagging against earlier drafts (same day).
    Used by the save path where the ledger history is available. Duplicate
    hits are recorded as a review reason; `duplicate_check_passed` lives on
    the saved Transaction (transactions.py maps it)."""
    dup = find_duplicate(draft, previous)
    result = verify_order(draft)
    if dup is not None:
        result.review_reasons = list(result.review_reasons) + [
            "possible duplicate: same customer, items and total as an earlier order today"]
        result.needs_review = True
    return result
