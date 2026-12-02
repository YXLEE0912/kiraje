# OWNER: Person B
"""GET /api/bootstrap and GET /api/summary — the frontend's read-everything
endpoints. All money maths in Python (hard rule). The frontend refetches after
every save/PATCH, so keep these queries cheap (single joins, no N+1).

v2 reseller model: margins come from the linked StockItem's weighted-average
buy price; `prep` is deprecated (empty v1 shape) and `inventory` carries stock.
"""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import (
    Product, SellerProfile as SellerProfileRow, StockItem, Transaction as TxRow,
)
from app.routers.orders import to_transaction
from app.schemas import (
    BootstrapResponse, CatalogSku, DashboardSummary, ExpenseBreakdownItem,
    InventorySummary, PrepAndShoppingList, SellerProfile, SkuMargin,
    StockItem as StockItemSchema, StockSummaryItem, SummaryResponse, Transaction,
)

router = APIRouter(prefix="/api")

_EXPENSE_CATEGORIES = ["Inventory", "Ingredients", "Packaging", "Utilities"]

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _load_transactions(db: Session) -> list[TxRow]:
    return db.scalars(
        select(TxRow).options(joinedload(TxRow.items), joinedload(TxRow.receipt))
        .order_by(TxRow.created_at.asc(), TxRow.id.asc())
    ).unique().all()


def _seller(db: Session) -> SellerProfile:
    today = date.today()
    monthly = f"{_MONTHS[today.month - 1]} {today.year}"
    row = db.get(SellerProfileRow, 1)
    if row is None:  # unseeded DB: demo identity so the UI still renders
        return SellerProfile(
            business_name="Demo Home Bakery", owner_alias="Owner (Home Baker)",
            ssm_number="DEMO-0000-X", location="Shah Alam, Selangor",
            duit_now_id="DuitNow demo payee", bank_name="Demo Bank / eWallet",
            report_period_monthly=monthly, report_period_annual=f"FY {today.year}",
            report_period_weekly=None,
        )
    return SellerProfile(
        business_name=row.business_name, owner_alias=row.owner_alias,
        ssm_number=row.ssm_number, location=row.location,
        duit_now_id=row.duitnow_id, bank_name=row.bank_name,
        report_period_monthly=monthly, report_period_annual=f"FY {today.year}",
        report_period_weekly=None,
    )


def _catalog(db: Session) -> list[CatalogSku]:
    products = db.scalars(select(Product).order_by(Product.name)).all()
    stock = {s.id: s for s in db.scalars(select(StockItem)).all()}
    out = []
    for p in products:
        s = stock.get(p.stock_item_id)
        out.append(CatalogSku(
            sku_id=p.sku_id, name=p.name, base_name=p.base_name, size=p.variant,
            group=p.group, unit_price=float(p.unit_price),
            estimated_cost=float(s.estimated_cost) if s else float(p.estimated_cost),
            ingredients={},  # v2: deprecated, recipes removed
            stock_item_id=p.stock_item_id,
        ))
    return out


def _stock_items(db: Session) -> list[StockItemSchema]:
    return [StockItemSchema(
        stock_item_id=s.id, name=s.name, aliases=list(s.aliases or []),
        estimated_cost=float(s.estimated_cost), stock_qty=float(s.stock_qty),
        reorder_at=float(s.reorder_at),
    ) for s in db.scalars(select(StockItem).order_by(StockItem.name)).all()]


