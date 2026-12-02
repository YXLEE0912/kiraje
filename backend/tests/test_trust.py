# OWNER: Person B — unit tests for services/trust.py
import pytest

from app.schemas import OrderDraft, OrderLineItem, ReceiptDraft, ReceiptLineItem
from app.services import trust
from app.services.trust import (
    check_line_totals, check_order_total, check_paid_amount, find_duplicate,
    verify_order, verify_order_with_history, verify_receipt,
)


def item(sku="choc-chip-med", qty=2, price=23.0):
    return OrderLineItem(sku_id=sku, name="Chocolate Chip [Medium]", quantity=qty, unit_price=price)


def order(items=None, status="unpaid", paid=0.0, customer="Customer B", pickup_date=None, total=None):
    if items is None:
        items = [item()]
    d = OrderDraft(
        customer=customer, pickup_slot="Friday 12PM–3PM", payment_status=status, paid_amount=paid,
        input_source="whatsapp_text", raw_proof_text="x", items=items,
        pickup_date=pickup_date,
    )
    if total is not None:
        d.total = total
    return d


def receipt(lines, total=None):
    d = ReceiptDraft(receipt_id="#R-001", store_name="Supplier", date="1 Dec 2026",
                     category="Inventory", line_items=lines)
    if total is not None:  # simulate a tampered/stated total
        d.total = total
    return d


# ---------------------------------------------------------------- line totals

def test_line_totals_pass():
    d = order()
    assert check_line_totals(d) == []
    assert check_line_totals(order(items=[item(qty=3, price=12.0)])) == []   # 36.00


def test_line_totals_catch_tampered_draft():
    d = order()
    d.items[0].line_total = 40.0  # mutated AFTER draft validation (save-path edit)
    reasons = check_line_totals(d)
    assert len(reasons) == 1 and "line total mismatch" in reasons[0]


def test_line_totals_sen_tolerance():
    near = item(qty=3, price=10.33)
    near.line_total = 30.99  # 3×10.33 = 30.99 exactly; 1-sen drift passes
    assert check_line_totals(order(items=[near])) == []


# ---------------------------------------------------------------- order total / paid

def test_order_total_pass():
    assert check_order_total(order()) == []


def test_order_total_catch_mismatch():
    d = order(total=25.0)  # Customer C case: lines sum to 46, stated 25
    reasons = check_order_total(d)
    assert reasons and "RM46.00" in reasons[0] and "RM25.00" in reasons[0]


def test_paid_amount_consistency():
    assert check_paid_amount(order(status="paid", paid=46.0)) == []
    assert check_paid_amount(order(status="unpaid", paid=0.0)) == []
    assert check_paid_amount(order(status="partial", paid=20.0)) == []
    assert check_paid_amount(order(status="paid", paid=20.0))       # paid ≠ total
    assert check_paid_amount(order(status="unpaid", paid=10.0))     # unpaid but money paid
    assert check_paid_amount(order(status="partial", paid=46.0))    # "partial" = full


# ---------------------------------------------------------------- verify_order

def test_verify_order_clean_draft_untouched():
    d = order()
    d.math_verified = True  # parser sets this before calling verify_order
    verify_order(d)
    assert not d.needs_review and d.review_reasons == [] and d.math_verified


def test_verify_order_keeps_parser_reasons_and_flags():
    d = order()
    d.math_verified = True
    d.review_reasons = ["unknown product: Kek Lapis Pandan"]  # parser-found
    verify_order(d)
    assert d.needs_review and len(d.review_reasons) == 1
    assert d.math_verified  # parser reason isn't a maths mismatch


def test_verify_order_mismatch_clears_math_verified():
    d = order(total=25.0)
    verify_order(d)
    assert d.needs_review and not d.math_verified
    assert any("mismatch" in r for r in d.review_reasons)


def test_verify_order_empty_items():
    d = order(items=[])
    verify_order(d)
    assert d.needs_review and any("no items" in r for r in d.review_reasons)


