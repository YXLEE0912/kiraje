# OWNER: Person B
"""Money & inventory maths (Person B). ILMU never computes a single RM figure —
every total, balance, margin and stock movement here is Python, unit-tested
against hand-calculated answers.

Extracted from routers/transactions.py and routers/dashboard.py so the maths
is testable independently of HTTP/DB layers.
"""
from __future__ import annotations

from app.schemas import CatalogSku, InventorySummary, StockItem as StockItemSchema, StockSummaryItem

TOL = 0.01  # sen tolerance


def _r(x: float) -> float:
    return round(float(x), 2)


def weighted_average(old_qty: float, old_cost: float, new_qty: float, new_cost: float) -> float:
    """New weighted-average buy price when new_qty units arrive at new_cost.
    (old 2 @ RM18 + new 20 @ RM12) / 22 = RM12.55. Zero total qty is invalid
    for averaging — callers guard against it."""
    total = old_qty + new_qty
    if total <= 0:
        raise ValueError("weighted_average requires positive total quantity")
    return _r((old_qty * old_cost + new_qty * new_cost) / total)


def gross_margin(unit_price: float, estimated_cost: float) -> tuple[float, int]:
    """(gross_profit, margin_pct) for one SKU: sell − buy, and % of sell price."""
    gross = _r(unit_price - estimated_cost)
    pct = round(gross / unit_price * 100) if unit_price else 0
    return gross, pct


def inventory_summary(stock: list[StockItemSchema]) -> InventorySummary:
    """v2 inventory block: stock levels, low-stock subset (stockQty <= reorderAt),
    total stock value = Σ stockQty × estimatedCost."""
    summary_items = [StockSummaryItem(
        stock_item_id=s.stock_item_id, name=s.name, stock_qty=s.stock_qty,
        reorder_at=s.reorder_at, estimated_cost=s.estimated_cost,
    ) for s in stock]
    low = [s for s in summary_items if s.low_stock]
    return InventorySummary(
        stock_items=summary_items, low_stock=low,
        total_stock_value=_r(sum(s.stock_qty * s.estimated_cost for s in summary_items)),
    )


def sku_margins(catalog: list[CatalogSku]) -> list[dict]:
    """Per-product margin dicts for the summary response."""
    out = []
    for c in catalog:
        gross, pct = gross_margin(c.unit_price, c.estimated_cost)
        out.append({
            "sku_id": c.sku_id, "name": c.name, "base_name": c.base_name,
            "size": c.size, "group": c.group, "unit_price": c.unit_price,
            "estimated_cost": c.estimated_cost, "gross_profit": gross,
            "margin_pct": pct, "stock_item_id": c.stock_item_id,
        })
    return out
