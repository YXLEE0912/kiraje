# OWNER: Person A
"""Wipe test data before the real user starts: deletes transactions, transaction
items, receipts and receipt items, but KEEPS products, recipes, ingredients and
the seller profile.

Usage (local):  .venv/Scripts/python.exe scripts/reset_db.py --confirm
Usage (Railway shell):  python scripts/reset_db.py --confirm
Refuses to run without --confirm.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import SessionLocal, init_db  # noqa: E402
from app.models import Receipt, ReceiptItem, Transaction, TransactionItem  # noqa: E402

TO_DELETE = [TransactionItem, Transaction, ReceiptItem, Receipt]
KEEP = ["products", "recipes", "recipe_ingredients", "ingredients", "seller_profile"]


def counts(db) -> dict[str, int]:
    from sqlalchemy import func, select
    return {m.__tablename__: db.scalar(select(func.count()).select_from(m))
            for m in [TransactionItem, Transaction, ReceiptItem, Receipt]}


def main() -> int:
    if "--confirm" not in sys.argv:
        print("Refusing to run: pass --confirm to delete all transactions and receipts.")
        print("Keeps: " + ", ".join(KEEP))
        return 1
    init_db()
    with SessionLocal() as db:
        before = counts(db)
        for model in TO_DELETE:  # children first
            db.query(model).delete()
        db.commit()
        after = counts(db)
    print("table                before  after")
    for table in before:
        print(f"{table:<20}{before[table]:>7}{after[table]:>7}")
    print("kept: " + ", ".join(KEEP))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
