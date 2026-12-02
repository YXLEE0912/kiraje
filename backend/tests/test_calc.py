# OWNER: Person B — unit tests for services/calc.py, every number hand-calculated
#
# Weighted average, two purchases (jar-medium, the session's exact flow):
#   start:            2 units  @ RM18.00
#   purchase 1: +20 @ RM12 -> (2×18 + 20×12)/22        = RM12.5454…  -> RM12.55
#   purchase 2: +10 @ RM15 -> (22×12.55 + 10×15)/32    = RM13.3156…  -> RM13.32
#   (test uses the ROUNDED step-1 value as the stored cost, matching how the
#    router persists stock.estimated_cost between receipts)
#
# Margins (real seed data):
#   choc-chip-med: sell RM23, buy RM18  -> gross 5.00,  pct round(5/23*100)=22
#   soft-red-velvet: sell RM6, buy RM5  -> gross 1.00,  pct 17
#   zero-price guard: sell 0 -> pct 0 (no ZeroDivisionError)
import pytest

from app.schemas import CatalogSku, StockItem as StockItemSchema
from app.services.calc import gross_margin, inventory_summary, sku_margins, weighted_average


# ---------------------------------------------------------------- weighted average

def test_weighted_average_single_purchase():
    assert weighted_average(2, 18.0, 20, 12.0) == 12.55


def test_weighted_average_two_purchases_consecutive():
    after_first = weighted_average(2, 18.0, 20, 12.0)          # 12.55 (rounded, as stored)
    after_second = weighted_average(22, after_first, 10, 15.0)
    assert after_second == 13.32


def test_weighted_average_exact_when_divisible():
    assert weighted_average(10, 8.0, 10, 12.0) == 10.0         # (80+120)/20


def test_weighted_average_zero_old_stock():
    assert weighted_average(0, 0.0, 6, 4.0) == 4.0             # first-ever purchase


def test_weighted_average_rejects_empty():
    with pytest.raises(ValueError):
        weighted_average(0, 0.0, 0, 10.0)


# ---------------------------------------------------------------- margins

def test_gross_margin_jar_medium():
    assert gross_margin(23.0, 18.0) == (5.0, 22)


def test_gross_margin_red_velvet():
    assert gross_margin(6.0, 5.0) == (1.0, 17)                 # round(1/6*100)=17


def test_gross_margin_zero_price_guard():
    assert gross_margin(0.0, 5.0) == (-5.0, 0)                 # no crash, pct 0


# ---------------------------------------------------------------- inventory summary

def _stock(sid, qty, reorder, cost):
    return StockItemSchema(stock_item_id=sid, name=sid, estimated_cost=cost,
                           stock_qty=qty, reorder_at=reorder)


def test_inventory_summary_low_stock_and_value():
    stock = [_stock("jar-small", 6, 6, 8.0),      # 6 <= 6 -> low
             _stock("jar-medium", 2, 4, 18.0),    # low
             _stock("jar-big", 5, 3, 27.0)]       # fine
    inv = inventory_summary(stock)
    assert inv.total_stock_value == round(6 * 8 + 2 * 18 + 5 * 27, 2)   # 243.00
    assert {s.stock_item_id for s in inv.low_stock} == {"jar-small", "jar-medium"}
    assert all(s.low_stock for s in inv.low_stock)
    assert len(inv.stock_items) == 3
    # deprecated v1 keys stay empty for frontend compatibility
    assert inv.bake_queue == [] and inv.shopping_list == []


# ---------------------------------------------------------------- sku margins

def _sku(sku_id, price, cost, stock_item_id):
    return CatalogSku(sku_id=sku_id, name=sku_id, base_name=sku_id, size="Medium",
                      group="jar", unit_price=price, estimated_cost=cost,
                      stock_item_id=stock_item_id)


def test_sku_margins_per_product():
    catalog = [_sku("choc-chip-med", 23.0, 18.0, "jar-medium"),
               _sku("vanilla-chip-med", 23.0, 18.0, "jar-medium")]
    margins = sku_margins(catalog)
    assert [m["gross_profit"] for m in margins] == [5.0, 5.0]
    assert all(m["margin_pct"] == 22 for m in margins)
    assert all(m["stock_item_id"] == "jar-medium" for m in margins)
