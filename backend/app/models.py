"""SQLAlchemy 2.0 tables. Privacy: customer alias only; no phone/IC/bank numbers.
Uploaded images are NOT stored; only the compressed receipt_thumbnail.
# ponytail: Numeric(10,2) on SQLite stores floats; switch to integer sen if rounding drift shows up.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "products"
    sku_id: Mapped[str] = mapped_column(String, primary_key=True)  # "choc-chip-big"
    name: Mapped[str] = mapped_column(String)  # "Chocolate Chip [Big]"
    base_name: Mapped[str] = mapped_column(String)
    variant: Mapped[str] = mapped_column(String)  # size: Big | Medium | Small | Regular
    group: Mapped[str] = mapped_column(String)  # jar | soft
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))
    estimated_cost: Mapped[float] = mapped_column(Numeric(10, 2))
    recipe: Mapped[Recipe | None] = relationship(back_populates="product", uselist=False)


class Ingredient(Base):
    __tablename__ = "ingredients"
    key: Mapped[str] = mapped_column(String, primary_key=True)  # "butter_g"
    label: Mapped[str] = mapped_column(String)
    unit: Mapped[str] = mapped_column(String)  # base unit: g | ml | pcs (recipe quantities use it too)
    unit_cost: Mapped[float] = mapped_column(Numeric(10, 4), default=0)  # latest cost per unit
    # Stock in `unit`. Entered manually by the seller; NOT auto-updated by receipts or baking.
    pantry_qty: Mapped[float] = mapped_column(Numeric(12, 3), default=0)


class Recipe(Base):
    __tablename__ = "recipes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku_id: Mapped[str] = mapped_column(ForeignKey("products.sku_id"), unique=True)
    product: Mapped[Product] = relationship(back_populates="recipe")
    ingredients: Mapped[list[RecipeIngredient]] = relationship(cascade="all, delete-orphan")


class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"
    recipe_id: Mapped[int] = mapped_column(ForeignKey("recipes.id"), primary_key=True)
    ingredient_key: Mapped[str] = mapped_column(ForeignKey("ingredients.key"), primary_key=True)
    quantity_per_unit: Mapped[float] = mapped_column(Float)


class Receipt(Base):
    __tablename__ = "receipts"
    id: Mapped[str] = mapped_column(String, primary_key=True)  # "#R-005", server-issued
    store_name: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)  # Ingredients | Packaging | Utilities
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
    name: Mapped[str] = mapped_column(String)
    amount: Mapped[float] = mapped_column(Numeric(10, 2))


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


class SellerProfile(Base):
    __tablename__ = "seller_profile"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)  # single row
    business_name: Mapped[str] = mapped_column(String)
    owner_alias: Mapped[str] = mapped_column(String)
    ssm_number: Mapped[str] = mapped_column(String)
    location: Mapped[str] = mapped_column(String)
    duitnow_id: Mapped[str] = mapped_column(String)  # business payee label shown to customers
    bank_name: Mapped[str] = mapped_column(String)
