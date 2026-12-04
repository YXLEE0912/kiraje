# OWNER: Person B — tests for the Google-Form CSV ingest
from app.services.csv_import import parse_csv
from app.models import Product
from datetime import date

WEEK1 = """Timestamp,Customer Alias,Cookie SKUs & Sizes,Pickup Slot,Payment Method,Proof Link
2026-11-09 12:34,Customer A,M&M Chocolate Chip [Small] x2,FRIDAY (2PM - 5PM),Touch N Go,https://drive.google.com/a
2026-11-09 12:58,Customer B,Chocolate Chip [Medium] x1; Matcha Soft Cookie x1,FRIDAY (2PM - 5PM),TNG eWallet,
2026-11-09 19:41,Customer C,Unknown New Cookie x3,FRIDAY (2PM - 5PM),TNG eWallet,
"""


def products():
    return [
        Product(sku_id="mm-choc-small", name="M&M Chocolate Chip [Small]", base_name="M&M Chocolate Chip",
                variant="Small", group="jar", unit_price=10, estimated_cost=8),
        Product(sku_id="choc-chip-med", name="Chocolate Chip [Medium]", base_name="Chocolate Chip",
                variant="Medium", group="jar", unit_price=23, estimated_cost=18),
        Product(sku_id="soft-matcha", name="Matcha Soft Cookie", base_name="Matcha Soft",
                variant="Regular", group="soft", unit_price=6, estimated_cost=5),
    ]


def test_parse_week1_all_rows_and_matching():
    d = parse_csv(WEEK1, products())
    assert d.file_name == "orders.csv"
    assert len(d.rows) == 3
    a = d.rows[0]
    assert a.customer == "Customer A"
    assert len(a.items) == 1 and a.items[0].sku_id == "mm-choc-small" and a.items[0].quantity == 2
    assert a.items[0].unit_price == 10.0 and a.items[0].line_total == 20.0
    assert a.pickup_slot == "FRIDAY (2PM - 5PM)"
    assert a.payment_method == "Touch N Go"
    assert a.payment_status == "unpaid"  # method stated, payment not proven
    assert a.pickup_date == date(2026, 11, 9)
    b = d.rows[1]
    assert [i.sku_id for i in b.items] == ["choc-chip-med", "soft-matcha"]
    assert b.total == 29.0  # 23 + 6


def test_unmatched_item_flagged_not_dropped():
    d = parse_csv(WEEK1, products())
    c = d.rows[2]
    assert c.items[0].sku_id == "" and c.items[0].name == "Unknown New Cookie"
    assert c.needs_review and any("not in catalog" in r for r in c.review_reasons)


def test_matched_rows_clean():
    d = parse_csv(WEEK1, products())
    assert all(not r.needs_review for r in d.rows[:2])
