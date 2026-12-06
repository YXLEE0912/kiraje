# OWNER: Person B
"""Seed products, stock items, seller profile and demo ledger data from
seed_data.json (v2 reseller model: no recipes — stock is tracked BY SIZE).

Usage (local):    .venv/Scripts/python.exe seed.py            # from backend/
Usage (Railway):  python seed.py
Idempotent: existing rows are updated, missing rows inserted; demo
transactions/receipts are only inserted if their id is absent, so re-running
never duplicates. Demo data in seed_data.json is PLACEHOLDER — swap in the
seller's real wholesale prices before the real-data session (never commit
real customer names; aliases only).
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import (  # noqa: E402
    Product, Receipt, ReceiptItem, SellerProfile, StockItem,
    Transaction as TxRow, TransactionItem,
)

DATA_FILE = Path(__file__).resolve().parent / "seed_data.json"
DEMO_FILE = Path(__file__).resolve().parent / "seed_data.demo.json"


def _r(x: float) -> float:
    return round(float(x), 2)


def _parse_dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def seed(db, data_file: Path = DATA_FILE) -> dict[str, int]:
    """data_file: seed_data.json (real) by default; tests pass DEMO_FILE for
    the demo ledger rows they hand-calculate against."""
    data = json.loads(data_file.read_text(encoding="utf-8"))

    # ---- seller profile (single row)
    sp = data["seller_profile"]
    row = db.get(SellerProfile, 1) or SellerProfile(id=1)
    for k, v in sp.items():
        if v is not None or getattr(row, k, None) is None:
            setattr(row, k, v)
    db.add(row)

    # ---- stock items (what the seller buys, keyed by size)
    for s in data["stock_items"]:
        obj = db.get(StockItem, s["id"]) or StockItem(id=s["id"])
        obj.name = s["name"]
        obj.aliases = s.get("aliases", [])
        obj.estimated_cost = _r(s["estimated_cost"])
        obj.stock_qty = s.get("stock_qty", 0)
        obj.reorder_at = s.get("reorder_at", 0)
        # v2 edit support: opening position (pre-receipt stock/cost) so receipt
        # edits can recompute the weighted average exactly. Defaults: stock_qty
        # at the same cost when not given (seeded stock IS the opening position).
        obj.opening_qty = s.get("opening_qty", s.get("stock_qty", 0))
        obj.opening_cost = s.get("opening_cost", s["estimated_cost"])
        db.add(obj)

    # ---- products (what customers order, linked to the stock item they resell)
    for p in data["products"]:
        obj = db.get(Product, p["sku_id"]) or Product(sku_id=p["sku_id"])
        obj.name = p["name"]
        obj.base_name = p["base_name"]
        obj.variant = p["variant"]
        obj.group = p["group"]
        obj.unit_price = _r(p["unit_price"])
        obj.stock_item_id = p.get("stock_item_id")
        # estimated_cost mirrors the linked stock item's buy price
        si = db.get(StockItem, p["stock_item_id"]) if p.get("stock_item_id") else None
        obj.estimated_cost = _r(si.estimated_cost) if si else 0.0
        db.add(obj)

    # ---- demo inventory receipt + stock bump (skipped if already seeded)
    n_new = 0
    dr = data.get("demo_receipt")
    if dr and not db.get(Receipt, dr["id"]):
        lines = dr["line_items"]
        total = _r(sum(_r(l["quantity"] * l["unit_price"]) for l in lines))
        receipt = Receipt(
            id=dr["id"], store_name=dr["store_name"], category=dr.get("category", "Inventory"),
            receipt_no=dr.get("receipt_no"), receipt_date=date.fromisoformat(dr["receipt_date"]),
            total=total, math_verified=True, created_at=_parse_dt(dr.get("created_at")),
        )
        db.add(receipt)
        for l in lines:
            db.add(ReceiptItem(receipt_id=dr["id"], name=l["name"], amount=_r(l["quantity"] * l["unit_price"]),
                               stock_item_id=l.get("stock_item_id"), quantity=l["quantity"],
                               unit_price=_r(l["unit_price"])))
        tx = TxRow(id=f"TX-{dr['id'].lstrip('#R')}" if False else _demo_tx_id(dr["id"]),
                   type="expense", counterparty=dr["store_name"], occurred_on=date.fromisoformat(dr["receipt_date"]),
                   item_summary=", ".join(f"{l['name']} × {l['quantity']}" for l in lines),
                   total_amount=total, paid_amount=total if dr.get("paid") else 0,
                   payment_status="paid" if dr.get("paid") else "unpaid",
                   expense_category=dr.get("category", "Inventory"),
                   needs_review=False, source_type="receipt_ocr",
                   input_method_label=f"Receipt OCR ({dr['id']})", receipt_id=dr["id"],
                   trust_check_summary=f"Receipt Sum Verified: {len(lines)} lines = RM{total:.2f} ✓ Verified",
                   duplicate_check_passed=True, math_verified=True,
                   created_at=_parse_dt(dr.get("created_at")),
                   paid_at=_parse_dt(dr.get("created_at")) if dr.get("paid") else None)
        db.add(tx)
        n_new += 1

    # ---- demo orders (skipped if already seeded)
    for o in data.get("demo_orders", []):
        if db.get(TxRow, o["id"]):
            continue
        items = []
        for it in o["items"]:
            prod = db.get(Product, it["sku_id"])
            items.append({
                "sku_id": it["sku_id"],
                "name": prod.name if prod else it["sku_id"],
                "quantity": it["quantity"],
                "unit_price": _r(it["unit_price"]),
            })
        total = _r(sum(i["quantity"] * i["unit_price"] for i in items))
        stated = o.get("stated_total")
        math_ok = stated is None or abs(stated - total) < 0.01
        reasons = [] if math_ok else [f"Stated total RM{stated:.2f} does not match computed RM{total:.2f}"]
        tx = TxRow(
            id=o["id"], type="sale", counterparty=o["counterparty"],
            occurred_on=date.fromisoformat(o["occurred_on"]),
            pickup_slot=o.get("pickup_slot"), is_upcoming_pickup=bool(o.get("pickup_slot")),
            payment_method=o.get("payment_method", "Pending Transfer"),
            item_summary=", ".join(f"{i['name']} × {i['quantity']}" for i in items),
            total_amount=total,
            paid_amount=total if o.get("paid") else 0.0,
            payment_status="paid" if o.get("paid") else "unpaid",
            # v2.2: seeded demo stock already excludes ALL demo orders' sales
            # (seed stock_qty is the ground truth), so seeded orders are all
            # 'completed' by default — pass "fulfillment": "pending" to put an
            # order in the Prep List demo WITHOUT stock impact.
            fulfillment_status=o.get("fulfillment", "completed"),
            needs_review=not math_ok, review_reasons=reasons,
            source_type=o.get("input_source", "whatsapp_text"),
            input_method_label=o.get("input_method_label", "WhatsApp Text Parse"),
            raw_text=o.get("raw_text"),
            math_verified=math_ok,
            trust_check_summary=" + ".join(f"{i['quantity']} × RM{i['unit_price']:.2f}" for i in items)
                               + f" = RM{total:.2f} " + ("✓ Verified" if math_ok else "✗ Mismatch"),
            duplicate_check_passed=True,
            created_at=_parse_dt(o.get("created_at")),
            paid_at=_parse_dt(o.get("created_at")) if o.get("paid") else None,
        )
        db.add(tx)
        for i in items:
            db.add(TransactionItem(transaction_id=o["id"], sku_id=i["sku_id"], name=i["name"],
                                   quantity=i["quantity"], unit_price=i["unit_price"],
                                   line_total=_r(i["quantity"] * i["unit_price"])))
        n_new += 1

    db.commit()
    from sqlalchemy import func, select
    return {m.__tablename__: db.scalar(select(func.count()).select_from(m))
            for m in [Product, StockItem, TxRow, Receipt]}


def _demo_tx_id(receipt_id: str) -> str:
    # "#R-005" -> "TX-2026-R005" keeps demo ids unique without colliding with orders
    return "TX-2026-" + receipt_id.lstrip("#")


def main() -> int:
    data_file = DEMO_FILE if "--demo" in sys.argv else DATA_FILE
    init_db()
    with SessionLocal() as db:
        counts = seed(db, data_file)
    print("seeded — table counts:")
    for table, n in counts.items():
        print(f"  {table:<20}{n:>5}")
    print("done. " + ("DEMO dataset (seed_data.demo.json)" if data_file == DEMO_FILE else "REAL seller data (seed_data.json)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
