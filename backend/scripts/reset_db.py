# OWNER: Person A
"""DB maintenance.

Default (v1 behaviour): wipe test data before the real user starts — deletes
transactions, transaction items, receipts and receipt items, but KEEPS products,
stock items and the seller profile.

--recreate: drop EVERY table and recreate the schema from app/models.py. Needed for
the v2 reseller model (recipes/ingredients tables removed, stock_items added) because
create_all never alters existing tables. Run once on Railway after the v2 deploy
(see DEPLOY.md), then re-seed.

Usage (local):     .venv/Scripts/python.exe scripts/reset_db.py --confirm
                  .venv/Scripts/python.exe scripts/reset_db.py --recreate --confirm
Usage (Railway):   python scripts/reset_db.py --recreate --confirm
Refuses to run without --confirm. --recreate drops EVERY table (all rows lost) and
recreates the schema from app/models.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import SessionLocal, engine, init_db  # noqa: E402
from app.models import Receipt, ReceiptItem, StockItem, Transaction, TransactionItem  # noqa: E402

TO_DELETE = [TransactionItem, Transaction, ReceiptItem, Receipt]
KEEP = ["products", "stock_items", "seller_profile"]


def counts(db) -> dict[str, int]:
    from sqlalchemy import func, select
    return {m.__tablename__: db.scalar(select(func.count()).select_from(m))
            for m in [TransactionItem, Transaction, ReceiptItem, Receipt]}


def wipe_test_data() -> int:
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


def recreate() -> int:
    """Drop all tables, recreate from models. EVERYTHING is lost, including products
    and the seller profile — re-seed afterwards."""
    from sqlalchemy import text

    from app.models import Base

    dropped: list[str] = []
    if engine.url.get_backend_name() == "sqlite":
        with engine.connect() as conn:
            dropped = [row[0] for row in conn.execute(text(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ))]

    Base.metadata.drop_all(engine)
    init_db()  # create_all from the current models

    dropped = dropped or sorted(Base.metadata.tables)
    print("dropped tables: " + ", ".join(sorted(dropped)) + " (rows lost: ALL)")
    print("recreated from app/models.py — re-seed products, stock items and seller profile.")
    return 0


def main() -> int:
    if "--recreate" in sys.argv:
        if "--confirm" not in sys.argv:
            print("Refusing to --recreate: pass --confirm to drop ALL tables and lose every row.")
            return 1
        return recreate()
    if "--confirm" not in sys.argv:
        print("Refusing to run: pass --confirm to delete all transactions and receipts.")
        print("For a full schema rebuild (v2): scripts/reset_db.py --recreate --confirm")
        print("Keeps: " + ", ".join(KEEP))
        return 1
    return wipe_test_data()


if __name__ == "__main__":
    raise SystemExit(main())
