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
from app.services.calc import inventory_summary as calc_inventory, sku_margins as calc_sku_margins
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
    return calc_inventory(stock)


def _margins(catalog: list[CatalogSku]) -> list[SkuMargin]:
    return [SkuMargin(**m) for m in calc_sku_margins(catalog)]


def _fallback_summary() -> SummaryResponse:
    """Empty DB (unseeded install): serve A's v2 demo dataset so the UI renders
    before the seller's real data is seeded. Once rows exist, the DB is the
    single source of truth."""
    from app import stubs
    return stubs.SUMMARY


def _is_unseeded(db: Session) -> bool:
    """Demo-fallback ONLY for a genuinely unseeded install: no transactions AND
    no stock items. A seeded production DB (real catalog, empty ledger before
    the seller's first order) must show its real empty state, not demo data."""
    tx_count = db.scalar(select(func.count()).select_from(TxRow)) or 0
    if tx_count > 0:
        return False
    stock_count = db.scalar(select(func.count()).select_from(StockItem)) or 0
    return stock_count == 0


def _pack_queue(rows: list[TxRow]) -> tuple[list[dict], int]:
    """v2.2 Prep List = items summed across ALL sales orders with fulfillmentStatus
    'pending', regardless of payment status (paid or unpaid) or pickup date.
    Item shape: {skuId, name, quantity, slots[]} (v1 bakeQueue shape)."""
    totals: dict[tuple[str, str], dict] = {}
    active = 0
    for t in rows:
        if t.type != "sale" or t.fulfillment_status != "pending":
            continue
        active += 1
        for item in t.items:
            key = (item.sku_id or item.name, item.name)
            e = totals.setdefault(key, {"skuId": item.sku_id or "", "name": item.name,
                                        "quantity": 0, "slots": set()})
            e["quantity"] += item.quantity
            if t.pickup_slot:
                e["slots"].add(t.pickup_slot)
    queue = [{"skuId": k[0], "name": v["name"], "quantity": v["quantity"],
              "slots": sorted(v["slots"])}
             for k, v in sorted(totals.items(), key=lambda kv: -kv[1]["quantity"])]
    return queue, active


def _summary(db: Session) -> SummaryResponse:
    if _is_unseeded(db):
        return _fallback_summary()
    rows = _load_transactions(db)
    stock = _stock_items(db)
    catalog = _catalog(db)
    queue, active = _pack_queue(rows)
    return SummaryResponse(
        dashboard=_dashboard(rows),
        prep=PrepAndShoppingList(active_orders_count=active, bake_queue=queue),
        inventory=_inventory(stock),
        margins=_margins(catalog),
    )


@router.get("/bootstrap", response_model=BootstrapResponse)
def bootstrap(db: Session = Depends(get_db)):
    if _is_unseeded(db):
        from app import stubs
        return stubs.BOOTSTRAP
    rows = _load_transactions(db)
    stock = _stock_items(db)
    catalog = _catalog(db)
    queue, active = _pack_queue(rows)
    return BootstrapResponse(
        transactions=[to_transaction(t) for t in rows],
        seller_profile=_seller(db),
        cookie_catalog=catalog,
        pantry_meta={},  # v2: deprecated, pantry removed
        stock_items=stock,
        summary=SummaryResponse(
            dashboard=_dashboard(rows),
            prep=PrepAndShoppingList(active_orders_count=active, bake_queue=queue),
            inventory=_inventory(stock),
            margins=_margins(catalog),
        ),
    )


@router.get("/summary", response_model=SummaryResponse)
def summary(db: Session = Depends(get_db)):
    return _summary(db)
