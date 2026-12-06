"""SQLAlchemy 2.0 tables. Privacy: customer alias only; no phone/IC/bank numbers.
Uploaded images are NOT stored; only the compressed receipt_thumbnail.

v2 (reseller model): recipes / recipe_ingredients / ingredients are REMOVED — the seller
buys finished cookies from a supplier and resells them. A stock_items table replaces them
and products point at the stock item they resell. The live DB needs a one-time
`scripts/reset_db.py --recreate --confirm` (see DEPLOY.md).
# ponytail: Numeric(10,2) on SQLite stores floats; switch to integer sen if rounding drift shows up.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class StockItem(Base):
    """v2: what the seller buys. The supplier bills by SIZE (Small RM8, Medium RM18, ...),
    so stock items are size-based, not flavour-based."""
    __tablename__ = "stock_items"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # "jar-medium"
    name: Mapped[str] = mapped_column(String)  # "Jar Medium"
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)  # ["Medium", "M", "Med"]
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0)  # weighted-average buy price
    stock_qty: Mapped[float] = mapped_column(Numeric(12, 2), default=0)  # units on hand (may go < 0)
    reorder_at: Mapped[float] = mapped_column(Numeric(12, 2), default=0)  # low-stock threshold
    # v2 edit support: stock/cost BEFORE any receipts, so a receipt edit can recompute
    # the weighted-average cost exactly from history. Needs DB recreate (create_all
    # won't ALTER existing tables) — set by seed.py.
    opening_qty: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    opening_cost: Mapped[float | None] = mapped_column(Numeric(10, 2))  # null -> estimated_cost fallback
    products: Mapped[list[Product]] = relationship(back_populates="stock_item")


class Product(Base):
    __tablename__ = "products"
    sku_id: Mapped[str] = mapped_column(String, primary_key=True)  # "choc-chip-med"
    name: Mapped[str] = mapped_column(String)  # "Chocolate Chip [Medium]"
    base_name: Mapped[str] = mapped_column(String)
    variant: Mapped[str] = mapped_column(String)  # size: Big | Medium | Small | Regular
    group: Mapped[str] = mapped_column(String)  # jar | soft
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2))
    stock_item_id: Mapped[str | None] = mapped_column(ForeignKey("stock_items.id"))  # v2
    stock_item: Mapped[StockItem | None] = relationship(back_populates="products")


class Receipt(Base):
    __tablename__ = "receipts"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # "#R-005", server-issued
    store_name: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)  # Inventory | Ingredients | Packaging | Utilities
    receipt_no: Mapped[str | None] = mapped_column(String)  # v2: supplier invoice number, nullable
    receipt_date: Mapped[date] = mapped_column(Date)
    total: Mapped[float] = mapped_column(Numeric(10, 2))
    receipt_thumbnail: Mapped[str | None] = mapped_column(Text)  # compressed data URL
    math_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    items: Mapped[list[ReceiptItem]] = relationship(cascade="all, delete-orphan")


class ReceiptItem(Base):
    __tablename__ = "receipt_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    receipt_id: Mapped[str] = mapped_column(ForeignKey("receipts.id"))
    name: Mapped[str] = mapped_column(String)  # rawName as printed, e.g. "Medium"
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    stock_item_id: Mapped[str | None] = mapped_column(ForeignKey("stock_items.id"))  # v2
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 2))  # v2: units bought
    unit_price: Mapped[float | None] = mapped_column(Numeric(10, 2))  # v2: per-unit buy price


class Transaction(Base):
    __tablename__ = "transactions"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # "TX-2026-1101", server-issued
    type: Mapped[str] = mapped_column(String)  # sale | expense
    counterparty: Mapped[str] = mapped_column(String)  # customer ALIAS / supplier
    occurred_on: Mapped[date] = mapped_column(Date)  # frontend `date` + `month` derive from this
    pickup_slot: Mapped[str | None] = mapped_column(String)
    pickup_date: Mapped[date | None] = mapped_column(Date)
    is_upcoming_pickup: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_method: Mapped[str | None] = mapped_column(String)
    item_summary: Mapped[str] = mapped_column(Text)
    total_amount: Mapped[float] = mapped_column(Numeric(10, 2))
    paid_amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    payment_status: Mapped[str] = mapped_column(String)  # paid | partial | unpaid
    # v2.2: sales-only fulfilment lifecycle (Prep List). pending = not yet made/packed,
    # still in the prep list; completed = stock deducted. NULL for expenses.
    fulfillment_status: Mapped[str | None] = mapped_column(String)  # pending | completed
    expense_category: Mapped[str | None] = mapped_column(String)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_type: Mapped[str] = mapped_column(String)  # InputSource wire value
    input_method_label: Mapped[str] = mapped_column(String)
    raw_text: Mapped[str | None] = mapped_column(Text)
    math_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    trust_check_summary: Mapped[str] = mapped_column(Text, default="")
    duplicate_check_passed: Mapped[bool] = mapped_column(Boolean, default=True)
    receipt_id: Mapped[str | None] = mapped_column(ForeignKey("receipts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    paid_at: Mapped[datetime | None] = mapped_column(DateTime)  # null unless fully paid
    items: Mapped[list[TransactionItem]] = relationship(cascade="all, delete-orphan")
    receipt: Mapped[Receipt | None] = relationship()
    audits: Mapped[list[TransactionAudit]] = relationship()  # v2: seller-edit trail
    # pendingDays is derived (now - created_at) while unpaid; proofImage is never stored.


class TransactionItem(Base):
    __tablename__ = "transaction_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"))
    sku_id: Mapped[str] = mapped_column(String)  # not FK: unmatched LLM items keep their own name
    name: Mapped[str] = mapped_column(String)
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))
    line_total: Mapped[float] = mapped_column(Numeric(10, 2))


class TransactionAudit(Base):
    """One row per seller edit via PATCH /api/transactions/{tx_id}: what changed,
    old → new. Timestamped; appended (never rewritten)."""
    __tablename__ = "transaction_audit"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[str] = mapped_column(ForeignKey("transactions.id"), index=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    summary: Mapped[str] = mapped_column(Text)  # "Seller updated order: Matcha Soft Cookie 3 → 4"
    field: Mapped[str] = mapped_column(String)  # "items" | "payment" | "receipt_lines" | ...
    old_value: Mapped[str | None] = mapped_column(Text)  # JSON snapshot of the field before
    new_value: Mapped[str | None] = mapped_column(Text)  # JSON snapshot after


class SellerProfile(Base):
    __tablename__ = "seller_profile"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)  # single row
    business_name: Mapped[str] = mapped_column(String)
    owner_alias: Mapped[str] = mapped_column(String)
    ssm_number: Mapped[str] = mapped_column(String)
    location: Mapped[str] = mapped_column(String)
    duitnow_id: Mapped[str] = mapped_column(String)  # business payee label shown to customers
    bank_name: Mapped[str] = mapped_column(String)