def _dashboard(rows: list[TxRow]) -> DashboardSummary:
    sales = [t for t in rows if t.type == "sale"]
    expenses = [t for t in rows if t.type == "expense"]
    collected = round(sum(float(t.paid_amount) for t in sales), 2)
    outstanding = round(sum(max(0.0, float(t.total_amount) - float(t.paid_amount))
                            for t in sales if t.payment_status != "paid"), 2)
    recorded = round(sum(float(t.total_amount) for t in expenses), 2)

    breakdown_sum = {c: 0.0 for c in _EXPENSE_CATEGORIES}
    for t in expenses:
        cat = t.expense_category if t.expense_category in breakdown_sum else "Ingredients"
        breakdown_sum[cat] += float(t.total_amount)
    total_exp = sum(breakdown_sum.values()) or 1.0
    breakdown = [ExpenseBreakdownItem(category=c, amount=round(breakdown_sum[c], 2),
                                      pct=round(breakdown_sum[c] / total_exp * 100))
                 for c in _EXPENSE_CATEGORIES]

    unpaid = [t for t in sales if t.payment_status != "paid"]
    now = datetime.now()
    txs = []
    for t in unpaid:
        tx = to_transaction(t)
        tx.pending_days = max(0, (now - t.created_at).days) if t.created_at else 0
        txs.append(tx)

    return DashboardSummary(
        money_collected=collected, outstanding=outstanding,
        recorded_expenses=recorded, cash_after_expenses=round(collected - recorded, 2),
        unpaid_orders=txs, unpaid_count=len(unpaid),
        needs_review_count=sum(1 for t in rows if t.needs_review),
        sales_count=len(sales), expenses_count=len(expenses), total_count=len(rows),
        expense_breakdown=breakdown,
    )


def _inventory(stock: list[StockItemSchema]) -> InventorySummary:
    summary_items = [StockSummaryItem(
        stock_item_id=s.stock_item_id, name=s.name, stock_qty=s.stock_qty,
        reorder_at=s.reorder_at, estimated_cost=s.estimated_cost,
    ) for s in stock]
    low = [s for s in summary_items if s.low_stock]
    return InventorySummary(
        stock_items=summary_items, low_stock=low,
        total_stock_value=round(sum(s.stock_qty * s.estimated_cost for s in summary_items), 2),
    )


def _margins(catalog: list[CatalogSku]) -> list[SkuMargin]:
    out = []
    for c in catalog:
        gross = round(c.unit_price - c.estimated_cost, 2)
        out.append(SkuMargin(
            sku_id=c.sku_id, name=c.name, base_name=c.base_name, size=c.size, group=c.group,
            unit_price=c.unit_price, estimated_cost=c.estimated_cost,
            gross_profit=gross,
            margin_pct=round(gross / c.unit_price * 100) if c.unit_price else 0,
            stock_item_id=c.stock_item_id,
        ))
    return out


def _fallback_summary() -> SummaryResponse:
    """Empty DB (unseeded install): serve A's v2 demo dataset so the UI renders
    before the seller's real data is seeded. Once rows exist, the DB is the
    single source of truth."""
    from app import stubs
    return stubs.SUMMARY


def _summary(db: Session) -> SummaryResponse:
    if db.scalar(select(func.count()).select_from(TxRow)) == 0:
        return _fallback_summary()
    rows = _load_transactions(db)
    stock = _stock_items(db)
    catalog = _catalog(db)
    return SummaryResponse(
        dashboard=_dashboard(rows),
        prep=PrepAndShoppingList(),  # deprecated v1 shape: empty lists
        inventory=_inventory(stock),
        margins=_margins(catalog),
    )


@router.get("/bootstrap", response_model=BootstrapResponse)
def bootstrap(db: Session = Depends(get_db)):
    if db.scalar(select(func.count()).select_from(TxRow)) == 0:
        from app import stubs
        return stubs.BOOTSTRAP
    rows = _load_transactions(db)
    stock = _stock_items(db)
    catalog = _catalog(db)
    return BootstrapResponse(
        transactions=[to_transaction(t) for t in rows],
        seller_profile=_seller(db),
        cookie_catalog=catalog,
        pantry_meta={},  # v2: deprecated, pantry removed
        stock_items=stock,
        summary=SummaryResponse(
            dashboard=_dashboard(rows),
            prep=PrepAndShoppingList(),
            inventory=_inventory(stock),
            margins=_margins(catalog),
        ),
    )


@router.get("/summary", response_model=SummaryResponse)
def summary(db: Session = Depends(get_db)):
    return _summary(db)