def test_verify_order_never_raises_on_garbage():
    d = order()
    d.total = None
    verify_order(d)  # flags something, raises nothing
    assert d.needs_review


# ---------------------------------------------------------------- receipts

def line(name="Medium", qty=6, price=18.0, amount=None):
    return ReceiptLineItem(name=name, stock_item_id="jar-medium",
                           quantity=qty, unit_price=price, amount=amount or qty * price)


def test_receipt_lines_pass():
    assert verify_receipt(receipt([line(), line("Small", 10, 8.0)])).review_reasons == []


def test_receipt_line_qty_price_mismatch():
    d = receipt([line(qty=6, price=18.0, amount=100.0)])  # should be 108
    r = verify_receipt(d)
    assert r.needs_review and any("receipt line 1" in x for x in r.review_reasons)
    assert not r.math_verified


def test_receipt_lines_without_qty_skip_check():
    # old-style line: amount only, no quantity — nothing to verify per line
    d = receipt([ReceiptLineItem(name="Misc", amount=15.0)])
    assert verify_receipt(d).review_reasons == []


def test_receipt_total_mismatch():
    d = receipt([line(), line("Small", 10, 8.0)])
    d.total = 999.0
    r = verify_receipt(d)
    assert any("receipt total mismatch" in x for x in r.review_reasons)


def test_verify_receipt_keeps_parser_reasons():
    d = receipt([line()])
    d.review_reasons = ["printed total missing or unreadable"]
    r = verify_receipt(d)
    assert r.needs_review and len(r.review_reasons) == 1
    assert not r.math_verified  # parser said mismatch already


# ---------------------------------------------------------------- duplicates

def test_duplicate_same_day_same_basket():
    a = order(customer="Customer B", pickup_date="2026-12-04")
    b = order(customer="customer b", pickup_date="2026-12-04")  # alias case/space
    assert find_duplicate(b, [a]) is a


def test_not_duplicate_different_day():
    a = order(customer="Customer B", pickup_date="2026-12-04")
    b = order(customer="Customer B", pickup_date="2026-12-11")  # next week — legitimate repeat
    assert find_duplicate(b, [a]) is None


def test_not_duplicate_different_items_or_total():
    a = order(customer="Customer B", pickup_date="2026-12-04")
    b = order(items=[item(qty=3)], customer="Customer B", pickup_date="2026-12-04")
    c = order(customer="Customer B", pickup_date="2026-12-04", total=99.0)
    assert find_duplicate(b, [a]) is None
    assert find_duplicate(c, [a]) is None


def test_verify_with_history_sets_duplicate_flag():
    a = order(customer="Customer B", pickup_date="2026-12-04")
    b = order(customer="Customer B", pickup_date="2026-12-04")
    r = verify_order_with_history(b, [a])
    assert r.needs_review
    assert any("duplicate" in x for x in r.review_reasons)


def test_verify_with_history_clean():
    a = order(customer="Customer A", pickup_date="2026-12-04")
    b = order(customer="Customer B", pickup_date="2026-12-04")
    r = verify_order_with_history(b, [a])
    assert not r.needs_review


# ---------------------------------------------------------------- integration hook

def test_ilmu_parser_uses_real_trust_service(monkeypatch):
    """A's parser imports verify_order from trust.py once it exists — prove the
    wired path flags a bad draft end-to-end via build_order_draft."""
    from app.services.ilmu_parser import build_order_draft
    parsed = {"customer": "Customer C", "items": [
        {"skuId": "choc-chip-small", "name": "Chocolate Chip [Small]", "quantity": 3, "unitPrice": 12.0}],
        "paymentStatus": "unpaid"}
    d = build_order_draft(parsed, "choc chip small x3, total RM25", "whatsapp_text", [])
    assert d.needs_review                      # parser's stated-total reason
    assert any("RM25.00" in r for r in d.review_reasons)
    assert not d.math_verified
